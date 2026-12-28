"""What a collection page needs to know before it shows its parts."""

from __future__ import annotations

from typing import TYPE_CHECKING

from django.db.models import Count, Q
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from .base import readable_items
from .models import Thing, ToDo

if TYPE_CHECKING:
    from rest_framework.request import Request


class PartsView(APIView):
    """How much is in each part; the page hides an empty one."""

    permission_classes = [AllowAny]

    def get(self, request: Request, id: int) -> Response:
        things = readable_items(Thing, request.user).filter(group=id)
        to_do = readable_items(ToDo, request.user).filter(group=id)
        return Response(
            {
                "things": things.count(),
                **to_do.aggregate(
                    to_do=Count("pk"), open=Count("pk", filter=Q(done_at=None))
                ),
            }
        )
