"""Create recordings and notes from an export that somebody sent."""

from __future__ import annotations

import mimetypes
from typing import TYPE_CHECKING, Any, cast

from django.utils import timezone
from django.utils.dateparse import parse_date, parse_datetime

from papadapi.annotate.serializers import AnnotationSerializer
from papadapi.archive.chapters import read_chapters
from papadapi.archive.models import MediaStore
from papadapi.archive.when import is_when
from papadapi.archive.words import read_rows, set_words
from papadapi.common.activity import Did, Kind, write_down
from papadapi.common.functions import create_or_update_tag
from papadapi.common.marks import MarkForm
from papadapi.common.models import Group, Question
from papadapi.common.permissions import visible_items
from papadapi.common.serializers import QuestionsSerializer
from papadapi.importexport.bundle import NOTE_FILES, BadBundleError, BundleReader

if TYPE_CHECKING:
    from datetime import date, datetime

    from papadapi.annotate.models import Annotation
    from papadapi.users.models import User

Row = dict[str, Any]


class Importer:
    """One import by one person. Run it in a transaction: it may raise midway.

    ``recordings`` and ``notes`` are what it made, for the jobs that follow.
    """

    def __init__(self, bundle: BundleReader, person: User) -> None:
        self.bundle = bundle
        self.person = person
        self.recordings: list[MediaStore] = []
        self.notes: list[Annotation] = []
        self._new_uuid: dict[str, str] = {}

    def new_collection(self, changes: Row) -> Group:
        """Make a collection; *changes* replace what the bundle says about it."""
        rows = self._rows("archive")
        said = self.bundle.data.get("group", {})
        if not isinstance(said, dict):
            raise BadBundleError("group is not an object")
        name = changes.get("name") or said.get("group_name")
        if not name:
            # One recording has no collection in its bundle
            name = next((str(r.get("name", "")) for r in rows.values()), "") or "Import"
        mark = MarkForm(data=said.get("group_mark") or {})
        group = Group.objects.create(
            mark=mark.validated_data if mark.is_valid() else {},
            name=str(name)[:100],
            description=changes.get("description", said.get("group_description", "")),
            is_public=bool(
                changes.get("is_public", said.get("group_visibility", False))
            ),
            is_active=True,
            delete_wait_for=7,
        )
        group.users.add(self.person, through_defaults={"role": "keeper"})
        for row in said.get("questions", []):
            form = QuestionsSerializer(data=row)
            if not form.is_valid():
                raise BadBundleError(f"question: {form.errors}")
            group.extra_group_questions.add(form.save())
        self.recordings_into(group)
        return group

    def recordings_into(self, group: Group) -> None:
        write_down(self.person, group, Did.ADDED, Kind.COLLECTION, group.name)
        rows = self._rows("archive")
        questions = {
            (q.question, q.question_type): q for q in group.extra_group_questions.all()
        }
        made = [
            (self._recording(key, row, group, questions), row)
            for key, row in rows.items()
        ]
        # After all recordings: a note can point at another one of them
        for media, row in made:
            self._notes(self._object(row.get("annotations") or {}), media)

    def notes_onto(self, media: MediaStore) -> None:
        archive = self._object(self.bundle.data.get("archive"))
        if "annotation" not in archive:
            raise BadBundleError("the bundle holds recordings, not a note")
        self._notes(self._object(archive["annotation"]), media)

    # ── parts ────────────────────────────────────────────────────────────────

    def _rows(self, key: str) -> dict[str, Row]:
        rows = self._object(self.bundle.data.get(key))
        if "annotation" in rows:
            raise BadBundleError("the bundle holds a note, not recordings")
        return {name: self._object(row) for name, row in rows.items()}

    @staticmethod
    def _object(value: object) -> Row:
        if not isinstance(value, dict):
            raise BadBundleError("expected an object")
        return cast("Row", value)

    def _recording(
        self, key: str, row: Row, group: Group, questions: dict[Any, Question]
    ) -> MediaStore:
        name, file_name = row.get("name"), row.get("media_file_name")
        if not isinstance(name, str) or not isinstance(file_name, str):
            raise BadBundleError("a recording has no name or no file")
        when = str(row.get("happened") or "")
        kind = mimetypes.guess_type(file_name)[0] or row.get("media_type") or ""
        media = MediaStore(
            name=name[:300],
            description=str(row.get("description") or ""),
            speaker=str(row.get("speaker") or "").strip()[:200],
            happened=when if is_when(when) else "",
            licence=_licence(row.get("licence")),
            warning=str(row.get("warning") or "")[:300],
            opens_on=_day(row.get("opens_on")),
            chapters=read_chapters(row.get("chapters")) or [],
            is_public=bool(row.get("is_public", True)) and not row.get("opens_on"),
            group=group,
            created_by=self.person,
            extra_group_response=_answers(row.get("answers"), questions),
            orig_name=file_name[:300],
            file_extension=str(kind)[:100],
        )
        content = self.bundle.open(file_name)
        media.orig_size = content.size
        # Set, not .save(): the storage name comes from a hash of the content,
        # and that needs the field to have the file first
        media.upload = content
        if row.get("cover_file_name"):
            media.cover = self.bundle.open(str(row["cover_file_name"]))
        if row.get("consent_file_name"):
            media.consent = self.bundle.open(str(row["consent_file_name"]))
            media.consent_at = _moment(row.get("consent_at")) or timezone.now()
        media.save()
        words = read_rows(row.get("words"))
        if words:
            set_words(media, words)
        self._tag(media, row)
        self._new_uuid[key] = str(media.uuid)
        self.recordings.append(media)
        return media

    def _notes(self, rows: Row, media: MediaStore) -> None:
        waiting = {key: self._object(row) for key, row in rows.items()}
        made: dict[str, Annotation] = {}
        # Parents first. A reply whose parent is not here becomes a plain note:
        # its number could be a note in a collection of somebody else.
        while waiting:
            ready = [k for k, r in waiting.items() if r.get("reply_to") not in waiting]
            for key in ready or list(waiting):
                row = waiting.pop(key)
                parent = made.get(str(row.get("reply_to")))
                made[key] = self._note(row, media, parent)

    def _note(
        self, row: Row, media: MediaStore, parent: Annotation | None
    ) -> Annotation:
        kind = row.get("annotation_type")
        if kind is None:  # the first version of the format did not say
            kind = "image" if row.get("annotation_image") else "text"
        form = AnnotationSerializer(
            data={
                "annotation_text": row.get("annotation_text") or "",
                "annotation_type": kind,
                "is_question": row.get("is_question") is True,
                "names_person": row.get("names_person") is True,
                "media_target": row.get("media_target") or "",
                "media_reference_id": str(media.uuid),
                "reply_to": parent.pk if parent else None,
                "media_ref_uuid": self._pointed_at(row.get("media_ref_uuid")),
            }
        )
        if not form.is_valid():
            raise BadBundleError(f"note: {form.errors}")
        note: Annotation = form.save(group=media.group, created_by=self.person)
        for field in NOTE_FILES:
            if row.get(field):
                setattr(note, field, self.bundle.open(str(row[field])))
        note.save()
        self._tag(note, row)
        self.notes.append(note)
        return note

    def _pointed_at(self, old: object) -> str | None:
        """The recording a note points at: the new copy, or one the person sees."""
        if not old:
            return None
        if str(old) in self._new_uuid:
            return self._new_uuid[str(old)]
        try:
            seen = MediaStore.objects.filter(visible_items(self.person), uuid=str(old))
            return str(old) if seen.exists() else None
        except (ValueError, TypeError) as exc:
            raise BadBundleError("media_ref_uuid") from exc

    @staticmethod
    def _tag(item: MediaStore | Annotation, row: Row) -> None:
        for name in str(row.get("tags") or "").split(","):
            tag = create_or_update_tag(name)
            if tag:
                item.tags.add(tag)


def _moment(value: object) -> datetime | None:
    try:
        found = parse_datetime(str(value))
    except ValueError:  # well formed, but there is no such day
        return None
    return found if found and timezone.is_aware(found) else None


def _day(value: object) -> date | None:
    try:
        return parse_date(str(value))
    except ValueError:
        return None


def _licence(value: object) -> str:
    """An unknown one is not guessed: a wrong licence gives a right away."""
    return str(value) if value in MediaStore.Licence.values else ""


def _answers(raw: object, questions: dict[Any, Question]) -> list[Row]:
    """Tie each answer to the same question here, found by its text.

    A number from another site could be a different question here, so an answer
    without a match gets a negative one.
    """
    if not isinstance(raw, list):
        return []
    result: list[Row] = []
    for number, answer in enumerate(raw, start=1):
        if not isinstance(answer, dict):
            raise BadBundleError("answer")
        text, kind = str(answer.get("question")), str(answer.get("question_type"))
        match = questions.get((text, kind))
        result.append(
            {
                "question_id": match.pk if match else -number,
                "question": text,
                "question_type": kind,
                "question_mandatory": bool(answer.get("question_mandatory")),
                "response": str(answer.get("response", "")),
            }
        )
    return result
