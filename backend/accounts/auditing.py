"""
What the audit log records of users, referee profiles and accounts (#143).

Never logged: passwords, the last login, and the timestamps and settings
that change without anyone deciding it (links sent, language, theme, e-mail
digests). Personal data is logged. The log of an account is removed when it
is anonymised (see accounts.deletion) or when it is deleted for good.
"""

from django.contrib.auth.models import User

import audit
from audit.actions import Action


def account_action(old: dict, new: dict, created: bool) -> str | None:
    """Deleting an account, and restoring a deleted one."""
    if created or "deleted" not in new:
        return None
    if not old.get("deleted") and new["deleted"]:
        return Action.DELETED
    if old.get("deleted") and not new["deleted"]:
        return Action.RESTORED
    return None


def register() -> None:
    """Register the models of accounts with the audit log."""
    from accounts.models import Account
    from referee.models import Referee

    audit.register(
        User,
        exclude=["date_joined"],
        m2m=["groups", "user_permissions"],
        purge_on_delete=True,
    )
    audit.register(Referee, related="user", purge_on_delete=True)
    audit.register(
        Account,
        related="user",
        exclude=[
            "password_link_sent",
            "pending_email_sent",
            "language",
            "theme",
            "approval_notifications",
        ],
        action=account_action,
        include=["cycle_contact_id"],
        purge_on_delete=True,
    )
