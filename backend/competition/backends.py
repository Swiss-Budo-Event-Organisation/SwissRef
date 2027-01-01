"""
Permissions on events and competitions, based on the groups of the
categories assigned to an event.

Use it through Django's permission API, for example
``user.has_perm("competition.change_event", event)``:

- Users with the permission to act in all categories (competition.
  manage_all_categories, which the system administrators' group grants) have the model
  permissions they hold on every event and competition.
- Members of the admin group of any category of an event may change and
  delete the event, and add, change and delete its competitions.
- Members of the observer or admin group of any category of an event may
  view the event and its competitions.

Users always need the model permission itself, which the admin and observer
groups and the system administrators' group grant (see competition.groups).
"""

from __future__ import annotations

from collections.abc import Callable
from typing import TYPE_CHECKING

from django.contrib.auth.backends import BaseBackend
from django.db.models import Exists
from django.db.models import Model
from django.db.models import OuterRef
from django.db.models import Q
from django.db.models import QuerySet

from competition.invitations import current_invited_as

from .models import Competition
from .models import CompetitionCategory
from .models import Event
from .models import InvitedReferee

if TYPE_CHECKING:
    from django.contrib.auth.models import User

ALL_CATEGORIES = "competition.manage_all_categories"
ACTIONS = ("add", "change", "delete", "view")
MODELS = ("event", "competition")
PERMISSIONS = frozenset(
    f"competition.{action}_{model}" for action in ACTIONS for model in MODELS
)


def event_categories(event: Event) -> QuerySet[CompetitionCategory]:
    """Categories assigned to any competition of the event."""
    return CompetitionCategory.objects.filter(competition__event=event).distinct()


def _event_of(obj: Model) -> Event | None:
    """Find the event of an object.

    Args:
        obj: An event or a competition.

    Returns:
        The event, None for other objects.
    """
    if isinstance(obj, Event):
        return obj
    if isinstance(obj, Competition):
        return obj.event
    return None


def _is_view(perm: str) -> bool:
    """Tell whether the permission only lets its holder look."""
    return perm.split(".")[1].startswith("view_")


def holds_in_category(user: User, perm: str, in_category: Callable[[], bool]) -> bool:
    """Apply the rule of the category permissions.

    The user needs the model permission, which also rules out inactive and
    anonymous users, and then either the permission to act in all categories
    or a fitting role in one of the categories.

    Args:
        user: The user.
        perm: The permission.
        in_category: Tells whether the user has the role. Only called if
            needed.

    Returns:
        True if the user holds the permission here.
    """
    return user.has_perm(perm) and (user.has_perm(ALL_CATEGORIES) or in_category())


class CategoryPermissionBackend(BaseBackend):
    def get_all_permissions(self, user_obj: User, obj: Model | None = None) -> set[str]:
        """List the permissions of the user that hold without an object.

        Those without an object are the model permissions of Django's own
        backend, so there is nothing to add here.

        Args:
            user_obj: The user.
            obj: Not used.

        Returns:
            An empty set.
        """
        return set()

    def has_perm(self, user_obj: User, perm: str, obj: Model | None = None) -> bool:
        """Tell whether the user holds the permission, for an event or competition.

        The user needs the model permission, from a group or directly. Then
        the permission to act in all categories is enough; others need a
        category of the event they administer, or observe for viewing.

        Args:
            user_obj: The user.
            perm: The permission, one of PERMISSIONS.
            obj: The event or competition. Without one the permission is general.

        Returns:
            True if the user holds it.
        """
        if perm not in PERMISSIONS or not user_obj.is_active:
            return False
        if obj is None:
            # The model permission itself is up to Django's own backend.
            return False
        event = _event_of(obj)
        if event is None or user_obj.is_anonymous:
            return False

        def in_category() -> bool:
            groups = user_obj.groups.all()
            allowed = Q(admins__in=groups)
            if _is_view(perm):
                allowed |= Q(observers__in=groups)
            return event_categories(event).filter(allowed).exists()

        return holds_in_category(user_obj, perm, in_category)


def is_category_viewer(user: User, event: Event) -> bool:
    """Tell whether the user views one of the event's categories.

    Which of its days they may read is up to viewed_competitions. It uses the
    annotation of with_category_roles, if there is one.

    Args:
        user: The user.
        event: The event.

    Returns:
        True if the user is in the viewer group of one of its categories.
    """
    if not user.is_authenticated or not user.is_active:
        return False
    if hasattr(event, "user_views_category"):
        return event.user_views_category
    return event_categories(event).filter(viewers__in=user.groups.all()).exists()


def viewed_competitions(user: User) -> QuerySet[Competition]:
    """List the competitions the user views as a viewer of their categories.

    Viewers may read the applications, invitations and attendance of these,
    not of other days of the same event, and change nothing.

    Args:
        user: The user.

    Returns:
        The competitions with a category whose viewer group the user is in,
        none for inactive users.
    """
    if not user.is_authenticated or not user.is_active:
        return Competition.objects.none()
    return Competition.objects.filter(
        category__viewers__in=user.groups.all()
    ).distinct()


def can_view_applications(user: User, event: Event) -> bool:
    """Tell whether the user may read applications of the event.

    Those who may view the event read all of them, viewers of its categories
    those of their days.

    Args:
        user: The user.
        event: The event.

    Returns:
        True if the user may.
    """
    return has_event_perm(user, "competition.view_event", event) or is_category_viewer(
        user, event
    )


def with_category_roles(events: QuerySet[Event], user: User) -> QuerySet[Event]:
    """Annotate the user's roles in the categories of the events.

    It marks whether the user is in the admin group (`user_admins_category`),
    the observer group (`user_observes_category`), the viewer group
    (`user_views_category`) or the member group
    (`user_member_category`) of any category of the event, and whether they
    are an observer in the invitation sent last for one of its competitions
    (`user_invited_observer`), in the same query.
    has_event_perm, is_category_viewer and competition.grades read them; they
    are only true for this user.

    Args:
        events: The events.
        user: The user.

    Returns:
        The annotated events.
    """
    if not user.is_authenticated:
        return events
    groups = user.groups.all()
    categories = CompetitionCategory.objects.filter(competition__event=OuterRef("pk"))
    invited = current_invited_as(user, InvitedReferee.Role.OBSERVER).filter(
        invitation__competition__event=OuterRef("pk")
    )
    return events.annotate(
        user_admins_category=Exists(categories.filter(admins__in=groups)),
        user_observes_category=Exists(categories.filter(observers__in=groups)),
        user_views_category=Exists(categories.filter(viewers__in=groups)),
        user_member_category=Exists(categories.filter(members__in=groups)),
        user_invited_observer=Exists(invited),
    )


def has_event_perm(user: User, perm: str, event: Event) -> bool:
    """Check a permission for an event without a query for each event.

    Like ``user.has_perm(perm, event)``, but it uses the annotations of
    with_category_roles when the event comes from it for the same user.

    Args:
        user: The user.
        perm: The permission.
        event: The event.

    Returns:
        True if the user holds the permission.
    """
    if not hasattr(event, "user_admins_category"):
        return user.has_perm(perm, event)
    return holds_in_category(
        user,
        perm,
        lambda: (
            event.user_admins_category
            or (_is_view(perm) and event.user_observes_category)
        ),
    )
