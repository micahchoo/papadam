"""A person says who they are, in their own voice.

Only people who share a collection with them can hear it, and a keeper whom
they ask for a place.
"""

from __future__ import annotations

import os
import subprocess
from datetime import timedelta
from tempfile import TemporaryDirectory
from typing import TYPE_CHECKING, cast

from django.core.files import File
from django.db import transaction
from django.db.models.signals import post_delete
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from papadapi.common.bin import erase_files
from papadapi.common.ffmpeg import ConversionError
from papadapi.common.models import Group
from papadapi.common.permissions import role_in
from papadapi.common.sound_tools import short_part

from .models import User

if TYPE_CHECKING:
    from rest_framework.request import Request

LONGEST = 60
_MOST_BYTES = 30 * 1024 * 1024


class HelloView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request: Request) -> Response:
        hello = cast("User", request.user).hello
        return Response({"url": hello.url if hello else ""})

    def post(self, request: Request) -> Response:
        voice = request.FILES.get("hello")
        kind = (voice and voice.content_type) or ""
        # The type of a recorded voice can be video/webm, so ffmpeg decides
        fits = kind.startswith(("audio/", "video/"))
        if not voice or not fits or (voice.size or 0) > _MOST_BYTES:
            return self._no_sound()
        me = cast("User", request.user)
        with TemporaryDirectory() as folder:
            path, out = os.path.join(folder, "in"), os.path.join(folder, "out.m4a")
            with open(path, "wb") as target:
                for piece in voice.chunks():
                    target.write(piece)
            try:
                short_part(path, 0, LONGEST, out, video=False)
            except (ConversionError, subprocess.TimeoutExpired):
                return self._no_sound()
            with open(out, "rb") as made:
                self._change(me, File(made, name="hello.m4a"))
        return Response({"url": me.hello.url})

    def delete(self, request: Request) -> Response:
        self._change(cast("User", request.user), "")
        return Response(status=status.HTTP_204_NO_CONTENT)

    @staticmethod
    def _no_sound() -> Response:
        answer = {"hello": "A sound is needed."}
        return Response(answer, status=status.HTTP_400_BAD_REQUEST)

    @staticmethod
    def _change(me: User, hello: File | str) -> None:
        old = me.hello.name
        me.hello = hello
        me.save(update_fields=["hello"])
        _erase(old)


def _erase(name: str | None) -> None:
    if name:
        # At once, also a file of today: it is the voice of a person
        soon = timezone.now() + timedelta(days=2)
        transaction.on_commit(lambda: erase_files({name}, soon))


def _on_person_deleted(sender: type, instance: User, **kwargs: object) -> None:
    _erase(instance.hello.name)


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
