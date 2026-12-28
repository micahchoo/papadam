"""Join a collection with a link or a QR code. A keeper makes it and can stop it."""

from __future__ import annotations

from datetime import timedelta
from typing import TYPE_CHECKING, cast

from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import serializers, status
from rest_framework.permissions import SAFE_METHODS, AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from papadapi.common.activity import Did, Kind, write_down
from papadapi.common.models import Group, Invite
from papadapi.common.permissions import role_in, user_can_manage

if TYPE_CHECKING:
    from rest_framework.permissions import BasePermission
    from rest_framework.request import Request

    from papadapi.users.models import User

VALID_DAYS = 7


class InviteSerializer(serializers.ModelSerializer):
    class Meta:
        model = Invite
        fields = ("token", "role", "expires_at")
        read_only_fields = ("token", "expires_at")


class GroupInviteView(APIView):
    """The invitation of one collection: see it, make a new one, stop it."""

    permission_classes = [IsAuthenticated]

    def _group(self, request: Request, group_id: int) -> Group:
        group = get_object_or_404(Group, pk=group_id, is_active=True)
        if not user_can_manage(request.user, group):
            self.permission_denied(request)
        return group

    def get(self, request: Request, group_id: int) -> Response:
        group = self._group(request, group_id)
        invite = Invite.objects.filter(
            group=group, expires_at__gt=timezone.now()
        ).first()
        return Response({"invite": invite and InviteSerializer(invite).data})

    def post(self, request: Request, group_id: int) -> Response:
        """Make a new link. The old one stops: it may be in the wrong hands."""
        group = self._group(request, group_id)
        wanted = InviteSerializer(data=request.data)
        wanted.is_valid(raise_exception=True)
        Invite.objects.filter(group=group).delete()
        invite = wanted.save(
            group=group, expires_at=timezone.now() + timedelta(days=VALID_DAYS)
        )
        return Response({"invite": InviteSerializer(invite).data})

    def delete(self, request: Request, group_id: int) -> Response:
        Invite.objects.filter(group=self._group(request, group_id)).delete()
        return Response({"invite": None})


class InviteView(APIView):
    """What a person sees who opens the link. The link also opens a private one."""

    def get_permissions(self) -> list[BasePermission]:
        reading = self.request.method in SAFE_METHODS
        return [AllowAny() if reading else IsAuthenticated()]

    def _invite(self, token: str) -> Invite:
        usable = Invite.objects.select_related("group").filter(
            expires_at__gt=timezone.now(), group__is_active=True
        )
        return get_object_or_404(usable, token=token)

    def get(self, request: Request, token: str) -> Response:
        invite = self._invite(token)
        return Response(
            {
                "group": invite.group_id,
                "name": invite.group.name,
                "role": invite.role,
                "is_member": role_in(request.user, invite.group) is not None,
            }
        )

    def post(self, request: Request, token: str) -> Response:
        """Join. A person who is a member already keeps their role."""
        invite = self._invite(token)
        me = cast("User", request.user)
        if role_in(me, invite.group) is None:
            invite.group.users.add(me, through_defaults={"role": invite.role})
            write_down(me, invite.group, Did.ADDED, Kind.PERSON, me.username)
        return Response({"group": invite.group_id}, status=status.HTTP_200_OK)
