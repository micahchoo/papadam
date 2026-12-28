"""A good spoken answer becomes a recording of its own."""

from __future__ import annotations

import mimetypes
import os
from typing import TYPE_CHECKING

from django.core.files import File
from django.shortcuts import get_object_or_404
from rest_framework import serializers, status
from rest_framework.response import Response
from rest_framework.views import APIView

from papadapi.archive.conversion import start_conversion
from papadapi.archive.models import MediaStore
from papadapi.common.activity import Did, Kind, write_down
from papadapi.common.stored_files import fetched

from .models import Annotation
from .permissions import IsAnnotateUpdateOrReadOnly

if TYPE_CHECKING:
    import uuid

    from rest_framework.request import Request


class NameForm(serializers.Serializer):
    name = serializers.CharField(max_length=500)
    description = serializers.CharField(
        max_length=2_000, required=False, default="", allow_blank=True
    )


class ToRecordingView(APIView):
    """For its author and the keepers: the words of a person move to a new place."""

    permission_classes = [IsAnnotateUpdateOrReadOnly]

    def post(self, request: Request, uuid: uuid.UUID) -> Response:
        note = get_object_or_404(Annotation, uuid=uuid, is_delete=False)
        self.check_object_permissions(request, note)
        form = NameForm(data=request.data)
        form.is_valid(raise_exception=True)
        kind = "video" if note.annotation_video else "audio"
        stored = note.annotation_video or note.annotation_audio
        if not stored or not note.group:
            raise serializers.ValidationError({"note": "Nobody speaks in this note."})
        with fetched(stored.name) as path, open(path, "rb") as sound:
            name = os.path.basename(path)
            # The type of .webm is video, also when only a voice is in it
            guess = (mimetypes.guess_type(name)[0] or "/webm").split("/")[1]
            made = MediaStore(
                name=form.validated_data["name"],
                description=form.validated_data["description"],
                group=note.group,
                created_by=note.created_by,
                is_public=note.is_public,
                orig_name=name,
                orig_size=os.path.getsize(path),
                file_extension=f"{kind}/{guess}",
            )
            made.upload = File(sound, name=name)
            made.save()
        start_conversion(made)
        write_down(
            request.user, made.group, Did.ADDED, Kind.RECORDING, made.name, made.uuid
        )
        return Response(
            {"uuid": str(made.uuid), "group": made.group.pk},
            status=status.HTTP_201_CREATED,
        )
