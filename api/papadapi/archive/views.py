from __future__ import annotations

import uuid
from collections import Counter, defaultdict
from datetime import timedelta
from typing import TYPE_CHECKING, Any, cast

import structlog
from django.core.files.base import ContentFile
from django.core.files.storage import default_storage
from django.db import transaction
from django.db.models import Q
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import mixins, serializers, status, viewsets
from rest_framework.decorators import action
from rest_framework.permissions import (
    AllowAny,
    IsAuthenticated,
    IsAuthenticatedOrReadOnly,
)
from rest_framework.response import Response
from rest_framework.views import APIView

if TYPE_CHECKING:
    from collections.abc import Iterable

    from django.core.files.uploadedfile import UploadedFile
    from django.db.models import QuerySet
    from rest_framework.request import Request

    from papadapi.users.models import User

from papadapi.archive.permissions import (
    IsArchiveCopyAllowed,
    IsArchiveCreateOrReadOnly,
    IsArchiveTaggerOrReadOnly,
    IsArchiveUpdateOrReadOnly,
)
from papadapi.archive.signals import media_copied
from papadapi.archive.when import in_year
from papadapi.common.activity import Did, Kind, write_down
from papadapi.common.answers import read_answers
from papadapi.common.authentication import InternalServiceKeyAuthentication
from papadapi.common.bin import IN_BIN, erase_files
from papadapi.common.body import fields_of
from papadapi.common.functions import (
    add_tags,
    build_group_filter,
    build_text_filter,
    find_tags,
    is_truthy,
    tag_with,
    with_any,
)
from papadapi.common.mixins import TagAddMixin, TagRemoveMixin
from papadapi.common.models import FileProof, Group
from papadapi.common.permissions import (
    IsGroupOwnerMemberOrReadOnly,
    user_can_change,
    visible_items,
)
from papadapi.common.photos import small_photo
from papadapi.common.serializers import (
    CustomPageNumberPagination,
)
from papadapi.common.stats import daily_counts
from papadapi.common.uploads import find_upload, finish, sent_before, whole_file
from papadapi.users.permissions import IsSuperUser

from .conversion import conversion_failed, start_conversion
from .cutting import cut_file
from .models import Favourite, MediaStore
from .serializers import CareSerializer, MediaStoreSerializer
from .words import Line, index, index_stored, said_where

log = structlog.get_logger(__name__)


def _write_down(request: Request, did: str, media: MediaStore) -> None:
    write_down(request.user, media.group, did, Kind.RECORDING, media.name, media.uuid)


class MediaStoreRemoveTag(
    TagRemoveMixin,
    mixins.RetrieveModelMixin,
    mixins.UpdateModelMixin,
    viewsets.GenericViewSet,
):
    """Remove Tag from a media."""

    queryset = MediaStore.objects.filter(is_delete=False)
    serializer_class = MediaStoreSerializer
    permission_classes = [IsArchiveTaggerOrReadOnly]
    pagination_class = CustomPageNumberPagination
    lookup_field = "uuid"
    lookup_url_kwarg = "uuid"


class MediaStoreAddTag(
    TagAddMixin,
    mixins.RetrieveModelMixin,
    mixins.UpdateModelMixin,
    viewsets.GenericViewSet,
):
    """Add Tag to a media."""

    queryset = MediaStore.objects.filter(is_delete=False)
    serializer_class = MediaStoreSerializer
    permission_classes = [IsArchiveTaggerOrReadOnly]
    pagination_class = CustomPageNumberPagination
    lookup_field = "uuid"
    lookup_url_kwarg = "uuid"


class MediaStoreUpdateSet(
    mixins.RetrieveModelMixin, mixins.UpdateModelMixin, viewsets.GenericViewSet
):

    """
    Update a given media set
    """

    queryset = MediaStore.objects.filter(is_delete=False).shown()
    serializer_class = MediaStoreSerializer
    permission_classes = [IsArchiveUpdateOrReadOnly]

    lookup_field = "uuid"
    lookup_url_kwarg = "uuid"
    pagination_class = CustomPageNumberPagination

    def update(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        data = fields_of(request)
        m = self.get_object()

        m.name = data.get("name", m.name)
        m.description = data.get("description", m.description)
        if "extra_group_response" in data:
            m.extra_group_response = read_answers(
                m.group, data["extra_group_response"], old=m.extra_group_response
            )
        if "is_public" in data:
            m.is_public = is_truthy(data["is_public"])
        care = CareSerializer(m, data=data, partial=True)
        care.is_valid(raise_exception=True)
        for name, value in care.validated_data.items():
            setattr(m, name, value)
        if m.opens_on:
            m.is_public = False
        m.save()
        _write_down(request, Did.CHANGED, m)
        serializer = MediaStoreSerializer(m)
        return Response(serializer.data)

    def destroy(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        instance = self.get_object()
        self.perform_destroy(instance)
        _write_down(request, Did.REMOVED, instance)
        return Response(status=status.HTTP_204_NO_CONTENT)

    def perform_destroy(self, instance: MediaStore) -> None:
        instance.put_in_bin()

    @action(detail=True, methods=["post"])
    def restore(self, request: Request, uuid: str) -> Response:
        """Take it back from the bin."""
        item = get_object_or_404(
            MediaStore, uuid=uuid, **IN_BIN
        )
        self.check_object_permissions(request, item)
        item.take_from_bin()
        _write_down(request, Did.RESTORED, item)
        return Response(MediaStoreSerializer(item).data)


    @action(detail=True, methods=["post"])
    def convert(self, request: Request, uuid: str) -> Response:
        """Try a failed conversion again."""
        media = self.get_object()
        if not conversion_failed(media):
            return Response(
                {"detail": "Nothing to try again."}, status=status.HTTP_409_CONFLICT
            )
        job_id = start_conversion(media)
        return Response({**MediaStoreSerializer(media).data, "job_id": job_id})


class OfRecordingView(APIView):
    """A file that belongs to a recording; for who may change the recording."""

    permission_classes = [IsAuthenticated]

    def _media(self, request: Request, uuid: uuid.UUID) -> MediaStore:
        media = get_object_or_404(MediaStore, uuid=uuid, is_delete=False)
        if not user_can_change(request.user, media.group, media.created_by_id):
            self.permission_denied(request)
        return media


class CoverView(OfRecordingView):
    """The photo that shows a recording in a list."""

    def post(self, request: Request, uuid: uuid.UUID) -> Response:
        media = self._media(request, uuid)
        photo = request.FILES.get("cover")
        small = small_photo(photo) if photo else None
        if small is None:
            return Response(
                {"cover": "A photo is needed."}, status=status.HTTP_400_BAD_REQUEST
            )
        self._change(media, ContentFile(small, "cover.jpg"))
        return Response(MediaStoreSerializer(media).data)

    def delete(self, request: Request, uuid: uuid.UUID) -> Response:
        self._change(self._media(request, uuid), "")
        return Response(status=status.HTTP_204_NO_CONTENT)

    @staticmethod
    def _change(media: MediaStore, cover: ContentFile | str) -> None:
        old = {name for f in (media.cover, media.cover_small) if (name := f.name)}
        media.cover = cover
        media.save(update_fields=["cover", "cover_small"])
        if old:
            soon = timezone.now() + timedelta(days=2)
            transaction.on_commit(lambda: erase_files(old, soon))


class ConsentView(OfRecordingView):
    """The voice of the speaker who says yes to a recording."""

    def get(self, request: Request, uuid: uuid.UUID) -> Response:
        media = self._media(request, uuid)
        if not media.consent:
            return Response(status=status.HTTP_404_NOT_FOUND)
        return Response({"url": media.consent.url})

    def post(self, request: Request, uuid: uuid.UUID) -> Response:
        media = self._media(request, uuid)
        voice = request.FILES.get("consent")
        kind = (voice and voice.content_type) or ""
        if not voice or not voice.size or not kind.startswith(("audio/", "video/")):
            return Response(
                {"consent": "Sound or video is needed."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        if media.consent:
            # It is a proof: a person must take the old one away on purpose
            return Response(status=status.HTTP_409_CONFLICT)
        media.consent = voice
        media.consent_at = timezone.now()
        media.save(update_fields=["consent", "consent_at"])
        return Response(MediaStoreSerializer(media).data)

    def delete(self, request: Request, uuid: uuid.UUID) -> Response:
        media = self._media(request, uuid)
        name = media.consent.name
        media.consent = ""
        media.consent_at = None
        media.save(update_fields=["consent", "consent_at"])
        if name:
            # At once, also a file of today: the speaker may have asked for it
            soon = timezone.now() + timedelta(days=2)
            transaction.on_commit(lambda: erase_files({name}, soon))
        return Response(status=status.HTTP_204_NO_CONTENT)


class MediaStoreUploadFileView(
    mixins.UpdateModelMixin, viewsets.GenericViewSet
):
    """
    Upload file to an existing archive record
    """

    queryset = MediaStore.objects.filter(is_delete=False)
    permission_classes = [IsArchiveCreateOrReadOnly]

    serializer_class = MediaStoreSerializer
    pagination_class = CustomPageNumberPagination

    lookup_field = "uuid"
    lookup_url_kwarg = "uuid"

    def update(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        my_file = request.FILES.get('upload')
        media = self.get_object()
        if not my_file:
            raise serializers.ValidationError({"upload": "A file is needed."})

        media.upload = my_file
        media.orig_name = my_file.name
        media.file_extension = my_file.content_type
        media.orig_size = my_file.size
        media.save()
        return Response(status=status.HTTP_204_NO_CONTENT)

class MediaStoreCreateSet(
    mixins.CreateModelMixin, mixins.ListModelMixin, viewsets.GenericViewSet
):
    """
    Creates MediaStore
    """

    queryset = MediaStore.objects.filter(is_delete=False)
    permission_classes = [IsArchiveCreateOrReadOnly]

    serializer_class = MediaStoreSerializer
    pagination_class = CustomPageNumberPagination

    def get_queryset(self) -> QuerySet[MediaStore] | None:  # type: ignore[override]  # TYPE_DEBT: returns None for empty search
        query = None
        search_query = self.request.GET.get("search")
        search_where = self.request.GET.get("searchWhere",None)
        search_from = self.request.GET.get("searchFrom",None)
        search_collections = self.request.GET.get("searchCollections",None)

        if search_query:
            query = build_text_filter(
                MediaStore,
                search_query,
                {
                    "name": "name",
                    "description": "description",
                    "tags": "tags__name",
                    "speaker": "speaker",
                    "words": "spoken__text",
                },
                search_where,
            )

        group_query = build_group_filter(
            self.request.user, search_from, search_collections,
        )

        if query and group_query:
            final_query = query & group_query
        else:
            final_query = query or group_query

        # The whole name, so that Asha does not give Ashas aunt
        for param, field in (
            ("speaker", "speaker"),
            ("language", "language"),
        ):
            wanted = self.request.GET.get(param, "").strip()
            if wanted:
                exact = Q(**{f"{field}__iexact": wanted})
                final_query = final_query & exact if final_query else exact

        tag = self.request.GET.get("tag", "").strip()
        if tag:
            tagged = with_any(MediaStore, tags__name__iexact=tag)
            final_query = final_query & tagged if final_query else tagged

        year = self.request.GET.get("year")
        if year:
            final_query = final_query & in_year(year) if final_query else in_year(year)

        if "favourite" in self.request.GET:
            mine = Favourite.objects.filter(user=self.request.user.pk)
            chosen = Q(pk__in=mine.values("recording"))
            final_query = final_query & chosen if final_query else chosen

        # mediaType filter: narrows by MIME prefix (audio/video/image).
        # Unknown values silently ignored — no 400, preserves existing client behaviour.
        _ALLOWED_MEDIA_TYPES: frozenset[str] = frozenset({"audio", "video", "image"})
        media_type_param = self.request.GET.get("mediaType")
        if media_type_param in _ALLOWED_MEDIA_TYPES:
            media_type_q = Q(file_extension__startswith=media_type_param)
            final_query = final_query & media_type_q if final_query else media_type_q

        # Without the id, pages can repeat or skip a recording
        newest_first = self.request.GET.get("order") == "newest"
        order = ("-created_at", "-id") if newest_first else ("created_at", "id")

        if final_query:
            return (
                MediaStore.objects.filter(final_query & Q(is_delete=False))
                .shown()
                .order_by(*order)
            )
        else:
            return None

    def list(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        response = super().list(request, *args, **kwargs)
        word = request.GET.get("search")
        if word:
            said_where(response.data["results"], word)
        return response

    def create(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        data = fields_of(request)
        chosen, earlier = sent_before(MediaStore.objects.all(), request)
        if earlier:
            return Response({**MediaStoreSerializer(earlier).data, "job_id": None})
        partial = None
        if "upload_id" in data:
            partial = find_upload(request, data["upload_id"])
            if partial.finished_as:
                made = get_object_or_404(MediaStore, uuid=partial.finished_as)
                return Response({**MediaStoreSerializer(made).data, "job_id": None})
            files: UploadedFile = whole_file(partial)
        elif sent := request.FILES.get("upload"):
            files = sent
        else:
            return Response(
                {"detail": "Media missing"}, status=status.HTTP_400_BAD_REQUEST
            )
        if data.get("cut_start") or data.get("cut_end"):
            files = cut_file(files, data.get("cut_start"), data.get("cut_end"))
        group = data.get("group")
        if group:
            if "name" not in data or data["name"] == "":
                return Response(
                    {"detail": "Name not found"}, status=status.HTTP_400_BAD_REQUEST
                )
            name = data["name"]
            description = data.get("description", "")
            care = CareSerializer(data=data, partial=True)
            care.is_valid(raise_exception=True)
            group_instance = Group.objects.get(id=group)
            group_extra_response = read_answers(
                group_instance, data.get("extra_group_response")
            )
            # Before the recording is stored: a wrong tag must not cost the upload
            tags = find_tags(data.get("tags", "").split(","))

            try:
                m = MediaStore.objects.create(
                    uuid=chosen,
                    name=name,
                    description=description,
                    speaker=care.validated_data.get("speaker", ""),
                    language=care.validated_data.get("language", ""),
                    happened=care.validated_data.get("happened", ""),
                    group=group_instance,
                    extra_group_response=group_extra_response,
                    created_by=request.user,  # type: ignore[misc]  # TYPE_DEBT: view requires auth; user is always User
                )
                m.upload = files
                m.orig_name = files.name or ""
                m.orig_size = files.size or 0
                m.file_extension = files.content_type or ""
                if m.file_extension.startswith("image/"):
                    small = small_photo(files)
                    if small:  # so that lists do not load the large one
                        m.cover = ContentFile(small, "cover.jpg")
                    files.seek(0)
                m.save()

                job_id = start_conversion(m)
                if partial:
                    finish(partial, m.uuid)
                _write_down(request, Did.ADDED, m)

            except Exception as e:  # noqa: BLE001 — cleanup handler for any file-upload failure; narrowing is impractical
                # Clean up: delete metadata if the file upload failed
                if m.pk:  # Check if the instance was saved to the database
                    m.delete()
                return Response(
                    {"detail": f"An error occurred: {e!s}"},
                    status=status.HTTP_500_INTERNAL_SERVER_ERROR,
                )
            # After the clean-up above: a problem with a tag never costs a recording
            add_tags(m, tags)
            return Response({**MediaStoreSerializer(m).data, "job_id": job_id})
        else:
            return Response(
                {"detail": "Group data missing"}, status=status.HTTP_400_BAD_REQUEST
            )

class MediaStoreCopySet(
    mixins.UpdateModelMixin, mixins.ListModelMixin, viewsets.GenericViewSet
):
    """
    Creates MediaStore
    """

    queryset = MediaStore.objects.filter(is_delete=False)
    permission_classes = [IsArchiveCopyAllowed]
    lookup_field = "uuid"
    lookup_url_kwarg = "uuid"
    serializer_class = MediaStoreSerializer
    pagination_class = CustomPageNumberPagination

    def update(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        data = fields_of(request)
        obj_uuid = self.kwargs["uuid"]
        group_to = Group.objects.get(id=data["to_group"])
        old_media = MediaStore.objects.get(uuid=obj_uuid)
        m = MediaStore.objects.get(uuid=obj_uuid)  # clone source — pk nulled below
        m.pk = None
        m._state.adding = True
        m.group = group_to
        m.extra_group_response = read_answers(
            group_to, data.get("extra_group_response"), old=m.extra_group_response
        )
        m.uuid = uuid.uuid4()
        m.receipt_key = ""  # the paper of the speaker is for the first one
        m.origin = None  # a copy is a new thing, also for other archives
        m.created_by = cast("User", request.user)
        m.save()
        index(m, [Line(n.start, n.end, n.text) for n in old_media.spoken.all()])
        _write_down(request, Did.ADDED, m)
        copy_tags = is_truthy(data.get("copy_tags", False))
        if copy_tags:
            tag_with(m, [tag.name for tag in old_media.tags.all()])
        if is_truthy(data.get("copy_annotations", False)):
            media_copied.send(
                sender=self.__class__,
                old_uuid=str(obj_uuid),
                new_uuid=str(m.uuid),
                copy_tags=copy_tags,
            )
        serializer = MediaStoreSerializer(m)
        return Response(serializer.data)

class InstanceMediaStats(viewsets.GenericViewSet):
    permission_classes = [IsSuperUser]

    def list(self, request: Request) -> Response:
        return Response(daily_counts(MediaStore.objects.filter(is_delete=False)))


class FavouriteView(APIView):
    permission_classes = [IsAuthenticated]

    def _media(self, request: Request, uuid: uuid.UUID) -> MediaStore:
        readable = MediaStore.objects.filter(
            visible_items(request.user), is_delete=False
        )
        return get_object_or_404(readable, uuid=uuid)

    def get(self, request: Request, uuid: uuid.UUID) -> Response:
        mine = self._media(request, uuid).favourite_set.filter(user=request.user.pk)
        return Response({"chosen": mine.exists()})

    def put(self, request: Request, uuid: uuid.UUID) -> Response:
        media = self._media(request, uuid)
        user = cast("User", request.user)
        Favourite.objects.get_or_create(user=user, recording=media)
        return Response(status=status.HTTP_204_NO_CONTENT)

    def delete(self, request: Request, uuid: uuid.UUID) -> Response:
        # Also when it is not readable any more
        Favourite.objects.filter(user=request.user.pk, recording__uuid=uuid).delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class ProofView(APIView):
    """The fingerprint of the file, and when it was last the same."""

    permission_classes = [IsAuthenticatedOrReadOnly]

    def get(self, request: Request, uuid: uuid.UUID) -> Response:
        readable = MediaStore.objects.filter(
            visible_items(request.user), is_delete=False
        )
        media = get_object_or_404(readable, uuid=uuid)
        proof = FileProof.objects.filter(name=media.upload.name).values(
            "size", "sha256", "since", "checked_at", "state"
        )
        return Response({"proof": proof.first()})


def _names(used: Iterable[str]) -> list[dict[str, object]]:
    """Each name once, as most people spell it, with how often it is used."""
    spelled: dict[str, Counter[str]] = defaultdict(Counter)
    for name in used:
        spelled[name.strip().lower()][name.strip()] += 1
    return [
        {"name": ways.most_common(1)[0][0], "count": ways.total()}
        for _, ways in sorted(spelled.items())
    ]


class SpeakersView(APIView):
    """Who speaks in a collection, for who may read the recordings."""

    permission_classes = [IsGroupOwnerMemberOrReadOnly]

    def get(self, request: Request, id: int) -> Response:
        group = get_object_or_404(Group, id=id)
        spoken = MediaStore.objects.filter(
            visible_items(request.user), group=group, is_delete=False
        ).exclude(speaker="")
        return Response(_names(spoken.values_list("speaker", flat=True)))


class LanguagesView(APIView):
    """What is spoken in the recordings that this person may read."""

    permission_classes = [AllowAny]

    def get(self, request: Request) -> Response:
        spoken = MediaStore.objects.filter(
            build_group_filter(request.user, None, None, request.GET.get("group")),
            is_delete=False,
        ).exclude(language="")
        return Response(_names(spoken.values_list("language", flat=True)))


class GroupMediaStats(viewsets.GenericViewSet):
    permission_classes = [IsGroupOwnerMemberOrReadOnly]
    lookup_field = "id"

    def retrieve(self, request: Request, id: str) -> Response:
        group = get_object_or_404(Group, id=id)
        seen = MediaStore.objects.filter(
            visible_items(request.user), group=group, is_delete=False
        )
        return Response(daily_counts(seen))


class MediaStoreTranscriptView(APIView):
    """POST /api/v1/archive/<uuid>/transcript/ — store a WebVTT file for a media item.

    Called by the transcribe worker after Whisper finishes.  Authenticated via
    the ``X-Internal-Key`` header (must match ``settings.INTERNAL_SERVICE_KEY``).
    Storing the VTT through Django's default storage backend lets us reuse
    whatever backend (MinIO, S3) is already configured.
    """

    permission_classes = [AllowAny]
    authentication_classes = [InternalServiceKeyAuthentication]

    def post(self, request: Request, uuid: str) -> Response:
        vtt_file = request.FILES.get("vtt")
        if not vtt_file:
            return Response(
                {"detail": "vtt file required."}, status=status.HTTP_400_BAD_REQUEST
            )

        try:
            m = MediaStore.objects.get(uuid=uuid)
        except MediaStore.DoesNotExist:
            return Response({"detail": "Not found."}, status=status.HTTP_404_NOT_FOUND)

        vtt_path = default_storage.save(f"transcripts/{uuid}.vtt", vtt_file)
        m.transcript_name = vtt_path
        m.save(update_fields=["transcript_name"])
        index_stored(m)
        log.info("transcript_saved", media_uuid=uuid, name=vtt_path)
        return Response({"transcript_vtt_url": default_storage.url(vtt_path)})
