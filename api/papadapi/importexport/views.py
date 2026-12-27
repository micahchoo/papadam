from __future__ import annotations

from typing import TYPE_CHECKING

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
from papadapi.common.models import Group
from papadapi.common.permissions import role_in, user_can_read
from papadapi.common.serializers import CustomPageNumberPagination
from papadapi.importexport.models import IERequest
from papadapi.importexport.serializers import (
    ExportGroupDataSerializer,
)
from papadapi.queue import enqueue_after


class OwnRequestsViewSet(viewsets.GenericViewSet):
    """A request holds a download link, so only the person who made it sees it."""

    def get_queryset(self) -> QuerySet[IERequest]:
        user: User = self.request.user  # type: ignore[assignment]
        return IERequest.objects.filter(requested_by=user)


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


class ExportGroupCreateListSet(
    OwnRequestsViewSet, mixins.ListModelMixin, mixins.CreateModelMixin
):
    queryset = IERequest.objects.filter(is_complete=True)
    serializer_class = ExportGroupDataSerializer
    pagination_class = CustomPageNumberPagination

    def create(self, request: Request, *args: object, **kwargs: object) -> Response:
        data = request.data
        requested_by: User = self.request.user  # type: ignore[assignment]

        source = _export_source(data.get("type"), data.get("id"))
        # A whole collection is for its members. One item is for anyone who can
        # already open it.
        allowed = (
            role_in(requested_by, source) is not None
            if isinstance(source, Group)
            else user_can_read(requested_by, source.group, source.is_public)
        )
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


class ImportGroupCreateSet(viewsets.GenericViewSet, mixins.CreateModelMixin):
    queryset = IERequest.objects.filter(is_complete=True)
    serializer_class = ExportGroupDataSerializer
    pagination_class = CustomPageNumberPagination

    def create(self, request: Request, *args: object, **kwargs: object) -> Response:
        data = request.data
        files = request.FILES.get("upload", None)
        if not files:
            return Response(
                {"detail": "Media missing"}, status=status.HTTP_400_BAD_REQUEST
            )
        requested_by: User = self.request.user  # type: ignore[assignment]
        request_type = "import"
        ie_metadata = data["ie_metadata"]
        ie = IERequest.objects.create(
            requested_by=requested_by,
            request_type=request_type,
            ie_metadata=ie_metadata,
        )
        ie.requested_file = files
        ie.save()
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
    OwnRequestsViewSet, mixins.ListModelMixin
):
    queryset = IERequest.objects.filter(is_complete=True)
    serializer_class = ExportGroupDataSerializer
    pagination_class = CustomPageNumberPagination
