"""What a collection holds beside its recordings, in and out of an export."""

from __future__ import annotations

import os
from typing import TYPE_CHECKING, Any

from django.core.files.base import ContentFile
from django.db.models import Q
from django.utils.dateparse import parse_date, parse_datetime
from django.utils.timezone import is_aware

from papadapi.common.photos import small_photo
from papadapi.things.models import Thing, ThingRecording, ThingStep, ToDo

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping
    from uuid import UUID

    from papadapi.archive.models import MediaStore
    from papadapi.common.models import Group
    from papadapi.importexport.bundle import BundleReader, BundleWriter
    from papadapi.importexport.stored import Stored
    from papadapi.users.models import User

Row = dict[str, Any]
# A sound with another ending could be a page with a program in it
_SOUNDS = (".m4a", ".mp3", ".ogg", ".webm", ".wav")
_MOST_STEPS = 200


# ── Out ───────────────────────────────────────────────────────────────────────


def _files(item: Thing | ThingStep | ToDo, bundle: BundleWriter) -> Row:
    names = ("picture", "voice", "done_picture")
    stored = {name: getattr(item, name, None) for name in names}
    return {name: bundle.add_file(file) for name, file in stored.items() if file}


def describe_things(group: Group, bundle: BundleWriter) -> dict[str, Row]:
    things = Thing.objects.filter(group=group, is_delete=False)
    return {
        str(thing.world_id): {
            "kind": thing.kind,
            "name": thing.name,
            "text": thing.text,
            "is_public": thing.is_public,
            "recordings": [
                str(link.recording.world_id)
                for link in thing.links.select_related("recording")
            ],
            "steps": [
                {"text": step.text, **_files(step, bundle)}
                for step in thing.steps.all()
            ],
            **_files(thing, bundle),
        }
        for thing in things
    }


def describe_to_do(group: Group, bundle: BundleWriter) -> dict[str, Row]:
    items = ToDo.objects.filter(group=group, is_delete=False)
    return {
        str(item.world_id): {
            "kind": item.kind,
            "text": item.text,
            "who": item.who,
            "due": item.due and item.due.isoformat(),
            "place": item.place,
            "is_public": item.is_public,
            "recording": item.recording and str(item.recording.world_id),
            "at": item.at,
            "done_at": item.done_at and item.done_at.isoformat(),
            "done_text": item.done_text,
            **_files(item, bundle),
        }
        for item in items.select_related("recording")
    }


# ── In ────────────────────────────────────────────────────────────────────────


class Beside:
    """Bring them into *group*. What is here already, or was erased, stays so.

    *here* finds the recording of this archive for an identity in the bundle.
    """

    def __init__(
        self,
        bundle: BundleReader,
        group: Group,
        person: User,
        here: Callable[[object], MediaStore | None],
        stored: Stored,
    ) -> None:
        self._bundle, self._group, self._person = bundle, group, person
        self._here, self._stored = here, stored

    def bring(
        self, things: Mapping[UUID, Row], to_do: Mapping[UUID, Row]
    ) -> list[Thing | ToDo]:
        return [
            make(key, row)
            for model, rows, make in (
                (Thing, things, self._thing),
                (ToDo, to_do, self._to_do),
            )
            for key, row in rows.items()
            if not model._default_manager.filter(
                Q(uuid=key) | Q(origin=key), group=self._group
            ).exists()
        ]

    def _photo(self, name: object) -> ContentFile[bytes] | str:
        small = small_photo(self._bundle.open(str(name))) if name else None
        return ContentFile(small, "photo.jpg") if small else ""

    def _voice(self, name: object) -> Any:
        ending = os.path.splitext(str(name or ""))[1].lower()
        return self._bundle.open(str(name)) if ending in _SOUNDS else ""

    def _thing(self, key: UUID, row: Row) -> Thing:
        kind = str(row.get("kind"))
        thing = self._stored.save(
            Thing(
                origin=key,
                group=self._group,
                created_by=self._person,
                kind=kind if kind in Thing.Kind.values else Thing.Kind.OBJECT,
                name=_text(row, "name", 200) or "?",
                text=_text(row, "text", 5000),
                is_public=row.get("is_public") is True,
                picture=self._photo(row.get("picture")),
                voice=self._voice(row.get("voice")),
            )
        )
        found = [self._here(name) for name in _list(row, "recordings")]
        for recording in dict.fromkeys(media for media in found if media):
            ThingRecording.objects.create(thing=thing, recording=recording)
        steps = [step for step in _list(row, "steps") if isinstance(step, dict)]
        for order, step in enumerate(steps[:_MOST_STEPS]):
            self._stored.save(
                ThingStep(
                    thing=thing,
                    order=order,
                    text=_text(step, "text", 2000),
                    picture=self._photo(step.get("picture")),
                    voice=self._voice(step.get("voice")),
                )
            )
        return thing

    def _to_do(self, key: UUID, row: Row) -> ToDo:
        kind, at = str(row.get("kind")), row.get("at")
        second = float(at) if isinstance(at, (int, float)) else -1
        done_at = _read(parse_datetime, row.get("done_at"))
        return self._stored.save(
            ToDo(
                origin=key,
                group=self._group,
                created_by=self._person,
                kind=kind if kind in ToDo.Kind.values else ToDo.Kind.PROBLEM,
                text=_text(row, "text", 500),
                who=_text(row, "who", 200),
                due=_read(parse_date, row.get("due")),
                place=_text(row, "place", 120),
                is_public=row.get("is_public") is True,
                recording=self._here(row.get("recording")),
                at=second if 0 <= second < 10**7 else None,
                done_at=done_at if done_at and is_aware(done_at) else None,
                done_text=_text(row, "done_text", 500),
                picture=self._photo(row.get("picture")),
                voice=self._voice(row.get("voice")),
                done_picture=self._photo(row.get("done_picture")),
            )
        )


def _text(row: Row, name: str, longest: int) -> str:
    return str(row.get(name) or "")[:longest]


def _list(row: Row, name: str) -> list[Any]:
    value = row.get(name)
    return value if isinstance(value, list) else []


def _read[T](parse: Callable[[str], T | None], value: object) -> T | None:
    try:
        return parse(str(value))
    except ValueError:  # well formed, but there is no such day
        return None
