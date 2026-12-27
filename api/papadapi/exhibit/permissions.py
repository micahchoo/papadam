"""
exhibit/permissions.py — object-level permission for Exhibit writes.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from rest_framework.permissions import SAFE_METHODS, BasePermission

from papadapi.common.permissions import user_can_change

if TYPE_CHECKING:
    from rest_framework.request import Request
    from rest_framework.views import APIView

    from papadapi.exhibit.models import Exhibit


class IsExhibitGroupMemberOrReadOnly(BasePermission):
    """Allow read access to anyone; write access to its author and to keepers."""

    message = "Only its author or a keeper of the collection can change this exhibit."

    def has_object_permission(
        self,
        request: Request,
        view: APIView,
        obj: Exhibit,
    ) -> bool:
        if request.method in SAFE_METHODS:
            return True
        if not obj.group:
            return False
        return user_can_change(request.user, obj.group, obj.created_by_id)
