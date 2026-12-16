"""
A referee applying for a competition themselves.

They may apply only for themselves, for a competition of one of their
categories, while its registration is open and with the minimum license.
Those who may edit an event add applications without these checks (see
api.views.EventApplicationsView).
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from django.utils.translation import gettext as _
from rest_framework.exceptions import PermissionDenied
from rest_framework.exceptions import ValidationError

from competition.models import Competition
from competition.permissions import APPLY
from competition.permissions import can_apply
from referee.models import Referee
from referee.models import linked_licenses

if TYPE_CHECKING:
    from django.contrib.auth.models import User


def check_application(
    user: User, applicant: Referee | None, competition: Competition
) -> None:
    """Check that the user may apply as the applicant.

    Args:
        user: The user who applies.
        applicant: The referee who applies.
        competition: The competition.

    Raises:
        PermissionDenied: If the user may not apply for the applicant.
        ValidationError: If the applicant may not apply for the competition.
    """
    if applicant != user.referee:
        raise PermissionDenied(detail=_("You are not allowed to apply someone else."))
    if not can_apply(user, competition):
        raise PermissionDenied(
            detail=_("Only members of one of the competition's categories may apply.")
        )
    if not competition.registration_open():
        raise ValidationError(
            {"competition": [_("Registration for this competition is closed.")]}
        )
    if not competition.is_eligible(applicant):
        raise ValidationError(
            {
                "competition": [
                    _("You need at least the %(level)s license to apply.")
                    % {"level": competition.minimum_level}
                ]
            }
        )


class ApplyBlocks:
    """Tell why a user may not apply for competitions, for many of them.

    The user's groups and licenses are loaded once, so that a list of
    competitions takes a constant number of queries. Registration being
    closed is not part of it (see Competition.registration_open).
    """

    PERMISSION = "permission"
    CATEGORY = "category"
    LICENSE = "license"

    def __init__(self, user: User) -> None:
        """Load what the checks need.

        Args:
            user: The user who asks.
        """
        self.user = user
        self.active = bool(user.is_authenticated and user.is_active)
        self.permitted = self.active and user.has_perm(APPLY)
        self.group_ids: set[int] = set()
        self.held: list = []
        self.licenses: dict = {}
        if not self.permitted:
            return
        self.group_ids = set(user.groups.values_list("pk", flat=True))
        referee = getattr(user, "referee", None)
        if referee is not None:
            self.licenses = linked_licenses()
            self.held = [
                self.licenses[pk]
                for pk in referee.passed_exams.values_list("license_id", flat=True)
                if pk in self.licenses
            ]

    def reason(self, competition: Competition) -> str | None:
        """Give the reason the user may not apply, None if they may.

        Args:
            competition: The competition.

        Returns:
            "permission", "category" or "license", the first that applies.
        """
        if not self.permitted:
            return self.PERMISSION
        if not any(
            category.members_id in self.group_ids
            for category in competition.category.all()
        ):
            return self.CATEGORY
        needed = self.licenses.get(competition.minimum_level_id)
        if needed is not None and not any(held >= needed for held in self.held):
            return self.LICENSE
        return None
