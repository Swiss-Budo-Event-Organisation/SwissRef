"""
License-scoped permissions for examinations.

Members of a license's examiner group may record examinations for that
license. Superusers may record any examination. Only users with Django's
delete permission (referee.delete_examination) may delete one; deleting
only marks it deleted (see helper.models.SoftDeleteModel).
"""

from django.db.models import QuerySet

from referee.models import Examination
from referee.models import RefereeLicense


def examinable_licenses(user) -> QuerySet[RefereeLicense]:
    if not user.is_authenticated or not user.is_active:
        return RefereeLicense.objects.none()
    if user.is_superuser:
        return RefereeLicense.objects.all()
    return RefereeLicense.objects.filter(examiners__in=user.groups.all())


def can_examine(user, license: RefereeLicense) -> bool:
    return examinable_licenses(user).filter(pk=license.pk).exists()


def sees_all_examinations(user) -> bool:
    """
    True if the user may view every examination, i.e. holds the view
    permission directly or through a group that is not an examiner group.
    Examiner groups only grant access to their own licenses.
    """
    if not user.is_authenticated or not user.is_active:
        return False
    if user.is_superuser:
        return True
    codename = "view_examination"
    if user.user_permissions.filter(codename=codename).exists():
        return True
    return user.groups.filter(
        examined_licenses__isnull=True, permissions__codename=codename
    ).exists()


def can_delete_examination(user, exam=None) -> bool:
    return bool(
        user is not None
        and user.is_authenticated
        and user.is_active
        and user.has_perm("referee.delete_examination")
    )


def _administered_categories(user):
    """The competition categories the user administers through their groups."""
    from competition.models import CompetitionCategory

    return CompetitionCategory.objects.filter(admins__in=user.groups.all())


def viewable_examinations(user) -> QuerySet:
    """
    The examinations the user may read, never to change them here:

    - everything for staff members and superusers (the admin groups of the
      categories hold the view permission too, so it doesn't widen this);
    - the examinations for the licenses (levels) the user is an examiner of;
    - the examinations of the regions the user administers: those of
      candidates who are members of the member group of one of the
      categories they administer, and those taken at a competition of one
      of these categories.

    Nothing for others. Recording examinations is checked separately (see
    can_examine).
    """
    from django.db.models import Q

    from accounts.permissions import is_privileged

    if not user.is_authenticated or not user.is_active:
        return Examination.objects.none()
    if is_privileged(user):
        return Examination.objects.all()
    categories = _administered_categories(user)
    members = categories.exclude(members=None).values("members")
    return Examination.objects.filter(
        Q(license__in=examinable_licenses(user))
        | Q(candidate__user__groups__in=members)
        | Q(competition__category__in=categories)
    ).distinct()


def can_view_examinations(user) -> bool:
    """May the user open the list of examinations? It may be empty."""
    from accounts.permissions import is_privileged

    if user is None or not user.is_authenticated or not user.is_active:
        return False
    return bool(
        is_privileged(user)
        or examinable_licenses(user).exists()
        or _administered_categories(user).exists()
    )


def can_edit_examination(user, exam) -> bool:
    """
    May the user change the examination? The same people who may record it
    (the add permission and the examiner group of its license), and staff
    members and superusers; after the edit window (see competition.grades)
    only staff members. Seeing it is not enough.
    """
    from competition.grades import is_locked

    if user is None or not user.is_authenticated or not user.is_active:
        return False
    return (
        user.has_perm("referee.add_examination")
        and can_examine(user, exam.license)
        and not is_locked(user, exam)
    )
