"""
crdt/views.py — Y.js document persistence bridge.

The CRDT WebSocket server (Node/y-websocket) calls these endpoints to load
and save document state so that it survives container restarts.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import structlog
from django.conf import settings
from django.shortcuts import get_object_or_404
from rest_framework import authentication, status
from rest_framework.exceptions import PermissionDenied
from rest_framework.permissions import SAFE_METHODS, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.authentication import JWTAuthentication

from papadapi.archive.models import MediaStore
from papadapi.common.permissions import user_can_access_group, user_can_read
from papadapi.crdt.models import YDocState
from papadapi.crdt.serializers import YDocStateSerializer

if TYPE_CHECKING:
    from django.contrib.auth.models import AnonymousUser
    from rest_framework.request import Request

    from papadapi.users.models import User

log = structlog.get_logger(__name__)


# ── Server-to-server authentication ───────────────────────────────────────────


class _CrdtServerUser:
    """Synthetic request.user for CRDT server persistence calls."""

    is_authenticated = True
    is_crdt_server = True
    # The limit on requests counts per pk; without one every call was an error
    pk = "crdt-server"


class CrdtServerTokenAuthentication(authentication.BaseAuthentication):
    """Accepts the static CRDT_SERVER_TOKEN as a Bearer credential.

    Falls through (returns None) if the header is absent or the token does not
    match, allowing JWTAuthentication to handle regular user sessions next.

    Architecture: enforces that server→Django persistence calls use a static
    shared secret (never expires) rather than a user JWT (expires in 60 min).
    """

    def authenticate(self, request: Request) -> tuple[_CrdtServerUser, None] | None:
        auth = request.META.get("HTTP_AUTHORIZATION", "")
        if not auth.startswith("Bearer "):
            return None
        token = auth[7:]
        server_token: str = getattr(settings, "CRDT_SERVER_TOKEN", "")
        if not server_token or token != server_token:
            return None
        return (_CrdtServerUser(), None)

    def authenticate_header(self, request: Request) -> str:
        # Returning a non-empty string causes DRF to issue 401 (not 403) for
        # unauthenticated requests, so clients know to send a Bearer token.
        return 'Bearer realm="api"'


# ── Views ──────────────────────────────────────────────────────────────────────


def _check_person(
    user: User | AnonymousUser, media_uuid: str, *, to_write: bool
) -> None:
    """404 if the recording is unknown or removed; 403 if the rule refuses *user*.

    The document changes as one piece, whoever wrote its parts. So writing it is
    for everybody who may add to the collection, never for a mere reader.
    """
    media = get_object_or_404(MediaStore, uuid=media_uuid, is_delete=False)
    allowed = (
        user_can_access_group(user, media.group, is_safe_method=False)
        if to_write
        else user_can_read(user, media.group, media.is_public)
    )
    if not allowed:
        raise PermissionDenied("You are not allowed to do this in this collection.")


class MayEditView(APIView):
    """
    GET  /api/v1/crdt/<media_uuid>/may-edit/  — may this person edit it live?

    204 is yes. The CRDT server asks this with the person's own token before it
    opens the document: an open document can be read and written.
    """

    permission_classes = [IsAuthenticated]

    def get(self, request: Request, media_uuid: str) -> Response:
        _check_person(request.user, media_uuid, to_write=True)
        return Response(status=status.HTTP_204_NO_CONTENT)


class YDocStateView(APIView):
    """
    GET  /api/v1/crdt/<media_uuid>/  — load document state
    PUT  /api/v1/crdt/<media_uuid>/  — save (upsert) document state

    Accepts: static CRDT_SERVER_TOKEN (server→Django) OR a valid user JWT.
    A person reads what they may read, and writes what they may edit live.
    """

    authentication_classes = [CrdtServerTokenAuthentication, JWTAuthentication]
    permission_classes = [IsAuthenticated]

    def _check_access(self, request: Request, media_uuid: str) -> None:
        if isinstance(request.user, _CrdtServerUser):
            # Also for a recording in the bin: it can come back, with its last edits
            get_object_or_404(MediaStore, uuid=media_uuid)
            return
        _check_person(
            request.user, media_uuid, to_write=request.method not in SAFE_METHODS
        )

    def get(self, request: Request, media_uuid: str) -> Response:
        self._check_access(request, media_uuid)
        try:
            state = YDocState.objects.get(media_uuid=media_uuid)
        except YDocState.DoesNotExist:
            return Response(
                {"detail": "No document state found for this media."},
                status=status.HTTP_404_NOT_FOUND,
            )
        serializer = YDocStateSerializer(state)
        return Response(serializer.data)

    def put(self, request: Request, media_uuid: str) -> Response:
        self._check_access(request, media_uuid)
        state, created = YDocState.objects.get_or_create(media_uuid=media_uuid)
        serializer = YDocStateSerializer(state, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)

        # state_vector is the only mutable field exposed via PUT
        raw = serializer.validated_data.get("state_vector")
        if raw is not None:
            state.state_vector = raw
            state.save(update_fields=["state_vector", "updated_at"])

        log.info(
            "crdt_state_saved",
            media_uuid=str(media_uuid),
            created=created,
            bytes=len(raw) if raw else 0,
        )
        serializer = YDocStateSerializer(state)
        return Response(
            serializer.data,
            status=status.HTTP_201_CREATED if created else status.HTTP_200_OK,
        )
