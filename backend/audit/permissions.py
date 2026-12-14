from rest_framework.permissions import BasePermission

from accounts.permissions import is_privileged


class IsStaff(BasePermission):
    """The log is for staff members (and superusers) only."""

    def has_permission(self, request, view):
        """Allow staff members and superusers."""
        return is_privileged(request.user)
