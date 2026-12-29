"""Lists of recordings that a person puts in an order, and one file of them.

A shared list opens for who has its link, and shows each person only what they
may hear anyway. So a list can never open a closed recording.
"""

from __future__ import annotations

import os
from tempfile import TemporaryDirectory
from typing import TYPE_CHECKING, Any, cast

from django.core.files import File
from django.db import transaction
from django.db.models import Count, Max, Q
from django.db.models.signals import post_delete
from django.dispatch import receiver
from django.shortcuts import get_object_or_404
from rest_framework import serializers, status
from rest_framework.permissions import SAFE_METHODS, AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from papadapi.common.bin import binned, erase_at_once
from papadapi.common.permissions import visible_items
from papadapi.common.sound_tools import join
from papadapi.common.stored_files import fetched
from papadapi.common.voice import NoVoiceError, small_voice
from papadapi.queue import enqueue

from .models import MediaStore, PlayList, PlayListItem
from .serializers import MediaStoreSerializer

if TYPE_CHECKING:
    import uuid
    from collections.abc import Iterator

    from django.db.models import QuerySet
    from rest_framework.request import Request

    from papadapi.users.models import User

    from .models import MediaStoreQuerySet

_MOST = 200
_LONGEST_GREETING = 120
_PLAYS = Q(file_extension__startswith="audio/") | Q(file_extension__startswith="video/")


def _readable(user: Any) -> MediaStoreQuerySet:
    return MediaStore.objects.filter(visible_items(user), is_delete=False)


class PlayListForm(serializers.ModelSerializer):
    recordings = serializers.ListField(
        child=serializers.UUIDField(), max_length=_MOST, required=False
    )

    class Meta:
        model = PlayList
        fields = ("name", "is_shared", "recordings")


def _put(play_list: PlayList, wanted: list[uuid.UUID]) -> None:
    """These, in this order. What the owner cannot read now stays at the end:
    their page does not show it, so they did not mean to take it out."""
    before = [item.recording for item in _items(play_list)]
    readable = _readable(play_list.owner)
    held = readable.filter(pk__in=[m.pk for m in before])
    seen = set(held.values_list("pk", flat=True))
    new = {m.uuid: m for m in readable.filter(uuid__in=wanted)}
    if missing := [str(u) for u in wanted if u not in new]:
        raise serializers.ValidationError({"recordings": missing})
    after = [new[u] for u in dict.fromkeys(wanted)]
    after += [m for m in before if m.pk not in seen]
    play_list.items.all().delete()
    PlayListItem.objects.bulk_create(
        PlayListItem(play_list=play_list, recording=media, order=n)
        for n, media in enumerate(after)
    )


def _items(play_list: PlayList) -> QuerySet[PlayListItem]:
    return play_list.items.select_related("recording")


def _short(play_list: PlayList, count: int) -> dict[str, Any]:
    return {
        "uuid": play_list.uuid,
        "name": play_list.name,
        "is_shared": play_list.is_shared,
        "count": count,
    }


def _shown(play_list: PlayList, user: Any) -> dict[str, Any]:
    mine = play_list.owner_id == user.pk
    order = {i.recording_id: i.order for i in play_list.items.all()}
    found = _readable(user).filter(pk__in=order).shown()
    open_now = sorted(found, key=lambda m: order[m.pk])
    return {
        **_short(play_list, len(order)),
        "mine": mine,
        "by": play_list.owner.first_name or play_list.owner.username,
        "recordings": MediaStoreSerializer(open_now, many=True).data,
        # The files are for the owner: a programme holds voices
        "greeting": play_list.greeting.url if mine and play_list.greeting else "",
        "programme": play_list.programme.url if mine and play_list.programme else "",
    }


class PlayListsView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request: Request) -> Response:
        mine = PlayList.objects.filter(owner=request.user.pk)
        counted = mine.annotate(length=Count("items"))
        return Response([_short(p, p.length) for p in counted])

    @transaction.atomic
    def post(self, request: Request) -> Response:
        form = PlayListForm(data=request.data)
        form.is_valid(raise_exception=True)
        made = PlayList.objects.create(
            owner=cast("User", request.user),
            name=form.validated_data["name"],
            is_shared=form.validated_data.get("is_shared", False),
        )
        _put(made, form.validated_data.get("recordings", []))
        return Response(_shown(made, request.user), status=status.HTTP_201_CREATED)


class _OwnListView(APIView):
    permission_classes = [IsAuthenticated]

    def _mine(self, request: Request, uuid: uuid.UUID) -> PlayList:
        return get_object_or_404(PlayList, uuid=uuid, owner=request.user.pk)


class PlayListView(_OwnListView):
    def get_permissions(self) -> list[Any]:
        reading = self.request.method in SAFE_METHODS
        return [AllowAny() if reading else IsAuthenticated()]

    def get(self, request: Request, uuid: uuid.UUID) -> Response:
        may = Q(is_shared=True)
        if request.user.pk:
            may |= Q(owner=request.user.pk)
        found = get_object_or_404(PlayList.objects.filter(may), uuid=uuid)
        return Response(_shown(found, request.user))

    @transaction.atomic
    def patch(self, request: Request, uuid: uuid.UUID) -> Response:
        mine = self._mine(request, uuid)
        form = PlayListForm(mine, data=request.data, partial=True)
        form.is_valid(raise_exception=True)
        wanted = form.validated_data.pop("recordings", None)
        for field, value in form.validated_data.items():
            setattr(mine, field, value)
        mine.save(update_fields=["name", "is_shared"])
        if wanted is not None:
            _put(mine, wanted)
        # A page from before this answer existed needs its recordings back
        if request.GET.get("answer") == "short":
            return Response(_short(mine, mine.items.count()))
        return Response(_shown(mine, request.user))

    def delete(self, request: Request, uuid: uuid.UUID) -> Response:
        self._mine(request, uuid).delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class AddToListView(_OwnListView):
    @transaction.atomic
    def post(self, request: Request, uuid: uuid.UUID) -> Response:
        """Behind the others; one that is in the list already keeps its place."""
        mine = self._mine(request, uuid)
        form = PlayListForm(mine, data=request.data, partial=True)
        form.is_valid(raise_exception=True)
        wanted = form.validated_data.get("recordings", [])
        held = set(mine.items.values_list("recording", flat=True))
        found = {
            m.uuid: m for m in _readable(request.user).filter(uuid__in=wanted)
            if m.pk not in held
        }  # fmt: skip
        if len(held) + len(found) > _MOST:
            raise serializers.ValidationError({"recordings": "The list is full."})
        last = mine.items.aggregate(last=Max("order"))["last"]
        start = 0 if last is None else last + 1
        ordered = [found[u] for u in dict.fromkeys(wanted) if u in found]
        PlayListItem.objects.bulk_create(
            PlayListItem(play_list=mine, recording=m, order=start + n)
            for n, m in enumerate(ordered)
        )
        return Response(_short(mine, len(held) + len(ordered)))


class GreetingView(_OwnListView):
    def post(self, request: Request, uuid: uuid.UUID) -> Response:
        mine = self._mine(request, uuid)
        old = mine.greeting.name
        try:
            with small_voice(request.FILES.get("greeting"), _LONGEST_GREETING) as voice:
                mine.greeting = voice
                mine.save(update_fields=["greeting"])
        except NoVoiceError as exc:
            raise serializers.ValidationError(
                {"greeting": "A sound is needed."}
            ) from exc
        erase_at_once(old)
        return Response(_shown(mine, request.user))

    def delete(self, request: Request, uuid: uuid.UUID) -> Response:
        mine = self._mine(request, uuid)
        old = mine.greeting.name
        mine.greeting = ""
        mine.save(update_fields=["greeting"])
        erase_at_once(old)
        return Response(_shown(mine, request.user))


# ── One file for a radio station ─────────────────────────────────────────────


def _on_air(play_list: PlayList) -> list[MediaStore]:
    may = _readable(play_list.owner).filter(_PLAYS).exclude(upload="")
    items = _items(play_list).filter(recording__in=may)
    return [item.recording for item in items]


class ProgrammeView(_OwnListView):
    def post(self, request: Request, uuid: uuid.UUID) -> Response:
        mine = self._mine(request, uuid)
        if not _on_air(mine):
            raise serializers.ValidationError({"recordings": "Nothing plays here."})
        return Response({"job_id": enqueue("programme_task", mine.pk)})

    def delete(self, request: Request, uuid: uuid.UUID) -> Response:
        _forget_programme(self._mine(request, uuid))
        return Response(status=status.HTTP_204_NO_CONTENT)


def _one_by_one(names: list[str]) -> Iterator[str]:
    """Each file is gone from the disk before the next one comes."""
    for name in names:
        with fetched(name) as path:
            yield path


def make_programme(list_id: int) -> None:
    play_list = PlayList.objects.get(pk=list_id)
    names = [str(play_list.greeting.name)] if play_list.greeting else []
    names += [str(m.upload.name) for m in _on_air(play_list)]
    with TemporaryDirectory() as folder:
        out = os.path.join(folder, "programme.mp3")
        join(_one_by_one(names), folder, out)
        _forget_programme(play_list)
        with open(out, "rb") as made:
            play_list.programme = File(made, name="programme.mp3")
            play_list.save(update_fields=["programme"])


def _forget_programme(play_list: PlayList) -> None:
    old = play_list.programme.name
    if old:
        play_list.programme = ""
        play_list.save(update_fields=["programme"])
        erase_at_once(old)


@receiver(binned, sender=MediaStore, dispatch_uid="play_lists.taken_back")
def _taken_back(sender: type, item: MediaStore, **kwargs: object) -> None:
    """A voice that was taken away must not live on inside a programme."""
    for play_list in PlayList.objects.filter(items__recording=item):
        _forget_programme(play_list)


@receiver(post_delete, sender=PlayList, dispatch_uid="play_lists.erased")
def _erased(sender: type, instance: PlayList, **kwargs: object) -> None:
    erase_at_once(instance.greeting.name)
    erase_at_once(instance.programme.name)
