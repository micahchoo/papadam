"""The numbers of this archive, for an organisation that helps it.

An administrator gives a link away. It shows how many and how lately, and what
does not work: never a name of a person, a collection or a recording. The
browser of the helper asks each archive itself, so no server knows them all.
"""

from __future__ import annotations

from datetime import timedelta
from typing import TYPE_CHECKING, Any, cast

from django.conf import settings
from django.core.cache import cache
from django.db.models import Max
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import serializers, status
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from papadapi.annotate.models import Annotation
from papadapi.archive.models import MediaStore
from papadapi.common.models import Group, HelpedArchive, NumbersLink
from papadapi.health import bad_parts
from papadapi.users.permissions import IsSuperUser

if TYPE_CHECKING:
    from rest_framework.request import Request

    from papadapi.users.models import User

LATELY = timedelta(days=30)
MOST_ARCHIVES = 200
# The checks ask the disk and the storage; anybody with the link can reload
_KEEP_SECONDS = 300


def _count() -> dict[str, Any]:
    since = timezone.now() - LATELY
    recordings = MediaStore.objects.filter(is_delete=False)
    notes = Annotation.objects.filter(is_delete=False)
    new, new_notes = (all_.filter(created_at__gt=since) for all_ in (recordings, notes))
    people = {
        person
        for found in (new, new_notes)
        for person in found.values_list("created_by", flat=True)
        if person is not None
    }
    newest = recordings.aggregate(day=Max("created_at"))["day"]
    return {
        "name": settings.SITE_NAME,
        "collections": Group.objects.filter(is_active=True).count(),
        "recordings": recordings.count(),
        "notes": notes.count(),
        "new_recordings": new.count(),
        "new_notes": new_notes.count(),
        "people": len(people),
        "newest": newest and newest.date().isoformat(),
        "bad": bad_parts(),
    }


class NumbersView(APIView):
    permission_classes = [AllowAny]
    # The link is the key; an old login in the browser must not get in the way
    authentication_classes = ()

    def get(self, request: Request, token: str) -> Response:
        get_object_or_404(NumbersLink, token=token)
        numbers = cache.get_or_set("numbers", _count, _KEEP_SECONDS)
        # The page of the helper is on another site. No login goes with it.
        return Response(numbers, headers={"Access-Control-Allow-Origin": "*"})


class NumbersLinkView(APIView):
    permission_classes = [IsSuperUser]

    def get(self, request: Request) -> Response:
        link = NumbersLink.objects.first()
        return Response({"token": link and link.token})

    def post(self, request: Request) -> Response:
        NumbersLink.objects.all().delete()
        return Response({"token": NumbersLink.objects.create().token})

    def delete(self, request: Request) -> Response:
        NumbersLink.objects.all().delete()
        return Response({"token": None})


class _HelpedForm(serializers.ModelSerializer[HelpedArchive]):
    class Meta:
        model = HelpedArchive
        fields = ("id", "link")

    def validate_link(self, link: str) -> str:
        if not link.startswith(("https://", "http://")) or "/numbers/" not in link:
            raise serializers.ValidationError("This is not a link with numbers.")
        return link


class HelpedArchivesView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request: Request) -> Response:
        mine = HelpedArchive.objects.filter(person=cast("User", request.user))
        return Response(_HelpedForm(mine, many=True).data)

    def post(self, request: Request) -> Response:
        form = _HelpedForm(data=request.data)
        form.is_valid(raise_exception=True)
        person = cast("User", request.user)
        if HelpedArchive.objects.filter(person=person).count() >= MOST_ARCHIVES:
            raise serializers.ValidationError({"link": "These are too many."})
        one, _ = HelpedArchive.objects.get_or_create(
            person=person, link=form.validated_data["link"]
        )
        return Response(_HelpedForm(one).data, status=status.HTTP_201_CREATED)


class HelpedArchiveView(APIView):
    permission_classes = [IsAuthenticated]

    def delete(self, request: Request, pk: int) -> Response:
        person = cast("User", request.user)
        get_object_or_404(HelpedArchive, pk=pk, person=person).delete()
        return Response(status=status.HTTP_204_NO_CONTENT)
