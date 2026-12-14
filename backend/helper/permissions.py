"""
Who may manage public addresses: those of locations, accommodations and
examinations. A referee's personal address goes with their profile.
"""

from django.contrib.auth.models import User

from accounts.permissions import is_privileged


def may_manage_addresses(user: User, action: str) -> bool:
    """Tell whether the user may add, change or delete public addresses.

    Staff members may, and those with the matching address permission, which
    category admins have.

    Args:
        user: The user to check.
        action: What the user wants to do: "add", "change" or "delete".

    Returns:
        True if the user may manage addresses.
    """
    return is_privileged(user) or user.has_perm(f"helper.{action}_address")
