"""Promises of a meeting and problems of a place, open until somebody shows proof."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any, ClassVar, cast

from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import serializers, status
from rest_framework.response import Response

from papadapi.common.activity import Did
from papadapi.common.bin import erase_at_once
from papadapi.common.models import Activity, Group
from papadapi.common.permissions import (
    role_can_change,
    role_in,
    user_can_access_group,
)

from .base import CollectionItemView, SentFieldsMixin, readable_recordings, take_files
from .models import OfCollection, ToDo

if TYPE_CHECKING:
    import uuid

    from rest_framework.request import Request

    from papadapi.archive.models import MediaStore
    from papadapi.users.models import User


class ToDoForm(SentFieldsMixin, serializers.ModelSerializer[ToDo]):
    due = serializers.DateField(required=False, allow_null=True)
    recording = serializers.UUIDField(required=False, allow_null=True)
    at = serializers.FloatField(required=False, allow_null=True, min_value=0)

    empty_is_none: ClassVar[set[str]] = {"due", "recording", "at"}

    def validate_at(self, at: float | None) -> float | None:
        if at is not None and not at < 10**6:  # also NaN
            raise serializers.ValidationError("A time in seconds.")
        return at

    class Meta:
        model = ToDo
        fields = (
            "kind", "text", "who", "due", "place", "is_public", "recording", "at",
        )  # fmt: skip


class DoneForm(serializers.Serializer[ToDo]):
    text = serializers.CharField(max_length=500, allow_blank=True, default="")


class _ToDoView(CollectionItemView):
    model: ClassVar[type[OfCollection]] = ToDo
    log_kind = Activity.Kind.TO_DO

    def form(self, request: Request, item: OfCollection | None) -> Any:
        form = ToDoForm(
            cast("ToDo | None", item), data=request.data, partial=item is not None
        )
        form.is_valid(raise_exception=True)
        return form.validated_data

    def fill(self, request: Request, item: OfCollection, values: Any) -> list[str]:
        to_do = cast("ToDo", item)
        for field, value in values.items():
            if field != "recording":
                setattr(to_do, field, value)
        if "recording" in values:
            to_do.recording = self._recording(request, to_do, values["recording"])
        old = take_files(request, to_do, photos=("picture",), voices=("voice",))
        if not (to_do.text or to_do.voice or to_do.picture):
            raise serializers.ValidationError({"text": "Say what it is."})
        return old

    @staticmethod
    def _recording(
        request: Request, to_do: ToDo, wanted: uuid.UUID | None
    ) -> MediaStore | None:
        if wanted is None:
            return None
        readable = readable_recordings(request.user).filter(group=to_do.group)
        found = readable.filter(uuid=wanted).first()
        if found is None:
            raise serializers.ValidationError({"recording": "It is not here."})
        return found

    def show(self, request: Request, item: OfCollection) -> dict[str, Any]:
        return self.rows(request, item.group, [cast("ToDo", item)])[0]

    def rows(
        self, request: Request, group: Group, items: list[ToDo]
    ) -> list[dict[str, Any]]:
        """All *items* are of *group*."""
        role = role_in(request.user, group)
        linked = [t.recording_id for t in items if t.recording_id]
        names = dict(
            readable_recordings(request.user)
            .filter(pk__in=linked)
            .values_list("pk", "name")
        )
        return [
            {
                **self._row(t, names),
                "may_change": role_can_change(role, request.user, t.created_by_id),
            }
            for t in items
        ]

    @staticmethod
    def _row(t: ToDo, names: dict[int, str]) -> dict[str, Any]:
        def url(file: Any) -> str:
            return file.url if file else ""

        heard = t.recording if t.recording_id in names else None
        return {
            "uuid": t.uuid,
            "kind": t.kind,
            "text": t.text,
            "who": t.who,
            "due": t.due,
            "place": t.place,
            "picture": url(t.picture),
            "voice": url(t.voice),
            "is_public": t.is_public,
            "recording": heard and heard.uuid,
            "recording_name": heard.name if heard else "",
            "at": t.at,
            "created_at": t.created_at,
            "by": t.created_by.username if t.created_by else "",
            "done_at": t.done_at,
            "done_by": t.done_by.username if t.done_by else "",
            "done_text": t.done_text,
            "done_picture": url(t.done_picture),
        }


class ToDoOfCollectionView(_ToDoView):
    def get(self, request: Request, id: int) -> Response:
        group = self.group_to_read(request, id)
        found = self.readable(request).filter(group=group)
        if (of := request.GET.get("recording")) is not None:
            uuid = serializers.UUIDField().run_validation(of)
            found = found.filter(recording__uuid=uuid)
        found = found.select_related("recording", "created_by", "done_by")
        return Response(self.rows(request, group, list(found)))

    def post(self, request: Request, id: int) -> Response:
        return self.make(request, id)


class ToDoView(_ToDoView):
    def patch(self, request: Request, uuid: uuid.UUID) -> Response:
        return self.change(request, uuid)

    def delete(self, request: Request, uuid: uuid.UUID) -> Response:
        return self.remove(request, uuid)


class RestoreToDoView(_ToDoView):
    def post(self, request: Request, uuid: uuid.UUID) -> Response:
        return self.take_back(request, uuid)


class DoneView(_ToDoView):
    """Everybody who may add to the collection can say that it is done."""

    def _open_for(self, request: Request, uuid: uuid.UUID) -> ToDo:
        to_do: ToDo = get_object_or_404(self.readable(request), uuid=uuid)
        if not user_can_access_group(request.user, to_do.group, is_safe_method=False):
            self.permission_denied(request)
        return to_do

    def post(self, request: Request, uuid: uuid.UUID) -> Response:
        to_do = self._open_for(request, uuid)
        if to_do.done_at:
            return Response(self.show(request, to_do), status=status.HTTP_409_CONFLICT)
        form = DoneForm(data=request.data)
        form.is_valid(raise_exception=True)
        to_do.done_text = form.validated_data["text"]
        take_files(request, to_do, photos=("done_picture",))
        to_do.done_at = timezone.now()
        to_do.done_by = cast("User", request.user)
        to_do.save()
        self.remember(request, to_do, Did.CHANGED)
        return Response(self.show(request, to_do))

    def delete(self, request: Request, uuid: uuid.UUID) -> Response:
        """It is not done after all."""
        to_do = self._open_for(request, uuid)
        old = str(to_do.done_picture or "")
        to_do.done_at = to_do.done_by = None
        to_do.done_text = ""
        to_do.done_picture = ""
        to_do.save()
        erase_at_once(old)
        self.remember(request, to_do, Did.CHANGED)
        return Response(self.show(request, to_do))
