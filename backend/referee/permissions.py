"""
License-scoped permissions for examinations.

Members of a license's examiner group may record examinations for that
license. Superusers may record any examination. Only users with Django's
delete permission (referee.delete_examination) may delete one; deleting
only marks it deleted (see helper.models.SoftDeleteModel).
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from django.contrib.auth.models import User
from django.db.models import QuerySet

from referee.models import Examination
from referee.models import RefereeLicense

if TYPE_CHECKING:
    from competition.models import CompetitionCategory


VIEW_ALL_EXAMINATIONS = "referee.view_all_examinations"


def examinable_licenses(user: User) -> QuerySet[RefereeLicense]:
    """List the licenses the user may examine.

    Args:
        user: The user to check.

    Returns:
        All licenses for superusers, those of the user's examiner groups
        otherwise, none for inactive users.
    """
    if not user.is_authenticated or not user.is_active:
        return RefereeLicense.objects.none()
    if user.is_superuser:
        return RefereeLicense.objects.all()
    return RefereeLicense.objects.filter(examiners__in=user.groups.all())


def can_examine(user: User, license: RefereeLicense) -> bool:
    """Tell whether the user may record examinations for the license.

    Args:
        user: The user to check.
        license: The license of the examination.

    Returns:
        True if the user may examine the license.
    """
    return examinable_licenses(user).filter(pk=license.pk).exists()


def sees_all_examinations(user: User) -> bool:
    """Tell whether the user may view every examination.

    That is the case with the view permission, directly or through a group
    that is not an examiner group. Examiner groups only grant access to their
    own licenses.

    Args:
        user: The user to check.

    Returns:
        True if the user sees all examinations.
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


def can_delete_examination(user: User, exam: Examination | None = None) -> bool:
    """Tell whether the user may delete examinations.

    Args:
        user: The user to check.
        exam: The examination, if for a single one. It makes no difference.

    Returns:
        True if the user holds the delete permission.
    """
    return bool(
        user is not None
        and user.is_authenticated
        and user.is_active
        and user.has_perm("referee.delete_examination")
    )


def _administered_categories(user: User) -> QuerySet[CompetitionCategory]:
    """The competition categories the user administers through their groups."""
    from competition.models import CompetitionCategory

    return CompetitionCategory.objects.filter(admins__in=user.groups.all())


def viewable_examinations(user: User) -> QuerySet:
    """List the examinations the user may read, never to change them here.

    These are:

    - everything for those who may view all examinations (the commission group
      holds the permission, and superusers have it; the groups of the
      categories hold only the view permission, which is not enough);
    - the examinations for the licenses (levels) the user is an examiner of;
    - the examinations of the regions the user administers: those of
      candidates who are members of the member group of one of the
      categories they administer, and those taken at a competition of one of
      these categories.

    Nothing for others. Recording examinations is checked separately (see
    can_examine).

    Args:
        user: The user to check.

    Returns:
        The examinations.
    """
    from django.db.models import Q

    if not user.is_authenticated or not user.is_active:
        return Examination.objects.none()
    if user.has_perm(VIEW_ALL_EXAMINATIONS):
        return Examination.objects.all()
    categories = _administered_categories(user)
    members = categories.exclude(members=None).values("members")
    return Examination.objects.filter(
        Q(license__in=examinable_licenses(user))
        | Q(candidate__user__groups__in=members)
        | Q(competition__category__in=categories)
    ).distinct()


def can_view_examinations(user: User) -> bool:
    """May the user open the list of examinations? It may be empty."""
    if user is None or not user.is_authenticated or not user.is_active:
        return False
    return bool(
        user.has_perm(VIEW_ALL_EXAMINATIONS)
        or examinable_licenses(user).exists()
        or _administered_categories(user).exists()
    )


def can_edit_examination(user: User, exam: Examination) -> bool:
    """Tell whether the user may change the examination.

    The same people who may record it (the add permission and the examiner
    group of its license), and superusers, at any time: the change log shows
    who changed what. Seeing it is not enough.

    Args:
        user: The user to check.
        exam: The examination.

    Returns:
        True if the user may change it.
    """
    if user is None or not user.is_authenticated or not user.is_active:
        return False
    return user.has_perm("referee.add_examination") and can_examine(user, exam.license)
