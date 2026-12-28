"""What a person can take back from the bin of a collection."""

from __future__ import annotations

from typing import TYPE_CHECKING

from django.db.models import Q
from django.shortcuts import get_object_or_404
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from papadapi.annotate.models import Annotation
from papadapi.annotate.permissions import to_uuid
from papadapi.annotate.serializers import AnnotationSerializer
from papadapi.archive.models import MediaStore
from papadapi.archive.serializers import MediaStoreSerializer
from papadapi.common.bin import IN_BIN
from papadapi.common.models import Group
from papadapi.common.permissions import role_can_change, role_in
from papadapi.things.models import Thing, ToDo

if TYPE_CHECKING:
    from rest_framework.request import Request


class BinView(APIView):
    """GET /api/v1/media-relation/bin/<group_id>/

    Only what this person may change. A note shows only while its recording is
    there: taking the recording back brings its notes along.
    """

    permission_classes = [IsAuthenticated]

    def get(self, request: Request, group_id: int) -> Response:
        group = get_object_or_404(Group, id=group_id)
        role = role_in(request.user, group)
        newest_first = ("-delete_at", "-id")
        waiting = Q(group=group, **IN_BIN)
        recordings = [
            r
            for r in MediaStore.objects.filter(waiting).shown().order_by(*newest_first)
            if role_can_change(role, request.user, r.created_by_id)
        ]
        present = set(
            MediaStore.objects.filter(group=group, is_delete=False).values_list(
                "uuid", flat=True
            )
        )
        notes = [
            n
            for n in Annotation.objects.filter(waiting).shown().order_by(*newest_first)
            if to_uuid(n.media_reference_id) in present
            and role_can_change(role, request.user, n.created_by_id)
        ]
        others = {
            name: [
                {"uuid": item.uuid, "name": str(item), "delete_at": item.delete_at}
                for item in model._default_manager.filter(waiting).order_by(
                    *newest_first
                )
                if role_can_change(role, request.user, item.created_by_id)
            ]
            for name, model in (("things", Thing), ("to_do", ToDo))
        }
        return Response(
            {
                **others,
                "recordings": MediaStoreSerializer(recordings, many=True).data,
                "notes": AnnotationSerializer(notes, many=True).data,
            }
        )
