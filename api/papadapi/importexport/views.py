from __future__ import annotations

import json
from typing import TYPE_CHECKING, Any

from django.core.exceptions import ValidationError as DjangoValidationError
from django.shortcuts import get_object_or_404
from rest_framework import mixins, status, viewsets
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.response import Response

if TYPE_CHECKING:
    from django.db.models import QuerySet
    from rest_framework.request import Request

    from papadapi.users.models import User

from papadapi.annotate.models import Annotation
from papadapi.archive.models import MediaStore
from papadapi.common.body import fields_of
from papadapi.common.models import Group
from papadapi.common.permissions import (
    role_in,
    user_can_access_group,
    user_can_read,
)
from papadapi.common.serializers import CustomPageNumberPagination
from papadapi.common.uploads import delete_parts, find_upload, finish, whole_file
from papadapi.importexport.models import IERequest
from papadapi.importexport.serializers import (
    ExportGroupDataSerializer,
    ImportScopeSerializer,
)
from papadapi.queue import enqueue_after


class OwnRequestsViewSet(viewsets.GenericViewSet):
    """A request holds a download link, so only the person who made it sees it."""

    def get_queryset(self) -> QuerySet[IERequest]:
        user: User = self.request.user  # type: ignore[assignment]
        return IERequest.objects.filter(requested_by=user).order_by("-id")


def _export_source(kind: str | None, source_id: object) -> Group | MediaStore:
    """Return the collection or the recording to export, or raise 400/404."""
    if not source_id:
        raise ValidationError({"id": "This field is required."})
    try:
        if kind == "group":
            return get_object_or_404(Group, id=source_id)
        if kind == "archive":
            return get_object_or_404(MediaStore, uuid=source_id)
        if kind == "annotation":
            annotation = get_object_or_404(Annotation, uuid=source_id)
            return get_object_or_404(MediaStore, uuid=annotation.media_reference_id)
    except (ValueError, DjangoValidationError):
        raise ValidationError({"id": "Not a valid id."}) from None
    raise ValidationError({"type": "Must be group, archive or annotation."})


def _parse_scope(raw: object) -> object:
    """Read the scope; a form with a file in it can send only text."""
    try:
        return json.loads(raw) if isinstance(raw, str) else raw or {}
    except ValueError:
        raise ValidationError({"ie_metadata": "Not valid JSON."}) from None


def _import_target(scope: dict[str, Any]) -> Group | None:
    """The collection that will receive the import; None for a new one."""
    if scope["type"] == "archive":
        return get_object_or_404(Group, id=scope["import_into_group"])
    if scope["type"] == "annotation":
        media = get_object_or_404(
            MediaStore, uuid=scope["import_for_media"], is_delete=False
        )
        return media.group
    return None


class ExportGroupCreateListSet(
    OwnRequestsViewSet, mixins.ListModelMixin, mixins.CreateModelMixin
):
    queryset = IERequest.objects.filter(is_complete=True)
    serializer_class = ExportGroupDataSerializer
    pagination_class = CustomPageNumberPagination

    def create(self, request: Request, *args: object, **kwargs: object) -> Response:
        data = fields_of(request)
        requested_by: User = self.request.user  # type: ignore[assignment]

        kind, source_id = data.get("type"), data.get("id")
        if kind == "folders" and not source_id:
            source = None  # all the collections of the person
        else:
            source = _export_source(
                "group" if kind == "folders" else kind, source_id
            )
        # A whole collection is for its members. One item is for anyone who can
        # already open it.
        if source is None:
            allowed = Group.objects.filter(users=requested_by).exists()
        elif isinstance(source, Group):
            allowed = role_in(requested_by, source) is not None
        else:
            allowed = user_can_read(requested_by, source.group, source.is_public)
        if not allowed:
            raise PermissionDenied("You are not a member of this group.")

        request_type = "export"
        ie_metadata = data
        ie = IERequest.objects.create(
            requested_by=requested_by,
            request_type=request_type,
            ie_metadata=ie_metadata,
        )
        enqueue_after("export_request_task", ie.id, delay=1)
        serilizer = ExportGroupDataSerializer(ie)
        return Response(serilizer.data)


class ImportGroupCreateSet(OwnRequestsViewSet, mixins.CreateModelMixin):
    queryset = IERequest.objects.filter(is_complete=True)
    serializer_class = ExportGroupDataSerializer
    pagination_class = CustomPageNumberPagination

    def create(self, request: Request, *args: object, **kwargs: object) -> Response:
        files, partial = request.FILES.get("upload", None), None
        if fields_of(request).get("upload_id"):
            # A whole collection is larger than what a server takes in one piece
            partial = find_upload(request, fields_of(request)["upload_id"])
            if partial.finished_as:
                earlier = get_object_or_404(
                    self.get_queryset(), request_id=partial.finished_as
                )
                return Response(ExportGroupDataSerializer(earlier).data)
            files = whole_file(partial)
        if not files:
            return Response(
                {"detail": "Media missing"}, status=status.HTTP_400_BAD_REQUEST
            )
        scope = _parse_scope(fields_of(request).get("ie_metadata"))
        form = ImportScopeSerializer(data=scope)
        form.is_valid(raise_exception=True)
        target = _import_target(form.validated_data)
        if target and not user_can_access_group(
            request.user, target, is_safe_method=False
        ):
            raise PermissionDenied("You cannot add to this collection.")
        requested_by: User = self.request.user  # type: ignore[assignment]
        request_type = "import"
        # As JSON, because a uuid object does not fit in the column
        ie_metadata = form.data
        ie = IERequest.objects.create(
            requested_by=requested_by,
            request_type=request_type,
            ie_metadata=ie_metadata,
        )
        ie.requested_file = files
        ie.save()
        if partial:
            finish(partial, ie.request_id)
            delete_parts(partial)
        enqueue_after("import_request_task", ie.id, delay=1)
        serilizer = ExportGroupDataSerializer(ie)
        return Response(serilizer.data)


class ImportExportGroupViewSet(
    OwnRequestsViewSet, mixins.RetrieveModelMixin
):
    queryset = IERequest.objects.filter(is_complete=True)
    serializer_class = ExportGroupDataSerializer
    pagination_class = CustomPageNumberPagination
    lookup_field = "uuid"
    lookup_url_kwarg = "uuid"

    def retrieve(self, request: Request, *args: object, **kwargs: object) -> Response:
        request_id = self.kwargs["uuid"]
        queryset = self.get_queryset().filter(request_id=request_id)
        serializer = ExportGroupDataSerializer(queryset, many=True)
        return Response(data=serializer.data)


class UserImportExportViewer(
    OwnRequestsViewSet, mixins.ListModelMixin, mixins.DestroyModelMixin
):
    queryset = IERequest.objects.filter(is_complete=True)
    serializer_class = ExportGroupDataSerializer
    pagination_class = CustomPageNumberPagination
    lookup_field = "request_id"

    def destroy(self, request: Request, *args: object, **kwargs: object) -> Response:
        """Free the space of a file. The collection itself is not touched."""
        item = self.get_object()
        if not item.is_complete:  # the job would write a file that nobody can find
            return Response(
                {"detail": "It is still being made."}, status=status.HTTP_409_CONFLICT
            )
        if item.requested_file:
            item.requested_file.delete(save=False)
        item.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)
