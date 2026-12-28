"""A person says who they are, in their own voice.

Only people who share a collection with them can hear it, and a keeper whom
they ask for a place.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, cast

from django.db.models.signals import post_delete
from django.shortcuts import get_object_or_404
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from papadapi.common.bin import erase_at_once
from papadapi.common.models import Group
from papadapi.common.permissions import role_in
from papadapi.common.voice import NoVoiceError, small_voice

from .models import User

if TYPE_CHECKING:
    from django.core.files import File
    from rest_framework.request import Request

LONGEST = 60


class HelloView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request: Request) -> Response:
        hello = cast("User", request.user).hello
        return Response({"url": hello.url if hello else ""})

    def post(self, request: Request) -> Response:
        me = cast("User", request.user)
        try:
            with small_voice(request.FILES.get("hello"), LONGEST) as voice:
                self._change(me, voice)
        except NoVoiceError:
            answer = {"hello": "A sound is needed."}
            return Response(answer, status=status.HTTP_400_BAD_REQUEST)
        return Response({"url": me.hello.url})

    def delete(self, request: Request) -> Response:
        self._change(cast("User", request.user), "")
        return Response(status=status.HTTP_204_NO_CONTENT)

    @staticmethod
    def _change(me: User, hello: File | str) -> None:
        old = me.hello.name
        me.hello = hello
        me.save(update_fields=["hello"])
        erase_at_once(old)


def _on_person_deleted(sender: type, instance: User, **kwargs: object) -> None:
    erase_at_once(instance.hello.name)


post_delete.connect(
    _on_person_deleted, sender=User, dispatch_uid="users.hello_goes_with_the_person"
)


class HellosView(APIView):
    """The voices of the members, for the members."""

    permission_classes = [IsAuthenticated]

    def get(self, request: Request, group_id: int) -> Response:
        group = get_object_or_404(Group, pk=group_id)
        if role_in(request.user, group) is None:
            self.permission_denied(request)
        members = User.objects.filter(memberships__group=group).exclude(hello="")
        return Response({str(u.pk): u.hello.url for u in members})
