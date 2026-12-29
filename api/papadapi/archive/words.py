"""What is said in a recording, with its times, so that a word can be found.

The stored WebVTT file is the source: the player shows it, and it goes along in
an export. The rows of SpokenLine are made from it, for the search.
"""

from __future__ import annotations

import html
import math
import re
from typing import TYPE_CHECKING, Any, NamedTuple

from django.core.files.base import ContentFile
from django.core.files.storage import default_storage
from django.db import transaction
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import serializers, status
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from papadapi.archive.models import MediaStore, SpokenLine
from papadapi.common.activity import Did, Kind, write_down
from papadapi.common.bin import erase_files
from papadapi.common.body import fields_of
from papadapi.common.permissions import user_can_change, visible_items

if TYPE_CHECKING:
    import uuid
    from collections.abc import Iterable

    from rest_framework.request import Request

MOST_LINES = 20_000
LONGEST_LINE = 2_000
LARGEST_FILE = 5 * 1024 * 1024
# Lines of one recording that a search shows
SHOWN = 3
_BAD_LINE = "Each needs a start, a later end, and words."

_CLOCK = r"(?:(\d{1,3}):)?(\d{1,2}):(\d{2})(?:[.,](\d{1,3}))?"
# The same in WebVTT and in SRT, but for the comma
_TIMES = re.compile(rf"^\s*{_CLOCK}\s*-->\s*{_CLOCK}")
_TAG = re.compile(r"<[^>]*>")


class Line(NamedTuple):
    start: float
    end: float
    text: str


def _seconds(hours: str | None, minutes: str, seconds: str, part: str | None) -> float:
    whole = int(hours or 0) * 3600 + int(minutes) * 60 + int(seconds)
    return whole + int((part or "0").ljust(3, "0")) / 1000


def read_file(content: bytes) -> list[Line]:
    """The lines of a WebVTT or SRT file; an empty list when it is neither."""
    try:
        text = content.decode("utf-8-sig")
    except UnicodeDecodeError:
        return []
    lines: list[Line] = []
    for block in re.split(r"\n\s*\n", text.replace("\r\n", "\n").replace("\r", "\n")):
        rows = block.split("\n")
        at = next((n for n, row in enumerate(rows) if _TIMES.match(row)), None)
        if at is None:
            continue
        found = _TIMES.match(rows[at])
        assert found is not None
        said = html.unescape(_TAG.sub("", " ".join(rows[at + 1 :])))
        said = " ".join(said.split())[:LONGEST_LINE]
        start, end = _seconds(*found.groups()[:4]), _seconds(*found.groups()[4:])
        if said and end > start:
            lines.append(Line(start, end, said))
    return sorted(lines)


def _number(value: object) -> float | None:
    # True is a number for Python
    if not isinstance(value, int | float) or isinstance(value, bool):
        return None
    return value if math.isfinite(value) else None


def read_rows(rows: object) -> list[Line] | None:
    """The lines of a form; None when something is wrong with them."""
    if not isinstance(rows, list) or len(rows) > MOST_LINES:
        return None
    lines = []
    for row in rows:
        if not isinstance(row, dict):
            return None
        start, end = _number(row.get("start")), _number(row.get("end"))
        text = row.get("text")
        if not isinstance(text, str) or len(text) > LONGEST_LINE:
            return None
        said = " ".join(text.split())
        if start is None or end is None or not said or not 0 <= start < end:
            return None
        lines.append(Line(round(start, 3), round(end, 3), said))
    return sorted(lines)


def _clock(seconds: float) -> str:
    whole = round(seconds * 1000)
    return (
        f"{whole // 3_600_000:02}:{whole // 60_000 % 60:02}"
        f":{whole // 1000 % 60:02}.{whole % 1000:03}"
    )


def write_file(lines: Iterable[Line]) -> bytes:
    blocks = [
        f"{_clock(n.start)} --> {_clock(n.end)}\n{html.escape(n.text, quote=False)}"
        for n in lines
    ]
    return "\n\n".join(["WEBVTT", *blocks, ""]).encode()


def index(media: MediaStore, lines: Iterable[Line]) -> None:
    with transaction.atomic():
        media.spoken.all().delete()
        SpokenLine.objects.bulk_create(
            SpokenLine(recording=media, start=n.start, end=n.end, text=n.text)
            for n in lines
        )


def set_words(media: MediaStore, lines: list[Line]) -> None:
    """Replace all that is said; no lines take it away."""
    old = media.transcript_name
    media.transcript_name = (
        default_storage.save(
            f"transcripts/{media.uuid}.vtt", ContentFile(write_file(lines))
        )
        if lines
        else ""
    )
    media.save(update_fields=["transcript_name"])
    index(media, lines)
    if old:
        now = timezone.now()
        transaction.on_commit(lambda: erase_files({old}, now))


def index_stored(media: MediaStore) -> None:
    """For a file that came from the transcriber, or from before this module."""
    with default_storage.open(media.transcript_name) as stored:
        index(media, read_file(stored.read())[:MOST_LINES])


def lines_of(media: MediaStore) -> list[dict[str, Any]]:
    return [
        {"start": n.start, "end": n.end, "text": n.text} for n in media.spoken.all()
    ]


def said_where(found: list[dict[str, Any]], word: str) -> None:
    """Add to each found recording the first places where the word is said."""
    by_uuid: dict[str, list[dict[str, Any]]] = {str(r["uuid"]): [] for r in found}
    said = SpokenLine.objects.filter(
        recording__uuid__in=by_uuid, text__icontains=word
    ).values("recording__uuid", "start", "text")
    for line in said:
        places = by_uuid[str(line["recording__uuid"])]
        if len(places) < SHOWN:
            places.append({"start": line["start"], "text": line["text"]})
    for recording in found:
        recording["said"] = by_uuid[str(recording["uuid"])]


def _one(request: Request, name: str) -> Line | None:
    sent = fields_of(request).get(name)
    lines = read_rows([] if sent is None else [sent])
    if lines is None:
        raise serializers.ValidationError({name: _BAD_LINE})
    return lines[0] if lines else None


class WordsView(APIView):
    """GET for who may hear the recording; the rest for its author and the keepers."""

    permission_classes = [AllowAny]

    def _media(self, request: Request, uuid: uuid.UUID) -> MediaStore:
        readable = MediaStore.objects.filter(
            visible_items(request.user), is_delete=False
        )
        return get_object_or_404(readable, uuid=uuid)

    def get(self, request: Request, uuid: uuid.UUID) -> Response:
        return Response(lines_of(self._media(request, uuid)))

    def _mine(self, request: Request, uuid: uuid.UUID) -> MediaStore:
        """To change its words. The next person waits, so that no change is lost."""
        media = self._media(request, uuid)
        if not user_can_change(request.user, media.group, media.created_by_id):
            self.permission_denied(request)
        return MediaStore.objects.select_for_update(no_key=True).get(pk=media.pk)

    def _store(
        self, request: Request, media: MediaStore, lines: list[Line]
    ) -> Response:
        set_words(media, lines)
        write_down(
            request.user, media.group, Did.CHANGED, Kind.RECORDING, media.name,
            media.uuid,
        )  # fmt: skip
        return Response(lines_of(media))

    @transaction.atomic
    def put(self, request: Request, uuid: uuid.UUID) -> Response:
        """All words. The page sends a file; a page from before PATCH, its lines."""
        media = self._mine(request, uuid)
        sent = request.FILES.get("file")
        lines: list[Line] | None
        if sent:
            lines = read_file(sent.read()) if (sent.size or 0) <= LARGEST_FILE else None
            if not lines or len(lines) > MOST_LINES:
                raise serializers.ValidationError(
                    {"file": "A file with words and times is needed (VTT or SRT)."}
                )
        else:
            lines = read_rows(fields_of(request).get("lines"))
            if lines is None:
                raise serializers.ValidationError({"lines": _BAD_LINE})
        return self._store(request, media, lines)

    @transaction.atomic
    def patch(self, request: Request, uuid: uuid.UUID) -> Response:
        """One line: ``was`` goes and ``line`` comes. The lines of others stay."""
        media = self._mine(request, uuid)
        was, line = _one(request, "was"), _one(request, "line")
        # Rounded, as what is sent
        held = [
            Line(round(n.start, 3), round(n.end, 3), n.text) for n in media.spoken.all()
        ]
        if was in held:
            held.remove(was)
        elif was or (line and any(n.start == line.start for n in held)):
            # Somebody else changed this line after the page showed it
            return Response(status=status.HTTP_409_CONFLICT)
        return self._store(request, media, sorted([*held, line] if line else held))
