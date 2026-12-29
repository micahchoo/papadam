"""A word, an object or a recipe: one page with a name, a picture and voices."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any, ClassVar, cast

from django.db import transaction
from django.db.models import Max, Prefetch, Q
from django.shortcuts import get_object_or_404
from rest_framework import serializers, status
from rest_framework.response import Response

from papadapi.archive.models import MediaStore
from papadapi.archive.serializers import MediaStoreSerializer
from papadapi.common.bin import erase_at_once
from papadapi.common.body import fields_of
from papadapi.common.models import Activity
from papadapi.common.permissions import user_can_change

from .base import CollectionItemView, SentFieldsMixin, readable_recordings, take_files
from .models import OfCollection, Thing, ThingRecording, ThingStep

if TYPE_CHECKING:
    import uuid

    from rest_framework.request import Request

_MOST_STEPS = 60
_FILES = {"photos": ("picture",), "voices": ("voice",)}


class ThingForm(SentFieldsMixin, serializers.ModelSerializer[Thing]):
    recordings = serializers.ListField(
        child=serializers.UUIDField(), max_length=200, required=False
    )

    class Meta:
        model = Thing
        fields = ("kind", "name", "text", "is_public", "recordings")


class StepForm(serializers.ModelSerializer[ThingStep]):
    class Meta:
        model = ThingStep
        fields = ("text",)


def _url(file: Any) -> str:
    return file.url if file else ""


def _short(thing: Thing) -> dict[str, Any]:
    return {
        "uuid": thing.uuid,
        "kind": thing.kind,
        "name": thing.name,
        "text": thing.text,
        "picture": _url(thing.picture),
        "voice": _url(thing.voice),
        "is_public": thing.is_public,
        "group": thing.group_id,
    }


class _ThingsView(CollectionItemView):
    model: ClassVar[type[OfCollection]] = Thing
    log_kind = Activity.Kind.THING

    def form(self, request: Request, item: OfCollection | None) -> Any:
        form = ThingForm(
            cast("Thing | None", item), data=request.data, partial=item is not None
        )
        form.is_valid(raise_exception=True)
        return form.validated_data

    def fill(self, request: Request, item: OfCollection, values: Any) -> list[str]:
        for field, value in values.items():
            if field != "recordings":
                setattr(item, field, value)
        return take_files(request, item, **_FILES)

    def after_save(self, request: Request, item: OfCollection, values: Any) -> None:
        if "recordings" not in values:
            return
        thing = cast("Thing", item)
        readable = readable_recordings(request.user)
        found = {m.uuid: m for m in readable.filter(uuid__in=values["recordings"])}
        if missing := [str(u) for u in values["recordings"] if u not in found]:
            raise serializers.ValidationError({"recordings": missing})
        # A link that this person cannot see is not theirs to cut
        ThingRecording.objects.filter(thing=thing, recording__in=readable).delete()
        ThingRecording.objects.bulk_create(
            ThingRecording(thing=thing, recording=found[u])
            for u in dict.fromkeys(values["recordings"])
        )

    def show(self, request: Request, item: OfCollection) -> dict[str, Any]:
        thing = cast("Thing", item)
        readable = readable_recordings(request.user)
        links = thing.links.filter(recording__in=readable).prefetch_related(
            Prefetch("recording", MediaStore.objects.shown())
        )
        steps = ThingStep.objects.filter(thing=thing)
        return {
            **_short(thing),
            "group_name": thing.group.name,
            "may_change": user_can_change(
                request.user, thing.group, thing.created_by_id
            ),
            "recordings": MediaStoreSerializer(
                [link.recording for link in links], many=True
            ).data,
            "steps": [_step(step) for step in steps],
        }


def _step(step: ThingStep) -> dict[str, Any]:
    return {
        "id": step.pk,
        "text": step.text,
        "picture": _url(step.picture),
        "voice": _url(step.voice),
    }


class ThingsOfCollectionView(_ThingsView):
    def get(self, request: Request, id: int) -> Response:
        group = self.group_to_read(request, id)
        found = self.readable(request).filter(group=group)
        if kind := request.GET.get("kind"):
            found = found.filter(kind=kind)
        if word := request.GET.get("search", "").strip():
            found = found.filter(Q(name__icontains=word) | Q(text__icontains=word))
        return Response([_short(thing) for thing in found])

    def post(self, request: Request, id: int) -> Response:
        return self.make(request, id)


class ThingView(_ThingsView):
    def get(self, request: Request, uuid: uuid.UUID) -> Response:
        thing = get_object_or_404(self.readable(request), uuid=uuid)
        return Response(self.show(request, thing))

    def patch(self, request: Request, uuid: uuid.UUID) -> Response:
        return self.change(request, uuid)

    def delete(self, request: Request, uuid: uuid.UUID) -> Response:
        return self.remove(request, uuid)


class RestoreThingView(_ThingsView):
    def post(self, request: Request, uuid: uuid.UUID) -> Response:
        return self.take_back(request, uuid)


class ThingsOfRecordingView(_ThingsView):
    """Which things does a recording speak about?"""

    def get(self, request: Request, uuid: uuid.UUID) -> Response:
        media = get_object_or_404(readable_recordings(request.user), uuid=uuid)
        found = self.readable(request).filter(links__recording=media)
        return Response([_short(thing) for thing in found])


# ── The steps of a recipe ─────────────────────────────────────────────────────


class StepsView(_ThingsView):
    @transaction.atomic
    def post(self, request: Request, uuid: uuid.UUID) -> Response:
        thing = self.mine(request, uuid)
        if thing.steps.count() >= _MOST_STEPS:
            raise serializers.ValidationError({"steps": "Too many."})
        form = StepForm(data=request.data)
        form.is_valid(raise_exception=True)
        last = thing.steps.aggregate(last=Max("order"))["last"]
        step = ThingStep(thing=thing, order=(last or 0) + 1, **form.validated_data)
        take_files(request, step, **_FILES)
        if not (step.text or step.picture or step.voice):
            raise serializers.ValidationError({"text": "The step says nothing."})
        step.save()
        return Response(self.show(request, thing), status=status.HTTP_201_CREATED)

    @transaction.atomic
    def put(self, request: Request, uuid: uuid.UUID) -> Response:
        """The same steps in another order."""
        thing = self.mine(request, uuid)
        steps = {step.pk: step for step in thing.steps.all()}
        order = fields_of(request).get("order")
        if not isinstance(order, list) or sorted(map(str, order)) != sorted(
            map(str, steps)
        ):
            raise serializers.ValidationError({"order": "Name each step once."})
        for number, pk in enumerate(order, 1):
            steps[int(pk)].order = number
        ThingStep.objects.bulk_update(steps.values(), ["order"])
        return Response(self.show(request, thing))


class StepView(_ThingsView):
    @transaction.atomic
    def patch(self, request: Request, uuid: uuid.UUID, pk: int) -> Response:
        thing = self.mine(request, uuid)
        step = get_object_or_404(ThingStep, thing=thing, pk=pk)
        form = StepForm(step, data=request.data, partial=True)
        form.is_valid(raise_exception=True)
        step.text = form.validated_data.get("text", step.text)
        old = take_files(request, step, **_FILES)
        step.save()
        for name in old:
            erase_at_once(name)
        return Response(self.show(request, thing))

    def delete(self, request: Request, uuid: uuid.UUID, pk: int) -> Response:
        thing = self.mine(request, uuid)
        get_object_or_404(ThingStep, thing=thing, pk=pk).delete()
        return Response(self.show(request, thing))
