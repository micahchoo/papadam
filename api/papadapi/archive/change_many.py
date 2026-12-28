"""Say the same about many recordings in one step."""

from __future__ import annotations

from typing import TYPE_CHECKING

from django.db import transaction
from django.http import Http404
from django.shortcuts import get_object_or_404
from rest_framework import serializers
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from papadapi.common.activity import Did, Kind, write_down
from papadapi.common.functions import create_or_update_tag
from papadapi.common.models import Group
from papadapi.common.permissions import user_can_change

from .models import MediaStore
from .serializers import CareSerializer

if TYPE_CHECKING:
    from rest_framework.request import Request

_MOST = 500


class ManyForm(CareSerializer):
    """The fields of the edit form that can be the same for many recordings."""

    recordings = serializers.ListField(
        child=serializers.UUIDField(), allow_empty=False, max_length=_MOST
    )
    tag = serializers.CharField(max_length=100, required=False)

    class Meta(CareSerializer.Meta):
        fields = (  # type: ignore[assignment]  # TYPE_DEBT: another length than in the parent
            "recordings", "speaker", "language", "happened", "place", "licence", "tag",
        )  # fmt: skip


class ChangeManyView(APIView):
    permission_classes = [IsAuthenticated]

    @transaction.atomic
    def post(self, request: Request, id: int) -> Response:
        """All or nothing: half of a change is hard to find again."""
        group = get_object_or_404(Group, id=id)
        form = ManyForm(data=request.data, partial=True)
        form.is_valid(raise_exception=True)
        changes = dict(form.validated_data)
        wanted = set(changes.pop("recordings", []))
        tag_name = changes.pop("tag", "")
        if not wanted or not (changes or tag_name):
            raise serializers.ValidationError("Choose recordings and a change.")
        chosen = list(
            MediaStore.objects.select_for_update().filter(
                group=group, is_delete=False, uuid__in=wanted
            )
        )
        if len(chosen) != len(wanted):
            raise Http404
        if not all(
            user_can_change(request.user, group, m.created_by_id) for m in chosen
        ):
            self.permission_denied(request)
        tag = create_or_update_tag(tag_name) if tag_name else None
        for media in chosen:
            for field, value in changes.items():
                setattr(media, field, value)
            media.save()
            if tag:
                media.tags.add(tag)
            write_down(
                request.user, group, Did.CHANGED, Kind.RECORDING, media.name, media.uuid
            )
        return Response({"changed": len(chosen)})
