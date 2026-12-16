"""
Who may handle registrations awaiting approval.

The approve permission (accounts.approve_account) lets a user see the
registrations, approve them with groups and examinations, delete them and
subscribe to the e-mail about them. The view permission
(accounts.view_account) only lets them see the registrations. Neither lets
them edit other users' profiles.

The send e-mail permission (accounts.send_email) lets a user write e-mails
to users and further addresses (see competition.mailing). The admin and
observer groups of every category grant it; superusers have it anyway.

Who may manage other users from the user list: Django's add_user,
change_user and delete_user permissions (auth.add_user, auth.change_user,
auth.delete_user), granted to a user directly or by a group. Deleting only
marks the account deleted (see accounts.deletion); every user may delete
their own account from their profile. Only users with the permission to
deactivate users (accounts.deactivate_user) deactivate and reactivate other
users. Only superusers may manage superusers.

Only users with the permission to reset security (accounts.reset_security)
may reset another user's login security: remove their second factors or send
them a link to set a new password. Only users who may change users and hold
the permission to assign groups (accounts.assign_groups) may assign other
users to groups, which grants them the groups' permissions. The commission
group holds these permissions; being a staff member alone grants none.
"""

from django.contrib.auth.models import Permission
from django.contrib.auth.models import User
from django.db.models import Q
from django.db.models import QuerySet

APPROVE = "accounts.approve_account"
VIEW = "accounts.view_account"
SEND_EMAIL = "accounts.send_email"
DEACTIVATE_USERS = "accounts.deactivate_user"
RESET_SECURITY = "accounts.reset_security"
ASSIGN_GROUPS = "accounts.assign_groups"
VIEW_FULL_PROFILES = "accounts.view_full_profiles"


def is_privileged(user: User) -> bool:
    """Tell whether the user acts in every category.

    That is an active member of the commission (a staff member) or a
    superuser. They act beyond their groups.

    Args:
        user: The user to check.

    Returns:
        True if the user is privileged.
    """
    return bool(
        user is not None
        and user.is_authenticated
        and user.is_active
        and (user.is_staff or user.is_superuser)
    )


def can_approve(user: User) -> bool:
    """Tell whether the user may approve registrations.

    Args:
        user: The user to check.

    Returns:
        True if the user holds the approve permission.
    """
    return bool(user and user.is_authenticated and user.has_perm(APPROVE))


def can_view_pending(user: User) -> bool:
    """Approving includes seeing the registrations."""
    return can_approve(user) or bool(
        user and user.is_authenticated and user.has_perm(VIEW)
    )


def approvers() -> QuerySet[User]:
    """Active users with the approve permission, directly or by a group."""
    permission = Permission.objects.filter(
        content_type__app_label="accounts", codename="approve_account"
    ).first()
    return (
        User.objects.filter(is_active=True)
        .filter(
            Q(is_superuser=True)
            | Q(user_permissions=permission)
            | Q(groups__permissions=permission)
        )
        .distinct()
    )


ADD_USERS = "auth.add_user"
CHANGE_USERS = "auth.change_user"
DELETE_USERS = "auth.delete_user"


def _may_touch(user: User, other: User) -> bool:
    """Only superusers may manage superusers."""
    if not (user and user.is_authenticated and user.is_active):
        return False
    return user.is_superuser or not other.is_superuser


def can_change_user(user: User, other: User) -> bool:
    """Tell whether the user may edit another user from the user list.

    This covers the name, username and contact details (the change_user
    permission).

    Args:
        user: The acting user.
        other: The user to edit.

    Returns:
        True if the user may edit the other.
    """
    return _may_touch(user, other) and user.has_perm(CHANGE_USERS)


def can_delete_user(user: User, other: User) -> bool:
    """Tell whether the user may delete another user.

    This is the delete_user permission. Nobody deletes their own account this
    way: they do it from their profile.

    Args:
        user: The acting user.
        other: The user to delete.

    Returns:
        True if the user may delete the other.
    """
    return (
        _may_touch(user, other) and user.pk != other.pk and user.has_perm(DELETE_USERS)
    )


def can_set_active(user: User, other: User) -> bool:
    """Tell whether the user may deactivate or reactivate another user.

    Those with the permission to deactivate users may, for others than
    themselves.

    Args:
        user: The acting user.
        other: The user to deactivate or reactivate.

    Returns:
        True if the user may do it.
    """
    return (
        _may_touch(user, other)
        and user.has_perm(DEACTIVATE_USERS)
        and user.pk != other.pk
    )


def can_add_users(user: User) -> bool:
    """Tell whether the user may create users.

    This is the add_user permission. The new users are approved at once and
    invited to set a password.

    Args:
        user: The acting user.

    Returns:
        True if the user may create users.
    """
    return bool(
        user and user.is_authenticated and user.is_active and user.has_perm(ADD_USERS)
    )


def can_reset_security(user: User, other: User) -> bool:
    """Tell whether the user may reset another user's security settings.

    That removes the other's second factors (authenticator app, recovery
    codes and passkeys) and sends them a link to set a new password. Those with
    the permission to reset security may, for others than themselves, who
    change their own in their account settings.

    Args:
        user: The acting user.
        other: The user whose security is reset.

    Returns:
        True if the user may do it.
    """
    return (
        _may_touch(user, other)
        and user.has_perm(RESET_SECURITY)
        and user.pk != other.pk
    )


def can_assign_groups(user: User, other: User) -> bool:
    """Tell whether the user may set another user's groups.

    Users with the change_user and assign_groups permissions may, from the user list,
    for others than themselves, so nobody raises their own permissions this
    way.

    Args:
        user: The acting user.
        other: The user whose groups are set.

    Returns:
        True if the user may do it.
    """
    return (
        can_change_user(user, other)
        and user.has_perm(ASSIGN_GROUPS)
        and user.pk != other.pk
    )


def can_list_groups(user: User) -> bool:
    """Those who assign groups on approval or from the user list see them."""
    return can_approve(user) or bool(
        user
        and user.is_authenticated
        and user.is_active
        and user.has_perm(ASSIGN_GROUPS)
        and user.has_perm(CHANGE_USERS)
    )
