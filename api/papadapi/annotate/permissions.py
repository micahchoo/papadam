from __future__ import annotations

import re
import uuid as _uuid_mod
from typing import TYPE_CHECKING, Any

from rest_framework.permissions import SAFE_METHODS, BasePermission

if TYPE_CHECKING:
    from rest_framework.request import Request
    from rest_framework.views import APIView

from papadapi.archive.models import MediaStore
from papadapi.common.body import fields_of
from papadapi.common.permissions import (
    user_can_access_group,
    user_can_change,
    user_can_read,
)

_MEMBERSHIP_MSG = "User does not belong to the group. Cannot modify any data."

# A request may name the media with a bare UUID or with a full URL
# (e.g. "http://host/api/v1/archive/<uuid>/").  This helper normalises it.
# A stored note holds the bare UUID, or an old text without any UUID.
_UUID_RE = re.compile(
    r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}",
    re.IGNORECASE,
)


def to_uuid(value: str) -> _uuid_mod.UUID | None:
    """Return UUID from a bare UUID string or a URL embedding one, or None."""
    m = _UUID_RE.search(value)
    if m is None:
        return None
    try:
        return _uuid_mod.UUID(m.group())
    except ValueError:
        return None


class IsAnnotateCreateOrReadOnly(BasePermission):
    message = "You are not a member of the group to perform this action"

    def has_permission(self, request: Request, view: APIView) -> bool:
        # Always allow GET, HEAD or OPTIONS requests.
        # User must be a part of the group.

        data = fields_of(request)
        if request.method in SAFE_METHODS:
            # The URL names the media that is read. It must win over the query
            # string, or a public media id there would unlock a private one.
            archive_id = getattr(view, "kwargs", {}).get(
                "uuid"
            ) or request.query_params.get("media_reference_id")
            if not archive_id:
                return True
        else:
            archive_id = data.get("media_reference_id")
            if not archive_id:
                self.message = "Missing required field: media_reference_id"
                return False
        media_uuid = to_uuid(archive_id) if archive_id else None
        if media_uuid is None:
            if request.method in SAFE_METHODS:
                return True
            self.message = "Invalid media reference."
            return False
        try:
            archive = MediaStore.objects.get(uuid=media_uuid, is_delete=False)
        except MediaStore.DoesNotExist:
            self.message = "Referenced media not found."
            return False
        group = archive.group
        user = request.user
        if group and user:
            if (
                user_can_read(user, archive.group, archive.is_public)
                if request.method in SAFE_METHODS
                else user_can_access_group(user, group, is_safe_method=False)
            ):
                return True
            self.message = _MEMBERSHIP_MSG
            return False
        self.message = "User or Group detail missing"
        return False


class IsAnnotateTaggerOrReadOnly(BasePermission):
    """Tags are shared: any contributor may add or remove one."""

    message = "You are not a member of the group to perform this action"

    def has_object_permission(
        self, request: Request, view: APIView, obj: Any,
    ) -> bool:
        # User must be a part of the group.
        media_uuid = to_uuid(obj.media_reference_id)
        if media_uuid is None:
            self.message = "Invalid media reference on annotation."
            return False
        try:
            archive = MediaStore.objects.get(uuid=media_uuid, is_delete=False)
        except MediaStore.DoesNotExist:
            self.message = "Referenced media not found."
            return False
        group = archive.group
        user = request.user
        if group and user:
            if (
                user_can_read(user, archive.group, archive.is_public)
                if request.method in SAFE_METHODS
                else user_can_access_group(user, group, is_safe_method=False)
            ):
                return True
            self.message = _MEMBERSHIP_MSG
            return False
        self.message = "User or Group detail missing"
        return False


class IsAnnotateUpdateOrReadOnly(IsAnnotateTaggerOrReadOnly):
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
