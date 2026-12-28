from __future__ import annotations

from typing import TYPE_CHECKING, Any

from django.shortcuts import get_object_or_404
from rest_framework.permissions import SAFE_METHODS, BasePermission

if TYPE_CHECKING:
    from rest_framework.request import Request
    from rest_framework.views import APIView

from papadapi.archive.models import MediaStore
from papadapi.common.body import fields_of
from papadapi.common.models import Group
from papadapi.common.permissions import (
    user_can_access_group,
    user_can_change,
    user_can_read,
)


class IsArchiveCreateOrReadOnly(BasePermission):
    message = "You are not a member of the group to perform this action"

    def has_permission(self, request: Request, view: APIView) -> bool:
        # Always allow GET, HEAD or OPTIONS requests.
        # User must be a part of the group.

        data = fields_of(request)
        if request.method == 'GET':
            group_id = request.query_params.get('group')
        else:
            group_id = data.get("group")
            if not group_id and request.method not in SAFE_METHODS:
                self.message = "Missing required field: group"
                return False
        user = request.user
        if group_id and user:
            group = Group.objects.get(id=group_id)
            return user_can_access_group(user, group, request.method in SAFE_METHODS)
        elif not group_id and user:  # this is a search function to allow
            return request.method in SAFE_METHODS
        else:
            self.message = "User or Group detail missing"
            return False


class IsArchiveCopyAllowed(BasePermission):
    message = "You are not a member of the group to perform this action"

    def has_permission(self, request: Request, view: APIView) -> bool:
        if request.method == "PUT":
            data = fields_of(request)
            from_group_id = data.get("from_group")
            to_group_id = data.get("to_group")
            if not from_group_id or not to_group_id:
                self.message = "Missing required fields: from_group, to_group"
                return False
            user = request.user
            if from_group_id and to_group_id and user:
                # The source comes from the URL, not from the ``from_group``
                # field: a caller can put any collection id in the body.
                source = get_object_or_404(
                    MediaStore, uuid=view.kwargs["uuid"], is_delete=False
                )
                target = get_object_or_404(Group, id=to_group_id)
                may_read = user_can_read(user, source.group, source.is_public)
                return may_read and user_can_access_group(
                    user, target, is_safe_method=False
                )
            else:
                self.message = "User or Group detail missing"
                return False
        else:
            self.message = "Only POST method allowed"
            return False


class IsArchiveTaggerOrReadOnly(BasePermission):
    """Tags are shared: any contributor may add or remove one."""

    message = "You are not a member of the group to perform this action"

    def has_object_permission(self, request: Request, view: APIView, obj: Any) -> bool:
        # User must be a part of the group.
        group = obj.group
        user = request.user
        if group and user:
            if request.method in SAFE_METHODS:
                return user_can_read(user, obj.group, obj.is_public)
            return user_can_access_group(user, group, is_safe_method=False)
        else:
            self.message = "User or Group detail missing"
            return False


class IsArchiveUpdateOrReadOnly(IsArchiveTaggerOrReadOnly):
    """Contributors change what they made; keepers change everything."""

    def has_object_permission(self, request: Request, view: APIView, obj: Any) -> bool:
        if not super().has_object_permission(request, view, obj):
            return False
        if request.method in SAFE_METHODS or user_can_change(
            request.user, obj.group, obj.created_by_id
        ):
            return True
        self.message = "Only its author or a keeper can change this"
        return False
