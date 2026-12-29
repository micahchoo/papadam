"""Say the same about many recordings in one step."""

from __future__ import annotations

from typing import TYPE_CHECKING, cast

from django.db import transaction
from django.http import Http404
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import serializers
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from papadapi.common.activity import write_down_changed
from papadapi.common.functions import count_tags, find_tags
from papadapi.common.models import Group
from papadapi.common.permissions import role_can_change, role_in

from .models import MediaStore
from .serializers import CareSerializer

if TYPE_CHECKING:
    from rest_framework.request import Request

    from papadapi.users.models import User

_MOST = 5000  # it takes half a second, and 200 kB to name them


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
            MediaStore.objects.select_for_update()
            .filter(group=group, is_delete=False, uuid__in=wanted)
            .only("uuid", "name", "created_by_id")
        )
        if len(chosen) != len(wanted):
            raise Http404
        me = cast("User", request.user)
        role = role_in(me, group)
        if not all(role_can_change(role, me, m.created_by_id) for m in chosen):
            self.permission_denied(request)
        # One step for all, without save(): no field of this form needs it. The new
        # date also counts for a tag alone; other archives ask for what is newer.
        MediaStore.objects.filter(pk__in=[m.pk for m in chosen]).update(
            **changes, updated_at=timezone.now()
        )
        tags = find_tags([tag_name])
        for tag in tags:
            tag.mediastore_set.add(*chosen)
        count_tags(tags)
        write_down_changed(me, group, {m.uuid: m.name for m in chosen})
        return Response({"changed": len(chosen)})
