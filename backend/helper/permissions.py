"""
Permission classes for views whose rule is a single permission. Views call
this instead of defining a class of their own; rules that combine several
checks have their own classes and functions.
"""

from django.db.models import Model
from django.utils.functional import Promise
from rest_framework.permissions import BasePermission
from rest_framework.request import Request
from rest_framework.views import APIView


def has_permission(
    permission: str, message: str | Promise | None = None
) -> type[BasePermission]:
    """Build a permission class that allows the users who hold a permission.

    Args:
        permission: The permission, such as "audit.view_logentry".
        message: What to tell those who don't hold it.

    Returns:
        The class for the view's `permission_classes`.
    """

    class HasPermission(BasePermission):
        def has_permission(self, request: Request, view: APIView) -> bool:
            """Allow active users who hold the permission."""
            return request.user.has_perm(permission)

    HasPermission.__name__ = f"Has_{permission.replace('.', '_')}"
    HasPermission.message = message
    return HasPermission


def has_object_permission(
    permission: str, message: str | Promise
) -> type[BasePermission]:
    """Build a permission class for a permission on the object of the view.

    Args:
        permission: The permission, such as "competition.change_event".
        message: What to tell those who don't hold it.

    Returns:
        The class for the view's `permission_classes`.
    """

    class HasObjectPermission(BasePermission):
        def has_object_permission(
            self, request: Request, view: APIView, obj: Model
        ) -> bool:
            """Allow those who hold the permission for the object."""
            return request.user.has_perm(permission, obj)

    HasObjectPermission.__name__ = f"Has_{permission.replace('.', '_')}_on_object"
    HasObjectPermission.message = message
    return HasObjectPermission
