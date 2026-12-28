"""Join tags that mean the same: "song", "songs" and "Song"."""

from __future__ import annotations

from typing import TYPE_CHECKING

from django.db import transaction
from django.shortcuts import get_object_or_404
from rest_framework import serializers, status
from rest_framework.response import Response
from rest_framework.views import APIView

from papadapi.archive.models import MediaStore
from papadapi.common.functions import create_or_update_tag, recalculate_tag_count
from papadapi.common.models import Group, TagPicture, Tags
from papadapi.common.permissions import IsGroupOwnerMemberOrReadOnly

from .models import Annotation

if TYPE_CHECKING:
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
        kept = create_or_update_tag(form.validated_data["name"])
        if kept is None:
            raise serializers.ValidationError({"name": "A name is needed."})
        old = [tag for tag in form.validated_data["tags"] if tag != kept]
        # Also what is in the bin: it can come back
        for model in (MediaStore, Annotation):
            things = model.objects.filter(group=group, tags__in=old).distinct()
            for thing in things:
                thing.tags.add(kept)
                thing.tags.remove(*old)
        pictures = TagPicture.objects.filter(group=group)
        first = pictures.filter(tag__in=old).first()
        if first and not pictures.filter(tag=kept).exists():
            first.tag = kept
            first.save()
        pictures.filter(tag__in=old).delete()
        for tag in [kept, *old]:
            recalculate_tag_count(tag)
        return Response({"id": kept.pk, "name": kept.name}, status=status.HTTP_200_OK)
