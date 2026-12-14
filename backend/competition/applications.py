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
from competition.permissions import can_apply
from referee.models import Referee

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
