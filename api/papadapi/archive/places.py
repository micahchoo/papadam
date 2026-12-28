"""Where a recording was made, on a map that the community drew or chose.

There is no map from the internet here. A drawing of the village has the names
that people use, works without a network, and tells no company which places the
community talks about.
"""

from __future__ import annotations

import math
from typing import TYPE_CHECKING

from django.core.files.base import ContentFile
from django.shortcuts import get_object_or_404
from rest_framework import serializers, status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from papadapi.common.activity import Did, Kind, write_down
from papadapi.common.bin import erase_at_once
from papadapi.common.models import Group
from papadapi.common.permissions import (
    IsGroupOwnerMemberOrReadOnly,
    user_can_change,
    visible_items,
)
from papadapi.common.photos import small_photo

from .models import MediaStore
from .serializers import MediaStoreSerializer

if TYPE_CHECKING:
    import uuid

    from rest_framework.request import Request

# People look closely at a map, so it has more points than another photo
_WIDEST = 3000


class PlaceForm(serializers.Serializer):
    """In percent of the picture of the map. A place can also be only a name."""

    place = serializers.CharField(max_length=120, allow_blank=True, default="")
    map_x = serializers.FloatField(allow_null=True, default=None)
    map_y = serializers.FloatField(allow_null=True, default=None)

    def validate(self, attrs: dict[str, float | None]) -> dict[str, float | None]:
        if read_spot(attrs["map_x"], attrs["map_y"]) is None and (
            attrs["map_x"] is not None or attrs["map_y"] is not None
        ):
            raise serializers.ValidationError({"map_x": "A place on the map."})
        return attrs


def read_spot(x: object, y: object) -> tuple[float, float] | None:
    for n in (x, y):
        if isinstance(n, bool) or not isinstance(n, int | float):
            return None
        if not math.isfinite(n) or not 0 <= n <= 100:
            return None
    return float(x), float(y)  # type: ignore[arg-type]


class PlaceView(APIView):
    permission_classes = [IsAuthenticated]

    def put(self, request: Request, uuid: uuid.UUID) -> Response:
        media = get_object_or_404(MediaStore, uuid=uuid, is_delete=False)
        if not user_can_change(request.user, media.group, media.created_by_id):
            self.permission_denied(request)
        form = PlaceForm(data=request.data)
        form.is_valid(raise_exception=True)
        for field, value in form.validated_data.items():
            setattr(media, field, value)
        media.save(update_fields=["place", "map_x", "map_y", "updated_at"])
        write_down(
            request.user, media.group, Did.CHANGED, Kind.RECORDING, media.name, uuid
        )
        return Response(MediaStoreSerializer(media).data)


class MapView(APIView):
    permission_classes = [IsGroupOwnerMemberOrReadOnly]

    def get(self, request: Request, id: int) -> Response:
        group = get_object_or_404(Group, id=id)
        seen = MediaStore.objects.filter(
            visible_items(request.user), group=group, is_delete=False
        )
        placed = seen.exclude(place="", map_x=None).order_by("place", "name", "pk")
        fields = ("uuid", "name", "speaker", "place", "map_x", "map_y")
        return Response(
            {
                "picture": group.map_picture.url if group.map_picture else "",
                "recordings": list(placed.values(*fields)),
            }
        )

    def put(self, request: Request, id: int) -> Response:
        group = get_object_or_404(Group, id=id)
        photo = request.FILES.get("picture")
        small = small_photo(photo, _WIDEST) if photo else None
        if small is None:
            answer = {"picture": "A picture is needed."}
            return Response(answer, status=status.HTTP_400_BAD_REQUEST)
        self._change(request, group, ContentFile(small, "map.jpg"))
        return self.get(request, id)

    def delete(self, request: Request, id: int) -> Response:
        """The places stay: a better drawing may come."""
        self._change(request, get_object_or_404(Group, id=id), "")
        return self.get(request, id)

    @staticmethod
    def _change(request: Request, group: Group, picture: ContentFile | str) -> None:
        old = group.map_picture.name
        group.map_picture = picture
        group.save(update_fields=["map_picture"])
        erase_at_once(old)
        write_down(request.user, group, Did.CHANGED, Kind.COLLECTION, group.name)
