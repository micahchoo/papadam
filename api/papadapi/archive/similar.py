"""Other recordings with the same speaker, tags or year."""

from __future__ import annotations

from typing import TYPE_CHECKING

from django.db.models import Case, Count, F, IntegerField, Q, Value, When
from django.shortcuts import get_object_or_404
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from papadapi.archive.models import MediaStore
from papadapi.archive.serializers import MediaStoreSerializer
from papadapi.common.permissions import visible_items

if TYPE_CHECKING:
    import uuid

    from rest_framework.request import Request

    from papadapi.archive.models import MediaStoreQuerySet

SHOWN = 6
# The same voice says more than a shared tag; a tag says more than a year
_SPEAKER, _TAG, _YEAR = 5, 2, 1


def similar_to(media: MediaStore, readable: MediaStoreQuerySet) -> list[MediaStore]:
    def points(rule: Q | None, worth: int) -> Case | Value:
        if rule is None:
            return Value(0)
        return Case(When(rule, then=worth), default=0, output_field=IntegerField())

    speaker = Q(speaker__iexact=media.speaker) if media.speaker else None
    year = Q(happened__startswith=media.happened[:4]) if media.happened else None
    # Not as a list: with an empty one Django makes the whole answer empty
    tags = media.tags.values("pk")
    shared = Count("tags", filter=Q(tags__in=tags), distinct=True)
    # Without this the database counts the tags of every readable recording
    links = MediaStore.tags.through.objects.filter(tags__in=tags)
    related = Q(pk__in=links.values("mediastore"))
    for rule in (speaker, year):
        if rule is not None:
            related |= rule
    return list(
        readable.filter(related)
        .shown()
        .exclude(pk=media.pk)
        .annotate(shared=shared)
        .annotate(
            points=F("shared") * _TAG + points(speaker, _SPEAKER) + points(year, _YEAR)
        )
        .filter(points__gt=0)
        .order_by("-points", "-created_at", "-pk")[:SHOWN]
    )


class SimilarView(APIView):
    permission_classes = [AllowAny]

    def get(self, request: Request, uuid: uuid.UUID) -> Response:
        readable = MediaStore.objects.filter(
            visible_items(request.user), is_delete=False
        )
        media = get_object_or_404(readable, uuid=uuid)
        return Response(
            MediaStoreSerializer(similar_to(media, readable), many=True).data
        )
