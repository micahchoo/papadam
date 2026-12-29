"""Join tags that mean the same: "song", "songs" and "Song"."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from django.db import transaction
from django.shortcuts import get_object_or_404
from rest_framework import serializers, status
from rest_framework.response import Response
from rest_framework.views import APIView

from papadapi.archive.models import MediaStore
from papadapi.common.functions import count_tags, find_tags
from papadapi.common.models import Group, TagPicture, Tags
from papadapi.common.permissions import IsGroupOwnerMemberOrReadOnly

from .models import Annotation

if TYPE_CHECKING:
    from django.db.models import QuerySet
    from rest_framework.request import Request


class MergeForm(serializers.Serializer):
    tags = serializers.PrimaryKeyRelatedField(
        queryset=Tags.objects.all(), many=True, allow_empty=False
    )
    name = serializers.CharField(max_length=100)


class MergeTagsView(APIView):
    """All collections share the words, so this changes only what is in this one."""

    permission_classes = [IsGroupOwnerMemberOrReadOnly]

    @transaction.atomic
    def post(self, request: Request, id: int) -> Response:
        group = get_object_or_404(Group, id=id)
        form = MergeForm(data=request.data)
        form.is_valid(raise_exception=True)
        # The form has refused an empty name
        [kept] = find_tags([form.validated_data["name"]])
        old = [tag for tag in form.validated_data["tags"] if tag != kept]
        # One at a time: "song" to "songs" and "songs" to "song" at the same moment
        # would take both from a recording that has both. The tags wait and not the
        # collection, because an import can hold that for hours.
        same = Tags.objects.filter(pk__in=[kept.pk, *(tag.pk for tag in old)])
        list(same.select_for_update(no_key=True).order_by("pk"))
        # Also what is in the bin: it can come back
        for model, column in ((MediaStore, "mediastore"), (Annotation, "annotation")):
            links: QuerySet[Any] = model.tags.through._default_manager.all()
            doubled = links.filter(**{f"{column}__group": group}, tags__in=old)
            things = doubled.values_list(f"{column}_id", flat=True).distinct()
            links.bulk_create(
                [links.model(**{f"{column}_id": pk, "tags": kept}) for pk in things],
                ignore_conflicts=True,  # it can have the kept tag already
            )
            # Only where the kept tag is: what somebody tags at this moment stays
            doubled.filter(**{f"{column}__tags": kept}).delete()
        pictures = TagPicture.objects.filter(group=group)
        first = pictures.filter(tag__in=old).first()
        if first and not pictures.filter(tag=kept).exists():
            first.tag = kept
            first.save()
        pictures.filter(tag__in=old).delete()
        count_tags([kept, *old])
        return Response({"id": kept.pk, "name": kept.name}, status=status.HTTP_200_OK)
