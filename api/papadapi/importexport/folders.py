"""Collections as plain folders and two tables, for a computer without this app.

    READ ME.txt
    recordings.csv, notes.csv            one row each; File leads to the file
    things.csv, to do.csv                when there are any
    01 Songs/001 Rain/recording.mp3
    01 Songs/things/001 Pot.jpg
    01 Songs/001 Rain/note 1.jpg
    01 Songs/001 Rain/the speaker says yes.webm
"""

from __future__ import annotations

import csv
import os
import re
from subprocess import CalledProcessError
from tempfile import TemporaryDirectory
from typing import TYPE_CHECKING, Any

import structlog

from papadapi.annotate.models import Annotation
from papadapi.archive.models import MediaStore
from papadapi.common.functions import plain
from papadapi.common.permissions import user_can_change
from papadapi.common.stored_files import fetched
from papadapi.importexport.bundle import NOTE_FILES
from papadapi.things.models import Thing, ToDo

if TYPE_CHECKING:
    from collections.abc import Callable, Iterable

    from papadapi.common.models import Group
    from papadapi.users.models import User

    # Takes a name with / in it, and a file on the disk to copy there
    Put = Callable[[str, str], object]

log = structlog.get_logger(__name__)

MISSING = "MISSING"

RECORDING_COLUMNS = [
    "Collection", "Name", "Speaker", "Language", "When it was", "Where it was",
    "How others may use it", "Warning",
    "Description", "Tags", "Answers", "Added by", "Added on",
    "Who can listen", "Speaker said yes on", "File",
]  # fmt: skip
NOTE_COLUMNS = [
    "Collection", "Recording", "Note", "Answers note",
    "Is a question", "Is the name of a person", "Said again",
    "From", "To", "Text", "Tags",
    "Added by", "Added on", "File", "Recording file",
]  # fmt: skip

THING_COLUMNS = [
    "Collection", "Kind", "Name", "Text", "Steps", "Recordings", "Who can see it",
    "Added by", "Added on", "Files",
]  # fmt: skip
TO_DO_COLUMNS = [
    "Collection", "Kind", "Text", "Who", "Until", "Place", "Recording", "At second",
    "Done on", "What was done", "Added by", "Added on", "Files",
]  # fmt: skip

READ_ME = """\
These are {recordings} recordings and {notes} notes from papad.

Each collection is a folder. Each recording is a folder inside it, with its notes.
recordings.csv and notes.csv are tables. Open them with Excel, LibreOffice or any
text editor. The column "File" says where the file is.
{missing}"""
SOME_MISSING = """
{count} files were not in the storage. The tables say MISSING in their place.
"""


def write_folders(groups: Iterable[Group], put: Put, person: User | None) -> None:
    """Write *groups* with *put*. *person* None is whoever runs the server."""
    with TemporaryDirectory() as desk:
        _Writer(put, person, desk).write(groups)


class _Writer:
    def __init__(self, put: Put, person: User | None, desk: str) -> None:
        self._put, self._person, self._desk = put, person, desk
        self._missing = 0

    def write(self, groups: Iterable[Group]) -> None:
        recordings: list[dict[str, Any]] = []
        notes: list[dict[str, Any]] = []
        things: list[dict[str, Any]] = []
        to_do: list[dict[str, Any]] = []
        for number, group in enumerate(groups, 1):
            folder = f"{number:02} {_safe(group.name)}"
            media = MediaStore.objects.filter(group=group, is_delete=False)
            media = media.select_related("created_by").prefetch_related("tags")
            for place, item in enumerate(media.order_by("id"), 1):
                here = f"{folder}/{place:03} {_safe(item.name)}"
                recordings.append(self._recording(group, item, here))
                notes += self._notes(group, item, here, recordings[-1]["File"])
            things += self._things(group, folder)
            to_do += self._to_do(group, folder)
        if things:
            self._table("things.csv", THING_COLUMNS, things)
        if to_do:
            self._table("to do.csv", TO_DO_COLUMNS, to_do)
        self._table("recordings.csv", RECORDING_COLUMNS, recordings)
        self._table("notes.csv", NOTE_COLUMNS, notes)
        missing = SOME_MISSING.format(count=self._missing) if self._missing else ""
        text = READ_ME.format(
            recordings=len(recordings), notes=len(notes), missing=missing
        )
        with open(os.path.join(self._desk, "text"), "w", encoding="utf-8") as f:
            f.write(text)
        self._put("READ ME.txt", f.name)

    def _recording(self, group: Group, media: MediaStore, here: str) -> dict[str, Any]:
        if media.consent and (
            self._person is None
            or user_can_change(self._person, group, media.created_by_id)
        ):
            self._file(media.consent.name, f"{here}/the speaker says yes")
        if media.cover:
            self._file(media.cover.name, f"{here}/cover")
        return {
            "Collection": group.name,
            "Name": media.name,
            "Speaker": media.speaker,
            "Language": media.language,
            "When it was": media.happened,
            "Where it was": media.place,
            "How others may use it": media.get_licence_display(),
            "Warning": media.warning,
            "Description": plain(media.description),
            "Tags": ", ".join(t.name for t in media.tags.all()),
            "Answers": _answers(media.extra_group_response),
            "Added by": media.created_by.username if media.created_by else "",
            "Added on": f"{media.created_at:%Y-%m-%d}",
            "Who can listen": (
                "Everyone" if media.is_public and group.is_public else "Members"
            ),
            "Speaker said yes on": (
                f"{media.consent_at:%Y-%m-%d}" if media.consent_at else ""
            ),
            "File": self._file(media.upload.name, f"{here}/recording"),
        }

    def _notes(
        self, group: Group, media: MediaStore, here: str, sound: str
    ) -> list[dict[str, Any]]:
        found = Annotation.objects.filter(
            media_reference_id=str(media.uuid), is_delete=False
        )
        found = found.select_related("created_by").prefetch_related("tags")
        notes = list(found.order_by("id"))
        numbers = {note.pk: number for number, note in enumerate(notes, 1)}
        rows = []
        for note in notes:
            start, end = _part(note.media_target)
            stored = [getattr(note, f).name for f in NOTE_FILES if getattr(note, f)]
            name = f"{here}/note {numbers[note.pk]}"
            files = [
                self._file(s, name + (f" ({i})" if i > 1 else ""))
                for i, s in enumerate(stored, 1)
            ]
            rows.append(
                {
                    "Collection": group.name,
                    "Recording": media.name,
                    "Note": numbers[note.pk],
                    "Answers note": numbers.get(note.reply_to_id or 0, ""),
                    "Is a question": "yes" if note.is_question else "",
                    "Is the name of a person": "yes" if note.names_person else "",
                    "Said again": note.said_in or note.said_again,
                    "From": start,
                    "To": end,
                    "Text": plain(note.annotation_text),
                    "Tags": ", ".join(t.name for t in note.tags.all()),
                    "Added by": note.created_by.username if note.created_by else "",
                    "Added on": f"{note.created_at:%Y-%m-%d}",
                    "File": "; ".join(files),
                    "Recording file": sound,
                }
            )
        return rows

    def _things(self, group: Group, folder: str) -> list[dict[str, Any]]:
        rows = []
        found = Thing.objects.filter(group=group, is_delete=False)
        for number, thing in enumerate(found.select_related("created_by"), 1):
            name = f"{folder}/things/{number:03} {_safe(thing.name)}"
            files = [
                self._file(thing.picture.name, name),
                self._file(thing.voice.name, name),
            ]
            steps = list(thing.steps.all())
            for place, step in enumerate(steps, 1):
                files += [
                    self._file(step.picture.name, f"{name} step {place}"),
                    self._file(step.voice.name, f"{name} step {place}"),
                ]
            told = thing.recordings.filter(is_delete=False)
            rows.append(
                {
                    "Collection": group.name,
                    "Kind": thing.get_kind_display(),
                    "Name": thing.name,
                    "Text": thing.text,
                    "Steps": "\n".join(
                        f"{i}. {step.text}" for i, step in enumerate(steps, 1)
                    ),
                    "Recordings": "; ".join(told.values_list("name", flat=True)),
                    "Who can see it": (
                        "Everyone" if thing.is_public and group.is_public else "Members"
                    ),
                    **_added(thing),
                    "Files": "; ".join(filter(None, files)),
                }
            )
        return rows

    def _to_do(self, group: Group, folder: str) -> list[dict[str, Any]]:
        rows = []
        found = ToDo.objects.filter(group=group, is_delete=False)
        for number, item in enumerate(found.select_related("created_by", "recording")):
            name = f"{folder}/to do/{number + 1:03} {_safe(str(item))}"
            files = [
                self._file(item.picture.name, name),
                self._file(item.voice.name, name),
                self._file(item.done_picture.name, f"{name} done"),
            ]
            rows.append(
                {
                    "Collection": group.name,
                    "Kind": item.get_kind_display(),
                    "Text": item.text,
                    "Who": item.who,
                    "Until": item.due or "",
                    "Place": item.place,
                    "Recording": item.recording.name if item.recording else "",
                    "At second": "" if item.at is None else round(item.at),
                    "Done on": f"{item.done_at:%Y-%m-%d}" if item.done_at else "",
                    "What was done": item.done_text,
                    **_added(item),
                    "Files": "; ".join(filter(None, files)),
                }
            )
        return rows

    def _file(self, stored: str | None, name: str) -> str:
        """Copy a stored file; return its name here. One lost file stops nothing."""
        if not stored:
            return ""
        try:
            with fetched(stored) as path:
                full = name + os.path.splitext(path)[1]
                self._put(full, path)
                return full
        # A stream that lost its playlist makes ffmpeg stop instead
        except (FileNotFoundError, CalledProcessError):
            log.warning("folders_file_missing", name=stored)
            self._missing += 1
            return MISSING

    def _table(self, name: str, columns: list[str], rows: list[dict[str, Any]]) -> None:
        path = os.path.join(self._desk, name)
        # The mark at the start makes Excel read every script correctly
        with open(path, "w", encoding="utf-8-sig", newline="") as f:
            table = csv.DictWriter(f, columns)
            table.writeheader()
            for row in rows:
                table.writerow({k: safe_cell(v) for k, v in row.items()})
        self._put(name, path)


def _added(item: Thing | ToDo) -> dict[str, str]:
    return {
        "Added by": item.created_by.username if item.created_by else "",
        "Added on": f"{item.created_at:%Y-%m-%d}",
    }


def _safe(name: str) -> str:
    """A name that Windows, a Mac and a phone all accept for a folder."""
    name = re.sub(r'[\x00-\x1f\x7f\\/:*?"<>|]+', " ", name)
    # 50 letters of an Indian script are 150 bytes, and the limit is 255
    return re.sub(r"\s+", " ", name)[:50].strip(". ") or "no name"


def safe_cell(value: object) -> object:
    """A table program runs a text that starts like a formula. Stop that."""
    text = str(value)
    return f"'{text}" if text.startswith(("=", "+", "-", "@", "\t", "\r")) else value


def _part(target: str) -> tuple[str, str]:
    """``t=61,75.5`` as 1:01 and 1:15."""
    # A place in the picture can follow the time: t=61,75&xywh=percent:10,20,5,5
    match = re.fullmatch(r"t=(\d+(?:\.\d+)?),(\d+(?:\.\d+)?)(?:&.*)?", target or "")
    if not match:
        return "", ""
    start, end = (int(float(s)) for s in match.groups())
    return f"{start // 60}:{start % 60:02}", f"{end // 60}:{end % 60:02}"


def _answers(raw: object) -> str:
    rows = raw if isinstance(raw, list) else []
    return "; ".join(
        f"{r.get('question')}: {r['response']}"
        for r in rows
        if isinstance(r, dict) and r.get("response") not in (None, "")
    )
