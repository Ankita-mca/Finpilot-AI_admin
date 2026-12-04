"""
DRF permission class enforcing Global AND Organization-level Reminders access.
"""
from rest_framework import status
from rest_framework.exceptions import APIException, PermissionDenied
from rest_framework.permissions import BasePermission

from core.features import get_global_feature_flags


class RemindersGloballyDisabled(APIException):
    status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    default_detail = "Reminders are currently disabled globally by the platform administrator."
    default_code = "global_reminders_disabled"


class HasRemindersAccess(BasePermission):
    """
    Requires both Global Reminders to be enabled AND the active organization's
    reminders_disabled flag to be False.
    Must run after HasOrganizationAccess (which sets request.membership).
    """

    def has_permission(self, request, view):
        membership = getattr(request, "membership", None)
        if not membership:
            return False

        _, global_reminders = get_global_feature_flags()
        if not global_reminders:
            raise RemindersGloballyDisabled()

        if getattr(membership.organization, "reminders_disabled", False):
            raise PermissionDenied(
                "Reminders access has been disabled for this organization. Please contact your platform administrator."
            )

        return True
