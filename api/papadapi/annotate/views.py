from __future__ import annotations

from typing import TYPE_CHECKING, Any, cast

from django.db.models import Q
from django.shortcuts import get_object_or_404
from rest_framework import mixins, status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response

if TYPE_CHECKING:
    from django.db.models import QuerySet
    from rest_framework.request import Request

    from papadapi.users.models import User

from papadapi.annotate.permissions import (
    IsAnnotateCreateOrReadOnly,
    IsAnnotateTaggerOrReadOnly,
    IsAnnotateUpdateOrReadOnly,
    to_uuid,
)
from papadapi.archive.models import MediaStore
from papadapi.common.activity import Did, Kind, write_down
from papadapi.common.bin import IN_BIN
from papadapi.common.body import fields_of
from papadapi.common.functions import (
    build_group_filter,
    build_text_filter,
    create_or_update_tag,
    recalculate_tag_count,
)
from papadapi.common.mixins import TagAddMixin, TagRemoveMixin
from papadapi.common.models import Group
from papadapi.common.permissions import IsGroupOwnerMemberOrReadOnly, visible_items
from papadapi.common.serializers import CustomPageNumberPagination
from papadapi.common.stats import daily_counts
from papadapi.common.uploads import sent_before
from papadapi.queue import enqueue
from papadapi.users.permissions import IsSuperUser

from .models import Annotation
from .serializers import AnnotationSerializer

_FILE_OF = {
    "image": "annotation_image",
    "audio": "annotation_audio",
    "video": "annotation_video",
}


def _only_the_file_of(note: Annotation, changes: dict[str, Any]) -> dict[str, None]:
    """When the kind changes, drop files of the old kind; ask for the new one."""
    kind = changes.get("annotation_type", note.annotation_type)
    if kind == note.annotation_type:
        return {}
    needed = _FILE_OF.get(kind)
    if needed and not (changes.get(needed) or getattr(note, needed)):
        raise ValidationError({needed: ["This kind of note needs a file."]})
    if kind == "media_ref" and not (
        changes.get("media_ref_uuid") or note.media_ref_uuid
    ):
        raise ValidationError({"media_ref_uuid": ["Choose a recording."]})
    return {field: None for field in _FILE_OF.values() if field != needed}


def write_down_note(request: Request, did: str, note: Annotation) -> None:
    """Under the name of its recording: a note has no name."""
    uuid = to_uuid(note.media_reference_id)
    on = MediaStore.objects.filter(uuid=uuid).first() if uuid else None
    if on:
        write_down(request.user, note.group, did, Kind.NOTE, on.name, on.uuid)


class AnnotationCreateSet(
    mixins.CreateModelMixin, mixins.ListModelMixin, viewsets.GenericViewSet
):
    """
    Creates and allows search of Annotation belonging to a media store
    """

    queryset = Annotation.objects.filter(is_delete=False)
    serializer_class = AnnotationSerializer
    permission_classes = [IsAnnotateCreateOrReadOnly]

    def get_queryset(self) -> QuerySet[Annotation]:
        query = None
        search_query = self.request.GET.get("search")
        search_where = self.request.GET.get("searchWhere", None)
        search_from = self.request.GET.get("searchFrom", None)
        search_collections = self.request.GET.get("searchCollections", None)

        if search_query:
            query = build_text_filter(
                Annotation,
                search_query,
                {"name": "annotation_text", "tags": "tags__name"},
                search_where,
            )

        annotation_type = self.request.GET.get("annotation_type")
        if annotation_type:
            type_query = Q(annotation_type=annotation_type)
            query = query & type_query if query else type_query

        group_query = build_group_filter(
            self.request.user,
            search_from,
            search_collections,
            group_param=self.request.GET.get("group"),
        )

        final_query = query & group_query if query else group_query
        if final_query:
            return (
                Annotation.objects.filter(final_query & Q(is_delete=False))
                .shown()
                .order_by("created_at", "id")
            )
        return Annotation.objects.none()

    def create(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        chosen, earlier = sent_before(Annotation.objects.all(), request)
        if earlier:
            return Response(AnnotationSerializer(earlier).data)
        serializer = AnnotationSerializer(
            data=request.data, context={"request": request}
        )
        serializer.is_valid(raise_exception=True)

        # The permission class has already proved that this media exists.
        media_uuid = str(to_uuid(serializer.validated_data["media_reference_id"]))
        m = serializer.save(
            uuid=chosen,
            created_by=cast("User", request.user),
            group=MediaStore.objects.get(uuid=media_uuid).group,
        )

        # File fields — assigned after create so upload_to functions run
        changed = False
        for field_name in ("annotation_image", "annotation_audio", "annotation_video"):
            f = request.FILES.get(field_name)
            if f:
                setattr(m, field_name, f)
                changed = True
        if changed:
            m.save()

        # Enqueue HLS transcoding for audio/video reply files
        if request.FILES.get("annotation_audio"):
            enqueue("transcode_annotation_audio", m.id)
        if request.FILES.get("annotation_video"):
            enqueue("transcode_annotation_video", m.id)

        # Tags — comma-separated string
        for tag in fields_of(request).get("tags", "").split(","):
            tag = tag.strip()
            if tag:
                tag_obj = create_or_update_tag(tag)
                if tag_obj:
                    m.tags.add(tag_obj)

        write_down_note(request, Did.ADDED, m)
        return Response(AnnotationSerializer(m).data, status=status.HTTP_201_CREATED)

class AnnotationRetreiveSet(
    mixins.RetrieveModelMixin,
    mixins.UpdateModelMixin,
    mixins.DestroyModelMixin,
    viewsets.GenericViewSet,
):

    """
    Retreive Annotations for a media
    """

    queryset = Annotation.objects.filter(is_delete=False)
    serializer_class = AnnotationSerializer
    permission_classes = [IsAnnotateUpdateOrReadOnly]
    pagination_class = CustomPageNumberPagination

    lookup_field = "uuid"
    lookup_url_kwarg = "uuid"

    def get_object(self) -> Annotation:
        obj = super().get_object()
        return obj  # type: ignore[no-any-return]  # TYPE_DEBT: DRF get_object returns Any

    def get_queryset(self) -> QuerySet[Annotation]:
        return Annotation.objects.filter(is_delete=False)

    def update(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        instance = self.get_object()
        # A note stays where it is. Otherwise its author could put it on a
        # recording of a collection that they may not add to.
        data = fields_of(request).copy()
        for fixed in ("media_reference_id", "reply_to"):
            data.pop(fixed, None)
        serializer = AnnotationSerializer(
            instance, data=data, partial=True, context={"request": request}
        )
        serializer.is_valid(raise_exception=True)
        m = serializer.save(**_only_the_file_of(instance, serializer.validated_data))

        # Tags — comma-separated string replaces existing set
        if "tags" in fields_of(request):
            for tag in m.tags.all():
                m.tags.remove(tag)
                recalculate_tag_count(tag)
            for tag_name in fields_of(request)["tags"].split(","):
                tag_name = tag_name.strip()
                if tag_name:
                    tag_obj = create_or_update_tag(tag_name)
                    if tag_obj:
                        m.tags.add(tag_obj)

        if request.FILES.get("annotation_audio"):
            enqueue("transcode_annotation_audio", m.id)
        if request.FILES.get("annotation_video"):
            enqueue("transcode_annotation_video", m.id)

        write_down_note(request, Did.CHANGED, m)
        return Response(AnnotationSerializer(m).data, status=status.HTTP_200_OK)

    def destroy(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        instance = self.get_object()
        self.perform_destroy(instance)
        write_down_note(request, Did.REMOVED, instance)
        return Response(status=status.HTTP_204_NO_CONTENT)

    def perform_destroy(self, instance: Annotation) -> None:
        instance.put_in_bin()

    @action(detail=True, methods=["post"])
    def restore(self, request: Request, uuid: str) -> Response:
        """Take it back from the bin."""
        item = get_object_or_404(
            Annotation, uuid=uuid, **IN_BIN
        )
        self.check_object_permissions(request, item)
        item.take_from_bin()
        write_down_note(request, Did.RESTORED, item)
        return Response(AnnotationSerializer(item).data)



class AnnotationAddTag(
    TagAddMixin,
    mixins.RetrieveModelMixin,
    mixins.UpdateModelMixin,
    viewsets.GenericViewSet,
):
    """Add Tag to an annotation."""

    queryset = Annotation.objects.filter(is_delete=False)
    serializer_class = AnnotationSerializer
    permission_classes = [IsAnnotateTaggerOrReadOnly]
    pagination_class = CustomPageNumberPagination
    lookup_field = "uuid"
    lookup_url_kwarg = "uuid"


class AnnotationRemoveTag(
    TagRemoveMixin,
    mixins.RetrieveModelMixin,
    mixins.UpdateModelMixin,
    viewsets.GenericViewSet,
):
    """Remove a Tag from an annotation."""

    queryset = Annotation.objects.filter(is_delete=False)
    serializer_class = AnnotationSerializer
    permission_classes = [IsAnnotateTaggerOrReadOnly]
    pagination_class = CustomPageNumberPagination
    lookup_field = "uuid"
    lookup_url_kwarg = "uuid"


class AnnotationByMediaRetreiveSet(mixins.RetrieveModelMixin, viewsets.GenericViewSet):

    """
    Retreive Annotations for a media
    """

    queryset = Annotation.objects.filter(is_delete=False)
    serializer_class = AnnotationSerializer
    permission_classes = (IsAnnotateCreateOrReadOnly,)
    pagination_class = CustomPageNumberPagination
    lookup_field = "uuid"
    lookup_url_kwarg = "uuid"

    def retrieve(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        media_id = self.kwargs["uuid"]
        queryset = Annotation.objects.filter(
            is_delete=False, media_reference_id=media_id
        ).shown()
        serializer = AnnotationSerializer(queryset, many=True)
        return Response(data=serializer.data, status=status.HTTP_200_OK)


class InstanceAnnotationStats(viewsets.GenericViewSet):
    permission_classes = [IsSuperUser]

    def list(self, request: Request) -> Response:
        return Response(daily_counts(Annotation.objects.filter(is_delete=False)))


class GroupAnnotationStats(viewsets.GenericViewSet):
    permission_classes = [IsGroupOwnerMemberOrReadOnly]
    lookup_field = "id"

    def retrieve(self, request: Request, id: str) -> Response:
        group = get_object_or_404(Group, id=id)
        seen = Annotation.objects.filter(
            visible_items(request.user), group=group, is_delete=False
        )
        return Response(daily_counts(seen))
