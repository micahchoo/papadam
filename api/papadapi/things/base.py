"""What the pages of a collection have in common: who may do what, and the files."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any, ClassVar, cast

from django.core.files.base import ContentFile
from django.db import transaction
from django.shortcuts import get_object_or_404
from rest_framework import serializers, status
from rest_framework.permissions import IsAuthenticatedOrReadOnly
from rest_framework.response import Response
from rest_framework.views import APIView

from papadapi.archive.models import MediaStore
from papadapi.common.activity import Did, write_down
from papadapi.common.bin import IN_BIN, erase_at_once
from papadapi.common.body import fields_of
from papadapi.common.models import Group
from papadapi.common.permissions import (
    user_can_access_group,
    user_can_change,
    visible_items,
)
from papadapi.common.photos import small_photo
from papadapi.common.voice import NoVoiceError, small_voice

if TYPE_CHECKING:
    import uuid

    from django.db.models import QuerySet
    from rest_framework.request import Request

    from papadapi.common.bin import HoldsFiles
    from papadapi.things.models import OfCollection
    from papadapi.users.models import User

_LONGEST_VOICE = 5 * 60


def take_files(
    request: Request, item: HoldsFiles, *, photos: tuple[str, ...] = (),
    voices: tuple[str, ...] = (),
) -> list[str]:  # fmt: skip
    """Set the files that came; an empty text takes one away. Returns the old names."""
    old = []
    for name in (*photos, *voices):
        sent = request.FILES.get(name)
        if sent is None and fields_of(request).get(name) != "":
            continue
        new: ContentFile[bytes] | str = ""
        if sent and name in photos:
            small = small_photo(sent)
            if small is None:
                raise serializers.ValidationError({name: "A photo is needed."})
            new = ContentFile(small, "photo.jpg")
        elif sent:
            try:
                with small_voice(sent, _LONGEST_VOICE) as voice:
                    new = ContentFile(voice.read(), "voice.m4a")
            except NoVoiceError as exc:
                raise serializers.ValidationError({name: "A sound is needed."}) from exc
        old.append(str(getattr(item, name) or ""))
        setattr(item, name, new)
    return old


class SentFieldsMixin:
    """A field that did not come changes nothing. In a form with files, Django
    would otherwise read an absent checkbox as "no"."""

    empty_is_none: ClassVar[set[str]] = set()

    def to_internal_value(self, data: Any) -> Any:
        fields: tuple[str, ...] = self.Meta.fields  # type: ignore[attr-defined]  # TYPE_DEBT: each serializer has a Meta
        sent = {name: data[name] for name in fields if name in data}
        for name in self.empty_is_none:
            if sent.get(name) == "":
                sent[name] = None
        return super().to_internal_value(sent)  # type: ignore[misc]  # TYPE_DEBT: mixed into a serializer


def readable_recordings(user: Any) -> QuerySet[MediaStore]:
    return MediaStore.objects.filter(visible_items(user), is_delete=False)


def readable_items(model: type[OfCollection], user: Any) -> QuerySet[Any]:
    return model._default_manager.filter(visible_items(user), is_delete=False)


class CollectionItemView(APIView):
    """For one kind of item. A subclass says how it is read, filled and shown."""

    permission_classes = [IsAuthenticatedOrReadOnly]
    model: ClassVar[type[OfCollection]]
    log_kind: ClassVar[str]

    def form(self, request: Request, item: OfCollection | None) -> Any:
        raise NotImplementedError

    def fill(self, request: Request, item: OfCollection, values: Any) -> list[str]:
        """Put *values* and files in *item*, without a save. Returns old file names."""
        raise NotImplementedError

    def after_save(self, request: Request, item: OfCollection, values: Any) -> None:
        """What needs a stored item."""

    def show(self, request: Request, item: OfCollection) -> dict[str, Any]:
        raise NotImplementedError

    def readable(self, request: Request) -> QuerySet[Any]:
        return readable_items(self.model, request.user)

    def group_to_read(self, request: Request, id: int) -> Group:
        group = get_object_or_404(Group, pk=id)
        if not user_can_access_group(request.user, group, is_safe_method=True):
            self.permission_denied(request)
        return group

    def group_to_add(self, request: Request, id: int) -> Group:
        group = get_object_or_404(Group, pk=id)
        if not user_can_access_group(request.user, group, is_safe_method=False):
            self.permission_denied(request)
        return group

    def mine(self, request: Request, uuid: uuid.UUID) -> Any:
        item = get_object_or_404(self.readable(request), uuid=uuid)
        if not user_can_change(request.user, item.group, item.created_by_id):
            self.permission_denied(request)
        return item

    def make(self, request: Request, id: int) -> Response:
        group = self.group_to_add(request, id)
        author = cast("User", request.user)
        item = self.model(group=group, created_by=author)
        self._store(request, item, self.form(request, None), Did.ADDED)
        return Response(self.show(request, item), status=status.HTTP_201_CREATED)

    def change(self, request: Request, uuid: uuid.UUID) -> Response:
        item = self.mine(request, uuid)
        self._store(request, item, self.form(request, item), Did.CHANGED)
        return Response(self.show(request, item))

    @transaction.atomic
    def _store(
        self, request: Request, item: OfCollection, values: Any, did: str
    ) -> None:
        old = self.fill(request, item, values)
        item.save()
        self.after_save(request, item, values)
        self.remember(request, item, did)
        for name in old:
            erase_at_once(name)

    def remember(self, request: Request, item: OfCollection, did: str) -> None:
        write_down(request.user, item.group, did, self.log_kind, str(item))

    def remove(self, request: Request, uuid: uuid.UUID) -> Response:
        item = self.mine(request, uuid)
        item.put_in_bin()
        self.remember(request, item, Did.REMOVED)
        return Response(status=status.HTTP_204_NO_CONTENT)

    def take_back(self, request: Request, uuid: uuid.UUID) -> Response:
        item = get_object_or_404(self.model, uuid=uuid, **IN_BIN)
        if not user_can_change(request.user, item.group, item.created_by_id):
            self.permission_denied(request)
        item.take_from_bin()
        self.remember(request, item, Did.RESTORED)
        return Response(self.show(request, item))
