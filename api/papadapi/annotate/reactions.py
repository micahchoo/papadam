"""A touch at a moment: a heart, a question mark or a star."""

from __future__ import annotations

import math
from typing import TYPE_CHECKING, Any, cast

from django.shortcuts import get_object_or_404
from rest_framework import serializers, status
from rest_framework.permissions import IsAuthenticated, IsAuthenticatedOrReadOnly
from rest_framework.response import Response
from rest_framework.views import APIView

from papadapi.archive.models import MediaStore
from papadapi.common.permissions import visible_items

from .models import Reaction

if TYPE_CHECKING:
    import uuid

    from rest_framework.request import Request

    from papadapi.users.models import User

# A second touch so soon after the first is a trembling finger
_SAME_TOUCH = 2


class ReactionSerializer(serializers.ModelSerializer):
    # A recording longer than a week is a mistake, and so is "infinity"
    at = serializers.FloatField(min_value=0, max_value=7 * 24 * 3600)
    mine = serializers.SerializerMethodField()

    class Meta:
        model = Reaction
        fields = ("id", "kind", "at", "mine")

    def validate_at(self, at: float) -> float:
        # NaN is neither under the minimum nor over the maximum
        if math.isnan(at):
            raise serializers.ValidationError("Not a time.")
        return at

    def get_mine(self, reaction: Reaction) -> bool:
        return bool(reaction.user_id == self.context["user"].pk)


class ReactionsView(APIView):
    """Everybody sees how many; nobody sees who."""

    permission_classes = [IsAuthenticatedOrReadOnly]

    def _answer(self, request: Request, found: Any, code: int, many: bool) -> Response:
        form = ReactionSerializer(found, many=many, context={"user": request.user})
        return Response(form.data, status=code)

    def _recording(self, request: Request, uuid: uuid.UUID) -> MediaStore:
        seen = MediaStore.objects.filter(visible_items(request.user), is_delete=False)
        return get_object_or_404(seen, uuid=uuid)

    def get(self, request: Request, uuid: uuid.UUID) -> Response:
        found = Reaction.objects.filter(recording=self._recording(request, uuid))
        return self._answer(request, found, status.HTTP_200_OK, many=True)

    def post(self, request: Request, uuid: uuid.UUID) -> Response:
        recording = self._recording(request, uuid)
        form = ReactionSerializer(data=request.data, context={"user": request.user})
        form.is_valid(raise_exception=True)
        at = form.validated_data["at"]
        same = Reaction.objects.filter(
            recording=recording,
            user=cast("User", request.user),
            kind=form.validated_data["kind"],
            at__range=(at - _SAME_TOUCH, at + _SAME_TOUCH),
        ).first()
        if same:
            return self._answer(request, same, status.HTTP_200_OK, many=False)
        made = form.save(recording=recording, user=request.user)
        return self._answer(request, made, status.HTTP_201_CREATED, many=False)


class ReactionView(APIView):
    permission_classes = [IsAuthenticated]

    def delete(self, request: Request, pk: int) -> Response:
        get_object_or_404(Reaction, pk=pk, user=request.user.pk).delete()
        return Response(status=status.HTTP_204_NO_CONTENT)
