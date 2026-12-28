"""Other versions: clean, with a hidden voice or face, a short part, chapters."""

from __future__ import annotations

import os
import tempfile
import uuid as uuid_module
from typing import TYPE_CHECKING, cast

import structlog
from django.core.files import File
from django.db import transaction
from django.http import FileResponse
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import serializers, status
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from papadapi.archive.chapters import read_chapters, read_turns
from papadapi.archive.conversion import start_conversion
from papadapi.archive.models import MediaStore
from papadapi.archive.serializers import MediaStoreSerializer
from papadapi.common.bin import erase_files
from papadapi.common.body import fields_of
from papadapi.common.face_tools import (
    Area,
    hide_in_photo,
    hide_in_video,
    read_areas,
)
from papadapi.common.ffmpeg import ConversionError
from papadapi.common.permissions import user_can_change, visible_items
from papadapi.common.sound_tools import clean, disguise, short_part
from papadapi.common.storage import internal_url
from papadapi.common.stored_files import fetched
from papadapi.queue import enqueue

if TYPE_CHECKING:
    import uuid

    from rest_framework.request import Request

    from papadapi.users.models import User

log = structlog.get_logger(__name__)

LONGEST_CLIP = 60


class _ChangeView(APIView):
    """For its author and the keepers."""

    permission_classes = [IsAuthenticated]

    def _media(self, request: Request, uuid: uuid.UUID) -> MediaStore:
        media = get_object_or_404(MediaStore, uuid=uuid, is_delete=False)
        if not user_can_change(request.user, media.group, media.created_by_id):
            self.permission_denied(request)
        return media


def _kind(media: MediaStore) -> str:
    return media.file_extension.split("/")[0]


# ── Clean sound ───────────────────────────────────────────────────────────────


class CleanSoundView(_ChangeView):
    def post(self, request: Request, uuid: uuid.UUID) -> Response:
        media = self._media(request, uuid)
        if _kind(media) != "audio":
            raise serializers.ValidationError({"sound": "Only for a sound."})
        return Response({"job_id": enqueue("clean_sound_task", media.pk)})

    def delete(self, request: Request, uuid: uuid.UUID) -> Response:
        media = self._media(request, uuid)
        name = media.clean_sound.name
        media.clean_sound = ""
        media.save(update_fields=["clean_sound"])
        if name:
            transaction.on_commit(lambda: erase_files({name}, timezone.now()))
        return Response(status=status.HTTP_204_NO_CONTENT)


def make_clean(media_id: int) -> None:
    media = MediaStore.objects.get(pk=media_id)
    with fetched(media.upload.name) as path:
        out = f"{path}.clean.m4a"
        clean(path, out)
        with open(out, "rb") as made:
            media.clean_sound = File(made, name="clean.m4a")
            media.save(update_fields=["clean_sound"])


# ── A hidden voice ────────────────────────────────────────────────────────────


class HideForm(serializers.Serializer):
    name = serializers.CharField(max_length=300)
    close_original = serializers.BooleanField(default=True)


class HideVoiceView(_ChangeView):
    """A new recording with another voice, and without a picture."""

    def post(self, request: Request, uuid: uuid.UUID) -> Response:
        media = self._media(request, uuid)
        form = HideForm(data=request.data)
        form.is_valid(raise_exception=True)
        if _kind(media) not in ("audio", "video"):
            raise serializers.ValidationError({"sound": "Nobody speaks here."})
        return _start_hiding("hide_voice_task", request, media, form)


def _start_hiding(
    task: str, request: Request, media: MediaStore, form: HideForm, *more: object
) -> Response:
    was_public = media.is_public
    if form.validated_data["close_original"]:
        media.is_public = False
        media.opens_on = None
        media.save(update_fields=["is_public", "opens_on"])
    new = uuid_module.uuid4()
    me = cast("User", request.user)
    name = form.validated_data["name"]
    job = enqueue(task, media.pk, str(new), me.pk, name, was_public, *more)
    return Response({"job_id": job, "uuid": str(new)})


def make_hidden(
    media_id: int, new: str, by: uuid.UUID, name: str, public: bool
) -> int:
    old = MediaStore.objects.get(pk=media_id)
    with fetched(old.upload.name) as path:
        out = f"{path}.hidden.m4a"
        disguise(path, out)
        return _store_hidden(old, out, "audio/mp4", new, by, name, public=public)


def _store_hidden(
    old: MediaStore,
    out: str,
    kind: str,
    new: str,
    by: uuid.UUID,
    name: str,
    *,
    public: bool,
) -> int:
    """Nothing that can name the person goes along: no description, no photo."""
    file_name = f"hidden{os.path.splitext(out)[1]}"
    with open(out, "rb") as made, transaction.atomic():
        media = MediaStore(
            uuid=uuid_module.UUID(new),
            name=name,
            group=old.group,
            created_by_id=by,
            is_public=public,
            language=old.language,
            happened=old.happened,
            licence=old.licence,
            warning=old.warning,
            orig_name=file_name,
            orig_size=os.path.getsize(out),
            file_extension=kind,
        )
        media.upload = File(made, name=file_name)
        media.save()
        media.tags.set(old.tags.all())
    start_conversion(media)
    return media.pk


# ── A hidden face ─────────────────────────────────────────────────────────────


class HideFacesView(_ChangeView):
    """A new photo or video in which some parts cannot be seen."""

    def post(self, request: Request, uuid: uuid.UUID) -> Response:
        media = self._media(request, uuid)
        form = HideForm(data=request.data)
        form.is_valid(raise_exception=True)
        if _kind(media) not in ("image", "video"):
            raise serializers.ValidationError({"areas": "Nothing to see here."})
        areas = read_areas(fields_of(request).get("areas"))
        if areas is None:
            raise serializers.ValidationError({"areas": "Mark each face."})
        rows = [list(area) for area in areas]
        return _start_hiding("hide_faces_task", request, media, form, rows)


def make_faceless(
    media_id: int,
    new: str,
    by: uuid.UUID,
    name: str,
    public: bool,
    rows: list[list[float | None]],
) -> int:
    old = MediaStore.objects.get(pk=media_id)
    areas = [Area(*row) for row in rows]  # type: ignore[arg-type]
    with fetched(old.upload.name) as path:
        if _kind(old) == "image":
            out, kind = f"{path}.hidden.jpg", "image/jpeg"
            hide_in_photo(path, areas, out)
        else:
            out, kind = f"{path}.hidden.mp4", "video/mp4"
            hide_in_video(path, areas, out)
        return _store_hidden(old, out, kind, new, by, name, public=public)


# ── A short part to share ─────────────────────────────────────────────────────


class ClipForm(serializers.Serializer):
    start = serializers.FloatField(min_value=0, max_value=10_000_000)
    seconds = serializers.FloatField(min_value=1, max_value=LONGEST_CLIP)


class ClipView(APIView):
    """Makes the file and forgets it. It is a POST because it is work."""

    permission_classes = [AllowAny]

    def post(self, request: Request, uuid: uuid.UUID) -> FileResponse:
        readable = MediaStore.objects.filter(
            visible_items(request.user), is_delete=False
        )
        media = get_object_or_404(readable, uuid=uuid)
        form = ClipForm(data=request.data)
        form.is_valid(raise_exception=True)
        start, seconds = form.validated_data["start"], form.validated_data["seconds"]
        # A comparison with NaN is never true, so the limits let it through
        if start != start or seconds != seconds:
            raise serializers.ValidationError({"start": "A number is needed."})
        kind = _kind(media)
        if kind not in ("audio", "video"):
            raise serializers.ValidationError({"start": "Nothing plays here."})
        video = kind == "video"
        ending, mime = ("mp4", "video/mp4") if video else ("m4a", "audio/mp4")
        with tempfile.TemporaryDirectory() as folder:
            out = f"{folder}/clip.{ending}"
            try:
                short_part(internal_url(media.upload), start, seconds, out, video=video)
            except ConversionError as exc:
                raise serializers.ValidationError(
                    {"start": "Nothing plays there."}
                ) from exc
            # An open file stays readable after its folder is gone
            made = open(out, "rb")  # noqa: SIM115 — the response closes it
        return FileResponse(made, content_type=mime, filename=f"clip.{ending}")


# ── Chapters ──────────────────────────────────────────────────────────────────


class ChaptersView(_ChangeView):
    def put(self, request: Request, uuid: uuid.UUID) -> Response:
        media = self._media(request, uuid)
        chapters = read_chapters(fields_of(request).get("chapters"))
        if chapters is None:
            raise serializers.ValidationError(
                {"chapters": "Each needs its own time and a name."}
            )
        media.chapters = chapters
        media.save(update_fields=["chapters"])
        return Response(MediaStoreSerializer(media).data)


class TurnsView(_ChangeView):
    """Who speaks when. A person says it; no program listens for it."""

    def put(self, request: Request, uuid: uuid.UUID) -> Response:
        media = self._media(request, uuid)
        turns = read_turns(fields_of(request).get("turns"))
        if turns is None:
            raise serializers.ValidationError(
                {"turns": "Each needs its own time and a name."}
            )
        media.turns = turns
        media.save(update_fields=["turns"])
        return Response(MediaStoreSerializer(media).data)
