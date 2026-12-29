"""A file that arrives in parts, so that a broken connection loses only one part.

The browser asks for an upload, sends the parts in any order, and then creates
the recording with ``upload_id`` in place of the file. After a break it asks
which parts are here and sends only the others.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta
from typing import IO, TYPE_CHECKING, Any

import structlog
from django.core.files.base import ContentFile
from django.core.files.storage import default_storage
from django.core.files.uploadedfile import TemporaryUploadedFile
from django.db import connection
from django.db.models import Model
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import serializers, status
from rest_framework.parsers import BaseParser
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from papadapi.common.body import fields_of
from papadapi.common.models import PartialUpload
from papadapi.common.throttling import ReadThrottle, WriteThrottle

if TYPE_CHECKING:
    from collections.abc import Mapping

    from django.db.models import QuerySet
    from rest_framework.request import Request

log = structlog.get_logger(__name__)

PART_SIZE = 2 * 1024 * 1024
MAX_SIZE = 5 * 1024**3
KEEP = timedelta(days=7)


def find_upload(request: Request, upload_id: object) -> PartialUpload:
    """The upload of this person, also a finished one; otherwise 400 or 404."""
    pk = serializers.UUIDField().run_validation(upload_id)
    return get_object_or_404(PartialUpload, pk=pk, user=request.user)


def sent_before[Made: Model](
    made: QuerySet[Made], request: Request
) -> tuple[uuid.UUID, Made | None]:
    """The id that the phone chose, and what an earlier try made of it.

    A phone that got no answer cannot know if its note arrived, so it sends it again
    with the same id (ui/src/lib/outbox.ts).
    """
    if "uuid" not in fields_of(request):
        return uuid.uuid4(), None
    chosen = serializers.UUIDField().run_validation(fields_of(request)["uuid"])
    earlier = made.filter(uuid=chosen).first()
    if earlier and getattr(earlier, "created_by_id", None) != request.user.pk:
        raise serializers.ValidationError({"uuid": "This id is in use."})
    return chosen, earlier


def sent_meanwhile[Made: Model](
    made: QuerySet[Made], request: Request, chosen: uuid.UUID
) -> Made | None:
    """What the same phone made of this id since ``sent_before`` looked.

    Call it in the transaction that stores the new one. The database would take the
    same id twice, because old archives may have doubles. So the second request
    waits here until the first one is stored, or has failed.
    """
    if connection.vendor == "postgresql":  # SQLite has only one writer anyway
        with connection.cursor() as cursor:
            cursor.execute(
                "SELECT pg_advisory_xact_lock(hashtextextended(%s, 0))",
                [str(chosen)],
            )
    return sent_before(made, request)[1]


def _folder(upload: PartialUpload) -> str:
    return f"uploads/{upload.pk}/"


def _parts(upload: PartialUpload) -> int:
    return -(-upload.size // PART_SIZE)


def _stored(upload: PartialUpload) -> list[str]:
    try:
        return default_storage.listdir(_folder(upload))[1]
    except FileNotFoundError:  # a storage with real folders, before the first part
        return []


def _received(upload: PartialUpload) -> list[int]:
    # The same part two times at one moment: the second got another name, "0_x7Fq"
    return sorted(int(name) for name in _stored(upload) if name.isdecimal())


def delete_parts(upload: PartialUpload) -> None:
    for name in _stored(upload):
        default_storage.delete(f"{_folder(upload)}{name}")


def whole_file(upload: PartialUpload) -> TemporaryUploadedFile:
    """Join the parts to the same kind of object that a normal upload gives."""
    if _received(upload) != list(range(_parts(upload))):
        raise serializers.ValidationError({"upload_id": "Some parts are missing."})
    whole = TemporaryUploadedFile(upload.name, upload.content_type, upload.size, None)
    for number in range(_parts(upload)):
        name = f"{_folder(upload)}{number}"
        part = default_storage.read_whole(name)  # type: ignore[attr-defined]  # TYPE_DEBT: LinkedStorage method, unknown to Django's stubs
        if len(part) != min(upload.size - number * PART_SIZE, PART_SIZE):
            # Better no recording than one with a hole in it
            raise OSError(f"Part {number} of upload {upload.pk} has a wrong length")
        whole.write(part)
    whole.seek(0)
    return whole


def finish(upload: PartialUpload, made: uuid.UUID) -> None:
    """Keep what it became: when the answer got lost, the browser asks again.

    Then call ``delete_parts``, but only when what was made is surely stored.
    """
    upload.finished_as = made
    upload.save(update_fields=["finished_as"])


def forget_old_uploads(now: datetime | None = None) -> int:
    """Delete the parts that nobody came back for."""
    old = PartialUpload.objects.filter(created_at__lt=(now or timezone.now()) - KEEP)
    count = 0
    for upload in old:
        delete_parts(upload)
        upload.delete()
        count += 1
    if count:
        log.info("old_uploads_forgotten", count=count)
    return count


class _RawParser(BaseParser):
    media_type = "*/*"

    def parse(  # type: ignore[override]  # TYPE_DEBT: the stubs know only parsers of forms
        self,
        stream: IO[Any],
        media_type: str | None = None,
        parser_context: Mapping[str, Any] | None = None,
    ) -> bytes:
        # One byte more than allowed is enough to see that it is too long
        data: bytes = stream.read(PART_SIZE + 1)
        return data


class PartialUploadSerializer(serializers.ModelSerializer):
    size = serializers.IntegerField(min_value=1, max_value=MAX_SIZE)

    class Meta:
        model = PartialUpload
        fields = ("id", "name", "content_type", "size")
        read_only_fields = ("id",)


class PartialUploadsView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request: Request) -> Response:
        wanted = PartialUploadSerializer(data=request.data)
        wanted.is_valid(raise_exception=True)
        upload = wanted.save(user=request.user)
        return Response(
            {"id": upload.pk, "part_size": PART_SIZE, "received": []},
            status=status.HTTP_201_CREATED,
        )


class PartialUploadView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request: Request, upload_id: uuid.UUID) -> Response:
        upload = find_upload(request, upload_id)
        # A finished one has no parts any more; a new recording needs a new upload
        if upload.finished_as:
            return Response(status=status.HTTP_404_NOT_FOUND)
        return Response(
            {"id": upload.pk, "part_size": PART_SIZE, "received": _received(upload)}
        )


class PartThrottle(WriteThrottle):
    """One film has hundreds of parts, and they must not use up a person's notes.

    6000 parts are 12 GB an hour: the largest file twice. There is a limit because
    nothing else stops parts that never become a recording; they stay for a week.
    """

    scope = "part"
    user_rate = "6000/hour"


class UploadPartView(APIView):
    permission_classes = [IsAuthenticated]
    parser_classes = [_RawParser]
    throttle_classes = [ReadThrottle, PartThrottle]

    def put(self, request: Request, upload_id: uuid.UUID, number: int) -> Response:
        upload = get_object_or_404(
            PartialUpload, pk=upload_id, user=request.user, finished_as=None
        )
        left = upload.size - number * PART_SIZE
        if len(request.data) != min(left, PART_SIZE):
            # Also a part that the network cut: it must never count as received
            return Response(
                {"detail": "This part has the wrong length."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        name = f"{_folder(upload)}{number}"
        # The storage never replaces a file: a second one would get another name
        if not default_storage.exists(name):
            default_storage.save(name, ContentFile(request.data))
        return Response(status=status.HTTP_204_NO_CONTENT)
