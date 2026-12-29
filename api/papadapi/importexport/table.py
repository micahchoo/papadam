"""Fill in names, dates and tags of many recordings from one table.

A person takes the table of a collection, completes it in any table program,
and sends it back. First they see what would change; then it is stored. An
empty cell changes nothing, so a half-filled table can do no harm.
"""

from __future__ import annotations

import csv
import io
import re
from collections import defaultdict
from typing import TYPE_CHECKING, Any, cast

from django.db import transaction
from django.http import HttpResponse
from django.shortcuts import get_object_or_404
from rest_framework import serializers
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from papadapi.archive.models import MediaStore
from papadapi.archive.when import is_when
from papadapi.common.activity import write_down_changed
from papadapi.common.functions import (
    count_tags,
    find_tags,
    plain,
)
from papadapi.common.models import Group
from papadapi.common.permissions import (
    role_can_change,
    role_in,
    user_can_access_group,
)
from papadapi.importexport.folders import safe_cell

if TYPE_CHECKING:
    from rest_framework.request import Request

    from papadapi.users.models import User

MOST_BYTES = 5 * 1024 * 1024
MOST_ROWS = 5000

# Column -> other words that people use for it
COLUMNS = {
    "Recording": {"id", "uuid"},
    "File": {"file name", "filename"},
    "Name": {"title"},
    "Speaker": {"who speaks", "person"},
    "Language": {"dialect"},
    "When it was": {"date", "when", "year"},
    "Where it was": {"place", "where", "location", "village"},
    "Description": {"text"},
    "Tags": {"tag", "keywords"},
}
_KEYS = {w: name for name, more in COLUMNS.items() for w in {name.lower(), *more}}
_COLUMNS_THAT_CHANGE = (
    "Name", "Speaker", "Language", "When it was", "Where it was", "Description",
    "Tags",
)  # fmt: skip
_LONGEST = {"Name": 300, "Speaker": 200, "Language": 80, "Where it was": 120}

_FIELDS = {
    "Name": "name",
    "Speaker": "speaker",
    "Language": "language",
    "When it was": "happened",
    "Where it was": "place",
    "Description": "description",
}

Row = dict[str, str]
Changes = dict[str, tuple[str, str]]  # Column -> old, new


class ProblemError(Exception):
    """This row changes nothing. The code tells the page which words to show."""


def _values(media: MediaStore) -> Row:
    return {
        "Recording": str(media.uuid),
        "File": media.orig_name,
        "Name": media.name,
        "Speaker": media.speaker,
        "Language": media.language,
        "When it was": media.happened,
        "Where it was": media.place,
        "Description": plain(media.description),
        "Tags": ", ".join(sorted(t.name for t in media.tags.all())),
    }


# ── Reading what a table program made ─────────────────────────────────────────


def _text(data: bytes) -> str:
    if data.startswith((b"\xff\xfe", b"\xfe\xff")):
        return data.decode("utf-16", errors="replace")
    try:
        return data.decode("utf-8-sig")
    except UnicodeDecodeError:
        return data.decode("cp1252", errors="replace")


def read_table(data: bytes) -> list[Row]:
    text = _text(data)
    first = text.split("\n", 1)[0]
    # In many countries a table program writes ; because , is in their numbers
    mark = max(",;\t", key=first.count)
    try:
        rows = list(csv.reader(io.StringIO(text, newline=""), delimiter=mark))
    except csv.Error as exc:
        raise serializers.ValidationError({"file": "not_a_table"}) from exc
    head = [_KEYS.get(cell.strip().lower(), "") for cell in rows[0]] if rows else []
    if not {"Recording", "File", "Name"} & set(head):
        raise serializers.ValidationError({"file": "not_a_table"})
    if len(rows) > MOST_ROWS + 1:
        raise serializers.ValidationError({"file": "too_long"})
    return [
        {k: _clean(v) for k, v in zip(head, row, strict=False) if k}
        for row in rows[1:]
    ]


def _clean(cell: str) -> str:
    # The mark that safe_cell puts before a formula
    return re.sub(r"^'(?=[=+\-@])", "", cell.strip())


def _when(text: str) -> str:
    """Table programs turn 1974-05-12 into 12-05-1974 or 12/05/1974."""
    turned = re.fullmatch(r"(\d{1,2})[-/.](\d{1,2})[-/.](\d{4})", text, re.ASCII)
    if turned:
        day, month, year = turned.groups()
        if int(month) > 12:
            day, month = month, day
        text = f"{year}-{int(month):02}-{int(day):02}"
    if not is_when(text):
        raise ProblemError("bad_date")
    return text


# ── What would change ─────────────────────────────────────────────────────────


class _Finder:
    """The recording that a row means: by its id, else its file, else its name."""

    def __init__(self, group: Group) -> None:
        found = MediaStore.objects.filter(group=group, is_delete=False)
        self._by: dict[str, dict[str, list[MediaStore]]] = {
            key: defaultdict(list) for key in ("Recording", "File", "Name")
        }
        for media in found.prefetch_related("tags"):
            values = _values(media)
            for key, index in self._by.items():
                index[values[key].strip()].append(media)

    def find(self, row: Row) -> MediaStore:
        for key, index in self._by.items():
            wanted = row.get(key)
            if not wanted:
                continue
            found = index.get(wanted, [])
            if len(found) > 1:
                raise ProblemError("double")
            if found:
                return found[0]
            if key != "Recording":
                continue
            break
        raise ProblemError("not_found")


def _changes(media: MediaStore, row: Row) -> Changes:
    now = _values(media)
    changes: Changes = {}
    for key in _COLUMNS_THAT_CHANGE:
        new = row.get(key)
        if not new:
            continue
        if len(new) > _LONGEST.get(key, 10_000):
            raise ProblemError("too_long")
        if key == "When it was":
            new = _when(new)
        if key == "Tags":
            new = ", ".join(sorted({t for t in _tags(new) if t}))
        if " ".join(new.split()) != " ".join(now[key].split()):
            changes[key] = (now[key], new)
    return changes


def _tags(cell: str) -> list[str]:
    tags = [t.strip().lower() for t in re.split(r"[,;]", cell)]
    if any(len(t) > 100 for t in tags):
        raise ProblemError("too_long")
    return tags


def _store(rows: list[tuple[MediaStore, Changes]]) -> None:
    for media, changes in rows:
        new = {_FIELDS[key]: to for key, (_, to) in changes.items() if key in _FIELDS}
        for field, value in new.items():
            setattr(media, field, value)
        # Not the whole row: the server can have stored something in it since we
        # read it. The date also when only tags change: other archives read it.
        media.save(update_fields=[*new, "updated_at"])
    _store_tags(
        {m: _tags(changes["Tags"][1]) for m, changes in rows if "Tags" in changes}
    )


def _store_tags(wanted: dict[MediaStore, list[str]]) -> None:
    """All rows at once, and last: other people wait while a tag is counted."""
    before = [tag for media in wanted for tag in media.tags.all()]
    after = find_tags(name for names in wanted.values() for name in names)
    of_name = {tag.name: tag for tag in after}
    links = MediaStore.tags.through
    links._default_manager.filter(mediastore__in=wanted).delete()
    links._default_manager.bulk_create(
        [
            links(mediastore=media, tags=of_name[name])
            for media, names in wanted.items()
            for name in {*names} - {""}
        ],
        ignore_conflicts=True,  # somebody can give the same tag at the same moment
    )
    count_tags([*before, *after])


class TableForm(serializers.Serializer):
    file = serializers.FileField()
    store = serializers.BooleanField(default=False)


class TableView(APIView):
    permission_classes = [IsAuthenticated]

    def _group(self, request: Request, id: int) -> Group:
        group = get_object_or_404(Group, id=id)
        if not user_can_access_group(request.user, group, is_safe_method=False):
            self.permission_denied(request, "You may only listen here.")
        return group

    def get(self, request: Request, id: int) -> HttpResponse:
        group = self._group(request, id)
        answer = HttpResponse(content_type="text/csv; charset=utf-8")
        answer["Content-Disposition"] = 'attachment; filename="recordings.csv"'
        answer.write("\ufeff")  # Excel then reads every script correctly
        table = csv.DictWriter(answer, list(COLUMNS))
        table.writeheader()
        found = MediaStore.objects.filter(group=group, is_delete=False)
        for media in found.prefetch_related("tags").order_by("created_at"):
            table.writerow({k: safe_cell(v) for k, v in _values(media).items()})
        return answer

    @transaction.atomic
    def post(self, request: Request, id: int) -> Response:
        group = self._group(request, id)
        form = TableForm(data=request.data)
        form.is_valid(raise_exception=True)
        if form.validated_data["file"].size > MOST_BYTES:
            raise serializers.ValidationError({"file": "too_long"})
        me = cast("User", request.user)
        role = role_in(me, group)
        finder = _Finder(group)
        seen: set[int] = set()
        changed: list[dict[str, Any]] = []
        to_store: list[tuple[MediaStore, Changes]] = []
        problems: list[dict[str, Any]] = []
        for number, row in enumerate(
            read_table(form.validated_data["file"].read()), start=2
        ):
            if not any(row.values()):
                continue
            try:
                media = finder.find(row)
                if media.pk in seen:
                    raise ProblemError("twice")
                seen.add(media.pk)
                changes = _changes(media, row)
                if changes and not role_can_change(role, me, media.created_by_id):
                    raise ProblemError("not_yours")
            except ProblemError as problem:
                named = row.get("Name") or row.get("File") or row.get("Recording", "")
                problems.append(
                    {"row": number, "name": named[:100], "problem": str(problem)}
                )
                continue
            if not changes:
                continue
            changed.append(
                {
                    "uuid": str(media.uuid),
                    "name": media.name,
                    "changes": [
                        {"what": k, "old": old, "new": new}
                        for k, (old, new) in changes.items()
                    ],
                }
            )
            to_store.append((media, changes))
        if form.validated_data["store"]:
            _store(to_store)
            write_down_changed(me, group, {m.uuid: m.name for m, _ in to_store})
        return Response(
            {
                "changed": changed,
                "problems": problems,
                "stored": form.validated_data["store"],
            }
        )
