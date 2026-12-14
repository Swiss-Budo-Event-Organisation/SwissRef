from rest_framework.permissions import BasePermission
from rest_framework.request import Request
from rest_framework.views import APIView

from accounts.permissions import is_privileged


class IsStaff(BasePermission):
    """The log is for staff members (and superusers) only."""

    def has_permission(self, request: Request, view: APIView) -> bool:
        """Allow staff members and superusers."""
        return is_privileged(request.user)
