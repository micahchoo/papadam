"""A speaker asks for a recording to be taken away, also without an account."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any, cast

from django.db import transaction
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import serializers, status
from rest_framework.permissions import SAFE_METHODS, AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from papadapi.common.activity import Did, Kind, write_down
from papadapi.common.permissions import (
    managed_groups,
    user_can_manage,
    visible_items,
)

from .models import MediaStore, TakeBack

if TYPE_CHECKING:
    from uuid import UUID

    from rest_framework.request import Request

    from papadapi.users.models import User


class AskSerializer(serializers.ModelSerializer):
    class Meta:
        model = TakeBack
        fields = ("uuid", "kind", "who", "reason")

    def validate(self, attrs: dict[str, Any]) -> dict[str, Any]:
        # Harm can be reported without a name; a speaker must be known to a keeper
        problem = attrs.get("kind") == TakeBack.Kind.PROBLEM
        needed = "reason" if problem else "who"
        if not attrs.get(needed):
            raise serializers.ValidationError({needed: "This is needed."})
        return attrs


class AnswerSerializer(serializers.ModelSerializer):
    decision = serializers.ChoiceField(
        [TakeBack.Decision.REMOVED, TakeBack.Decision.KEPT]
    )

    class Meta:
        model = TakeBack
        fields = ("decision", "answer")

    def validate(self, attrs: dict[str, Any]) -> dict[str, Any]:
        if attrs["decision"] == TakeBack.Decision.KEPT and not attrs.get("answer"):
            raise serializers.ValidationError({"answer": "Say why it stays."})
        return attrs


class ForSpeakerSerializer(serializers.ModelSerializer):
    """The link can be passed on, so it does not say who asked, or why."""

    class Meta:
        model = TakeBack
        fields = (
            "uuid",
            "kind",
            "recording_name",
            "created_at",
            "decision",
            "answer",
            "decided_at",
        )


class ForKeeperSerializer(serializers.ModelSerializer):
    recording = serializers.UUIDField(source="recording.uuid", default=None)
    group_name = serializers.CharField(source="group.name")

    class Meta:
        model = TakeBack
        fields = (
            *ForSpeakerSerializer.Meta.fields,
            "who",
            "reason",
            "recording",
            "group",
            "group_name",
        )


def ask_for(media: MediaStore, request: Request) -> Response:
    """Whoever calls this has made sure that the person may know *media*."""
    form = AskSerializer(data=request.data)
    form.is_valid(raise_exception=True)
    form.save(recording=media, group=media.group, recording_name=media.name)
    return Response(form.data, status=status.HTTP_201_CREATED)


class AskView(APIView):
    permission_classes = [AllowAny]

    def post(self, request: Request, uuid: UUID) -> Response:
        readable = MediaStore.objects.filter(
            visible_items(request.user), is_delete=False
        )
        media = get_object_or_404(readable, uuid=uuid)
        return ask_for(media, request)


class TakeBackListView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request: Request) -> Response:
        """Those that wait for an answer, the oldest on top."""
        mine = managed_groups(cast("User", request.user))
        waiting = TakeBack.objects.filter(
            decision="", group__in=mine
        ).select_related("recording", "group")
        return Response(ForKeeperSerializer(waiting, many=True).data)


class TakeBackView(APIView):
    def get_permissions(self) -> list[Any]:
        reading = self.request.method in SAFE_METHODS
        return [AllowAny() if reading else IsAuthenticated()]

    def get(self, request: Request, uuid: UUID) -> Response:
        return Response(
            ForSpeakerSerializer(get_object_or_404(TakeBack, uuid=uuid)).data
        )

    @transaction.atomic
    def post(self, request: Request, uuid: UUID) -> Response:
        asked = get_object_or_404(TakeBack.objects.select_for_update(), uuid=uuid)
        if not user_can_manage(request.user, asked.group):
            self.permission_denied(request)
        if asked.decision:
            return Response(status=status.HTTP_409_CONFLICT)
        form = AnswerSerializer(asked, data=request.data)
        form.is_valid(raise_exception=True)
        asked = form.save(decided_at=timezone.now(), decided_by=request.user)
        recording = asked.recording
        gone = asked.decision == TakeBack.Decision.REMOVED
        if gone and recording and not recording.is_delete:
            recording.put_in_bin()
            write_down(
                request.user,
                asked.group,
                Did.REMOVED,
                Kind.RECORDING,
                recording.name,
                recording.uuid,
            )
        return Response(ForSpeakerSerializer(asked).data)
