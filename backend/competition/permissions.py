"""
Category-scoped permissions for competitions.

Members of a category's admin group manage the competitions in that category;
members of its observer group may view those competitions and their
applications. Admins can also see everything they manage. Users with the
permission to act in all categories (``competition.manage_all_categories``,
which the commission group grants, and superusers have anyway) act in every
category.
"""

from collections.abc import Iterable

from django.contrib.auth.models import User
from django.db.models import Q
from django.db.models import QuerySet

from accounts.permissions import VIEW_FULL_PROFILES
from competition.invitations import INVITE_ANY
from competition.invitations import users_invited_by
from competition.models import Application
from competition.models import Competition
from competition.models import CompetitionCategory

APPLY = "competition.apply_competition"
ALL_CATEGORIES = "competition.manage_all_categories"


def acts_in_all_categories(user: User) -> bool:
    """Tell whether the user acts in every category.

    That is the permission to act in all categories, granted to a group
    (the commission) or a user, and held by superusers.

    Args:
        user: The user.

    Returns:
        True if the user does.
    """
    return bool(
        user is not None
        and user.is_authenticated
        and user.is_active
        and user.has_perm(ALL_CATEGORIES)
    )


def can_invite_any(user: User) -> bool:
    """Tell whether the user may invite for any competition."""
    return bool(
        user is not None
        and user.is_authenticated
        and user.is_active
        and user.has_perm(INVITE_ANY)
    )


def administered_categories(user: User) -> QuerySet[CompetitionCategory]:
    """List the categories the user administers.

    Args:
        user: The user.

    Returns:
        Every category for those who act in all
        categories, those of the user's admin groups for others,
        none for inactive users.
    """
    if not user.is_authenticated or not user.is_active:
        return CompetitionCategory.objects.none()
    if acts_in_all_categories(user):
        return CompetitionCategory.objects.all()
    return CompetitionCategory.objects.filter(admins__in=user.groups.all())


def observed_categories(user: User) -> QuerySet[CompetitionCategory]:
    """List the categories the user observes or administers.

    Args:
        user: The user.

    Returns:
        Every category for those who act in all
        categories, those of the user's admin and observer groups
        for others, none for inactive users.
    """
    if not user.is_authenticated or not user.is_active:
        return CompetitionCategory.objects.none()
    if acts_in_all_categories(user):
        return CompetitionCategory.objects.all()
    groups = user.groups.all()
    return CompetitionCategory.objects.filter(
        Q(admins__in=groups) | Q(observers__in=groups)
    ).distinct()


def can_list_grades(user: User) -> bool:
    """Tell whether the user may open the list of all grades.

    The list shows the notes the user may read. Staff members, superusers,
    and the admins and observers of a category may. Everyone may still read a
    grade itself (see competition.grades).

    Args:
        user: The user.

    Returns:
        True if the user may.
    """
    return observed_categories(user).exists()


def managed_competitions(user: User) -> QuerySet[Competition]:
    """List the competitions the user may manage.

    Args:
        user: The user.

    Returns:
        Every category for those who act in all
        categories, those of administered categories for others.
    """
    if acts_in_all_categories(user):
        return Competition.objects.all()
    return Competition.objects.filter(
        category__in=administered_categories(user)
    ).distinct()


def observed_competitions(user: User) -> QuerySet[Competition]:
    """List the competitions the user may observe.

    Args:
        user: The user.

    Returns:
        Every category for those who act in all
        categories, those of observed categories for others.
    """
    if acts_in_all_categories(user):
        return Competition.objects.all()
    return Competition.objects.filter(category__in=observed_categories(user)).distinct()


def can_manage_competition(user: User, competition: Competition) -> bool:
    """Tell whether the user may manage the competition.

    Args:
        user: The user.
        competition: The competition.

    Returns:
        True if the user may.
    """
    return managed_competitions(user).filter(pk=competition.pk).exists()


def can_assign_categories(
    user: User,
    categories: Iterable[CompetitionCategory],
    current: Iterable[CompetitionCategory] = (),
) -> bool:
    """Tell whether the user may add or remove these categories.

    Every category added to or removed from a competition has to be one the
    user administers. Categories that stay untouched are always fine.

    Args:
        user: The user.
        categories: The new categories.
        current: The categories the competition has.

    Returns:
        True if the user may.
    """
    new = {category.pk for category in categories}
    if not new:
        return False
    changed = new ^ {category.pk for category in current}
    allowed = set(administered_categories(user).values_list("pk", flat=True))
    return changed <= allowed


def managed_applications(user: User) -> QuerySet[Application]:
    """List the applications the user may manage.

    Args:
        user: The user.

    Returns:
        The applications for competitions the user manages.
    """
    return Application.objects.filter(competition__in=managed_competitions(user))


def can_create_events(user: User) -> bool:
    """Tell whether the user may open the event creation page at all.

    Staff members and users whose groups grant the permission to add events
    may.

    Args:
        user: The user.

    Returns:
        True if the user may.
    """
    return user.is_authenticated and user.has_perm("competition.add_event")


def can_create_event(user: User, categories: Iterable[CompetitionCategory]) -> bool:
    """Tell whether the user may create an event with these categories.

    Staff members may; others need the permission to add events and must be
    in the admin group of at least one of the categories.

    Args:
        user: The user.
        categories: The categories of the event's competitions.

    Returns:
        True if the user may.
    """
    return can_create_events(user) and administers_any(user, categories)


def administers_any(user: User, categories: Iterable[CompetitionCategory]) -> bool:
    """Does the user act in all categories or administer one of them?"""
    if acts_in_all_categories(user):
        return True
    pks = {category.pk for category in categories}
    return administered_categories(user).filter(pk__in=pks).exists()


def can_apply(user: User, competition: Competition) -> bool:
    """Tell whether the user may apply for the competition.

    Only members of the member group of one of its categories may, and they
    need the permission to apply (competition.apply_competition), which the
    member groups grant. Admins and observers may see the competition, but they
    need to be in the member group to apply. Users who may only view
    competitions are in no member group, or one without the permission.

    Args:
        user: The user.
        competition: The competition.

    Returns:
        True if the user may.
    """
    if not user.is_authenticated or not user.is_active:
        return False
    if not user.has_perm(APPLY):
        return False
    return competition.category.filter(members__in=user.groups.all()).exists()


def can_invite(user: User, competition: Competition) -> bool:
    """Tell whether the user may prepare and send the invitation.

    The competition's invitor and those who may invite for any competition may.

    Args:
        user: The user.
        competition: The competition.

    Returns:
        True if the user may.
    """
    if not user.is_authenticated or not user.is_active:
        return False
    if can_invite_any(user):
        return True
    return competition.invitor.user_id == user.pk


def full_profile_users(user: User, read_only: bool) -> QuerySet[User]:
    """List the users whose full profile the user may see.

    That includes the IBAN. It is the user's own, any for those with the
    permission to see full profiles, and for reading also those invited to a
    competition the user invites. Only the user and those with that permission
    may change it.

    Args:
        user: The user.
        read_only: Whether the profile is only read.

    Returns:
        The users.
    """
    if user.has_perm(VIEW_FULL_PROFILES):
        return User.objects.all()
    ids = {user.pk}
    if read_only:
        ids |= users_invited_by(user)
    return User.objects.filter(id__in=ids)
