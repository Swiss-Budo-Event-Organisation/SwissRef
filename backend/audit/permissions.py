"""
Who may open the operations pages: the audit log, the error log and the
background jobs. Each takes a permission, which the commission group holds
and superusers have; being a staff member alone grants none of them.
"""

from rest_framework.permissions import BasePermission
from rest_framework.request import Request
from rest_framework.views import APIView

VIEW_LOG = "audit.view_logentry"
VIEW_ERRORS = "errorlog.view_errorlog"
CHANGE_ERRORS = "errorlog.change_errorlog"
MANAGE_TASKS = "errorlog.manage_tasks"


def has_permission(permission: str) -> type[BasePermission]:
    """Build a permission class that allows the users who hold a permission.

    Args:
        permission: The permission, such as "audit.view_logentry".

    Returns:
        The class for the view's `permission_classes`.
    """

    class HasPermission(BasePermission):
        def has_permission(self, request: Request, view: APIView) -> bool:
            """Allow active users who hold the permission."""
            user = request.user
            return bool(user and user.is_authenticated and user.has_perm(permission))

    HasPermission.__name__ = f"Has_{permission.replace('.', '_')}"
    return HasPermission
