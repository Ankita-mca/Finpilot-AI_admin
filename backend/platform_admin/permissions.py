"""
Platform Admin permission classes.
"""
from rest_framework.permissions import BasePermission


class IsSuperAdminPermission(BasePermission):
    """
    Allows access only to authenticated Super Admin users (is_superuser=True).
    """

    def has_permission(self, request, view):
        return bool(
            request.user
            and request.user.is_authenticated
            and request.user.is_superuser
        )
