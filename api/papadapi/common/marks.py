"""The mark of a collection: a colour, a shape and a picture."""

from __future__ import annotations

from typing import TYPE_CHECKING

from django.shortcuts import get_object_or_404
from rest_framework import serializers
from rest_framework.response import Response
from rest_framework.views import APIView

from papadapi.common.activity import Did, Kind, write_down
from papadapi.common.models import Group
from papadapi.common.permissions import IsGroupOwnerMemberOrReadOnly
from papadapi.common.serializers import GroupSerializer
from papadapi.common.views import _no_words

if TYPE_CHECKING:
    from rest_framework.request import Request


class MarkForm(serializers.Serializer):
    """The colours and the drawings of the shapes are in ui/src/lib/mark.ts."""

    colour = serializers.IntegerField(min_value=0, max_value=7)
    shape = serializers.ChoiceField(
        ["circle", "square", "triangle", "diamond", "hexagon", "star"]
    )
    picture = serializers.CharField(max_length=16, allow_blank=True, default="")

    def validate_picture(self, picture: str) -> str:
        if not _no_words(picture):
            raise serializers.ValidationError("One emoji is needed.")
        return picture


class MarkView(APIView):
    """How a person who does not read knows a collection. A keeper chooses it."""

    permission_classes = [IsGroupOwnerMemberOrReadOnly]

    def put(self, request: Request, id: int) -> Response:
        group = get_object_or_404(Group, id=id)
        form = MarkForm(data=request.data)
        form.is_valid(raise_exception=True)
        group.mark = form.validated_data
        group.save(update_fields=["mark"])
        write_down(request.user, group, Did.CHANGED, Kind.COLLECTION, group.name)
        return Response(GroupSerializer(group).data)
