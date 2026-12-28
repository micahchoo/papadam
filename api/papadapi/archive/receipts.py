"""The paper that a speaker takes home: hear your story, or take it back.

The key on it opens one recording, also a closed one, for a person without an
account. Whoever finds the paper can hear it too, so a keeper makes it on
purpose and can make it useless.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from django.http import Http404
from rest_framework import status
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from papadapi.common.models import new_token

from .models import MediaStore
from .serializers import MediaStoreSerializer
from .take_back import ask_for
from .views import OfRecordingView

if TYPE_CHECKING:
    import uuid

    from rest_framework.request import Request

_ON_PAPER = ("uuid", "name", "speaker", "happened", "upload", "stream_url",
             "file_extension", "sound_shape", "warning", "created_at")  # fmt: skip


class ReceiptOfRecordingView(OfRecordingView):
    """For who may change the recording: make the key, or withdraw it."""

    def post(self, request: Request, uuid: uuid.UUID) -> Response:
        """The same key each time, so that an older paper stays good."""
        media = self._media(request, uuid)
        if not media.receipt_key:
            media.receipt_key = new_token()
            media.save(update_fields=["receipt_key"])
        return Response({"key": media.receipt_key})

    def delete(self, request: Request, uuid: uuid.UUID) -> Response:
        media = self._media(request, uuid)
        media.receipt_key = ""
        media.save(update_fields=["receipt_key"])
        return Response(status=status.HTTP_204_NO_CONTENT)


class ReceiptView(APIView):
    permission_classes = [AllowAny]

    def _media(self, key: str) -> MediaStore:
        # A deleted collection closes its papers too
        media = MediaStore.objects.filter(
            receipt_key=key, is_delete=False, group__is_active=True
        ).first()
        if not key or media is None:
            raise Http404
        return media

    def get(self, request: Request, key: str) -> Response:
        media = self._media(key)
        full = MediaStoreSerializer(media).data
        return Response(
            {**{name: full[name] for name in _ON_PAPER}, "place": media.group.name}
        )

    def post(self, request: Request, key: str) -> Response:
        return ask_for(self._media(key), request)
