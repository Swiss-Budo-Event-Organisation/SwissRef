"""
Category-scoped permissions for competitions.

Members of a category's admin group manage the competitions in that category;
members of its observer group may view those competitions and their
applications. Admins can also see everything they manage. Staff members
(the commission) and superusers can do everything (``is_privileged``).
"""

from collections.abc import Iterable

from django.contrib.auth.models import User
from django.db.models import Q
from django.db.models import QuerySet

from accounts.permissions import is_privileged
from competition.invitations import users_invited_by
from competition.models import Application
from competition.models import Competition
from competition.models import CompetitionCategory


def administered_categories(user) -> QuerySet[CompetitionCategory]:
    if not user.is_authenticated or not user.is_active:
        return CompetitionCategory.objects.none()
    if is_privileged(user):
        return CompetitionCategory.objects.all()
    return CompetitionCategory.objects.filter(admins__in=user.groups.all())


def observed_categories(user) -> QuerySet[CompetitionCategory]:
    if not user.is_authenticated or not user.is_active:
        return CompetitionCategory.objects.none()
    if is_privileged(user):
        return CompetitionCategory.objects.all()
    groups = user.groups.all()
    return CompetitionCategory.objects.filter(
        Q(admins__in=groups) | Q(observers__in=groups)
    ).distinct()


def can_list_grades(user) -> bool:
    """
    May the user open the list of all grades, which shows the notes the user
    may read? Staff members, superusers, and the admins and observers of a
    category. Everyone may still read a grade itself (see
    competition.grades).
    """
    return observed_categories(user).exists()


def managed_competitions(user) -> QuerySet[Competition]:
    if is_privileged(user):
        return Competition.objects.all()
    return Competition.objects.filter(
        category__in=administered_categories(user)
    ).distinct()


def observed_competitions(user) -> QuerySet[Competition]:
    if is_privileged(user):
        return Competition.objects.all()
    return Competition.objects.filter(category__in=observed_categories(user)).distinct()


def can_manage_competition(user, competition: Competition) -> bool:
    return managed_competitions(user).filter(pk=competition.pk).exists()


def can_assign_categories(
    user,
    categories: Iterable[CompetitionCategory],
    current: Iterable[CompetitionCategory] = (),
) -> bool:
    """
    Check that every category added to or removed from a competition is one
    the user administers. Categories that stay untouched are always fine.
    """
    new = {category.pk for category in categories}
    if not new:
        return False
    changed = new ^ {category.pk for category in current}
    allowed = set(administered_categories(user).values_list("pk", flat=True))
    return changed <= allowed


def managed_applications(user) -> QuerySet[Application]:
    return Application.objects.filter(competition__in=managed_competitions(user))


def can_create_events(user) -> bool:
    """
    May the user open the event creation page at all? Staff members and
    users whose groups grant the permission to add events may.
    """
    return user.is_authenticated and user.has_perm("competition.add_event")


def can_create_event(user, categories: Iterable[CompetitionCategory]) -> bool:
    """
    May the user create an event whose competitions have these categories?
    Staff members may; others need the permission to add events and must be
    in the admin group of at least one of the categories.
    """
    return can_create_events(user) and administers_any(user, categories)


def administers_any(user, categories: Iterable[CompetitionCategory]) -> bool:
    """Is the user staff or in the admin group of one of the categories?"""
    if is_privileged(user):
        return True
    pks = {category.pk for category in categories}
    return administered_categories(user).filter(pk__in=pks).exists()


def can_apply(user, competition: Competition) -> bool:
    """
    May the user apply for the competition? Only members of the member group
    of one of its categories may. Admins and observers may see the
    competition, but they need to be in the member group to apply.
    """
    if not user.is_authenticated or not user.is_active:
        return False
    return competition.category.filter(members__in=user.groups.all()).exists()


def can_invite(user, competition: Competition) -> bool:
    """
    May the user prepare and send the invitation of the competition? Its
    invitor and staff members may.
    """
    if not user.is_authenticated or not user.is_active:
        return False
    if is_privileged(user):
        return True
    return competition.invitor.user_id == user.pk


def full_profile_users(user, read_only: bool) -> QuerySet[User]:
    """
    The users whose full profile, including the IBAN, the user may see:
    their own, any for staff members, and for reading (read_only) also those
    invited to a competition the user invites. Only the user and staff
    members may change it.
    """
    if is_privileged(user):
        return User.objects.all()
    ids = {user.pk}
    if read_only:
        ids |= users_invited_by(user)
    return User.objects.filter(id__in=ids)
