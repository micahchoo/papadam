"""Create recordings and notes from an export that somebody sent."""

from __future__ import annotations

import mimetypes
from contextlib import contextmanager
from typing import TYPE_CHECKING, Any, cast
from uuid import UUID, uuid4

from django.core.files.base import ContentFile
from django.db import transaction
from django.db.models import Q
from django.utils import timezone
from django.utils.dateparse import parse_date, parse_datetime

from papadapi.annotate.models import Annotation
from papadapi.annotate.serializers import AnnotationSerializer
from papadapi.archive.chapters import read_chapters, read_turns
from papadapi.archive.models import MediaStore
from papadapi.archive.places import read_spot
from papadapi.archive.when import is_when
from papadapi.archive.words import read_rows, set_words
from papadapi.common.activity import Did, Kind, write_down
from papadapi.common.functions import tag_many
from papadapi.common.marks import MarkForm
from papadapi.common.models import Group, Membership, Question
from papadapi.common.photos import small_photo
from papadapi.common.serializers import QuestionsSerializer
from papadapi.importexport.beside import Beside
from papadapi.importexport.bundle import NOTE_FILES, BadBundleError, BundleReader
from papadapi.importexport.models import Erased
from papadapi.importexport.stored import Stored

if TYPE_CHECKING:
    from collections.abc import Iterator
    from datetime import date, datetime

    from papadapi.things.models import Thing, ToDo
    from papadapi.users.models import User

Row = dict[str, Any]


class Importer:
    """One import by one person. It may raise midway: see all_or_nothing.

    ``recordings`` and ``notes`` are what it made, for the jobs that follow.
    """

    def __init__(self, bundle: BundleReader, person: User) -> None:
        self.bundle = bundle
        self.person = person
        self.recordings: list[MediaStore] = []
        self.notes: list[Annotation] = []
        self.beside: list[Thing | ToDo] = []
        # How many recordings were here before
        self.known = 0
        self._stored = Stored()
        self._new_uuid: dict[str, str] = {}
        self._tags: list[tuple[MediaStore | Annotation, list[str]]] = []

    @classmethod
    @contextmanager
    def all_or_nothing(cls, bundle: BundleReader, person: User) -> Iterator[Importer]:
        """In a transaction. When it fails, the files that it stored go too."""
        importer = cls(bundle, person)
        try:
            with transaction.atomic():
                yield importer
        except BaseException:
            importer._stored.erase()
            raise

    def where_it_belongs(self) -> Group:
        """Into the collection that it comes from, or into a new one."""
        said = self.bundle.data.get("group")
        origin = _uuid(said.get("origin")) if isinstance(said, dict) else None
        place = None
        if origin:
            own = Membership.objects.filter(
                user=self.person,
                role__in=(Membership.Role.KEEPER, Membership.Role.CONTRIBUTOR),
                group__origin=origin,
                group__is_active=True,
            )
            place = own.order_by("group_id").first()
        if not place:
            # Private: nobody was asked who may see it
            return self.new_collection({"is_public": False})
        self.recordings_into(place.group, forget=False)
        return place.group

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
            origin=_uuid(said.get("origin")) or uuid4(),
        )
        group.users.add(self.person, through_defaults={"role": "keeper"})
        if said.get("map_file_name"):
            drawn = small_photo(self.bundle.open(str(said["map_file_name"])), 3000)
            group.map_picture = ContentFile(drawn, "map.jpg") if drawn else ""
            self._stored.save(group, update_fields=["map_picture"])
        for row in said.get("questions", []):
            form = QuestionsSerializer(data=row)
            if not form.is_valid():
                raise BadBundleError(f"question: {form.errors}")
            group.extra_group_questions.add(form.save())
        self.recordings_into(group)
        return group

    def recordings_into(self, group: Group, *, forget: bool = True) -> None:
        """Only what is not here yet, and new notes on what is.

        What was erased here comes back only when a person chose this collection
        for it (*forget*), never by itself.
        """
        # Two at once would both find that a recording is missing. "no_key": people
        # can add to the collection meanwhile, and the copy of files can take hours.
        Group.objects.select_for_update(no_key=True).get(pk=group.pk)
        rows = self._rows("archive")
        erased = set() if forget else erased_in(group)
        rows = {k: r for k, r in rows.items() if _uuid(k) not in erased}
        questions = {
            (q.question, q.question_type): q for q in group.extra_group_questions.all()
        }
        made = []
        for key, row in rows.items():
            media = self._here(key, group)
            if media:
                self.known += 1
                self._new_uuid[key] = str(media.uuid)
            else:
                media = self._recording(key, row, group, questions)
            if not media.is_delete:
                made.append((media, row))
        # After all recordings: a note can point at another one of them
        for media, row in made:
            notes = self._object(row.get("annotations") or {})
            self._notes(
                {k: n for k, n in notes.items() if _uuid(k) not in erased}, media
            )
        self.beside = Beside(
            self.bundle,
            group,
            self.person,
            lambda key: self._made(key, group),
            self._stored,
        ).bring(self._beside("things", erased), self._beside("to_do", erased))
        if self.recordings or self.beside:
            write_down(self.person, group, Did.ADDED, Kind.COLLECTION, group.name)
        tag_many(self._tags)

    def notes_onto(self, media: MediaStore) -> None:
        archive = self._object(self.bundle.data.get("archive"))
        if "annotation" not in archive:
            raise BadBundleError("the bundle holds recordings, not a note")
        self._notes(self._object(archive["annotation"]), media)
        tag_many(self._tags)

    # ── parts ────────────────────────────────────────────────────────────────

    def _made(self, key: object, group: Group) -> MediaStore | None:
        return self._here(self._new_uuid.get(str(key), str(key)), group)

    def _beside(self, name: str, erased: set[UUID]) -> dict[UUID, Row]:
        """An export of one recording, or an old one, has none."""
        rows = self._object(self.bundle.data.get(name) or {})
        known = {_uuid(key): self._object(row) for key, row in rows.items()}
        return {key: row for key, row in known.items() if key and key not in erased}

    @staticmethod
    def _here(key: str, group: Group) -> MediaStore | None:
        """The same recording in this collection, also when it is in the bin."""
        name = _uuid(key)
        same = Q(uuid=name) | Q(origin=name)
        found = MediaStore.objects.filter(same, group=group) if name else None
        return found.first() if found else None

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
        spot = read_spot(row.get("map_x"), row.get("map_y"))
        kind = mimetypes.guess_type(file_name)[0] or row.get("media_type") or ""
        media = MediaStore(
            origin=_uuid(key),
            name=name[:300],
            description=str(row.get("description") or ""),
            speaker=str(row.get("speaker") or "").strip()[:200],
            language=str(row.get("language") or "").strip()[:80],
            happened=when if is_when(when) else "",
            place=str(row.get("place") or "")[:120],
            map_x=spot[0] if spot else None,
            map_y=spot[1] if spot else None,
            licence=_licence(row.get("licence")),
            warning=str(row.get("warning") or "")[:300],
            opens_on=_day(row.get("opens_on")),
            chapters=read_chapters(row.get("chapters")) or [],
            turns=read_turns(row.get("turns")) or [],
            is_public=bool(row.get("is_public", True)) and not row.get("opens_on"),
            group=group,
            created_by=self.person,
            extra_group_response=_answers(row.get("answers"), questions),
            orig_name=file_name[:300],
            file_extension=str(kind)[:50],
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
        self._stored.save(media)
        words = read_rows(row.get("words"))
        if words:
            set_words(media, words)
        self._tag(media, row)
        self._new_uuid[key] = str(media.uuid)
        self.recordings.append(media)
        if media.origin:
            # Notes that came before it and point at it
            waiting = Annotation.objects.filter(
                group=group, media_ref_uuid=media.origin
            )
            waiting.update(media_ref_uuid=media.uuid)
        return media

    def _notes(self, rows: Row, media: MediaStore) -> None:
        waiting = {key: self._object(row) for key, row in rows.items()}
        made = {
            str(n.world_id): n
            for n in Annotation.objects.filter(media_reference_id=str(media.uuid))
        }
        for key in waiting.keys() & made.keys():
            self._mend_link(made[key], waiting[key])
        waiting = {key: row for key, row in waiting.items() if key not in made}
        # Parents first. A reply whose parent is not here becomes a plain note:
        # its number could be a note in a collection of somebody else.
        while waiting:
            ready = [k for k, r in waiting.items() if r.get("reply_to") not in waiting]
            for key in ready or list(waiting):
                row = waiting.pop(key)
                parent = made.get(str(row.get("reply_to")))
                made[key] = self._note(key, row, media, parent)

    def _note(
        self, key: str, row: Row, media: MediaStore, parent: Annotation | None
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
                "said_again": row.get("said_again") or "",
                "said_in": str(row.get("said_in") or "")[:80],
                "media_target": row.get("media_target") or "",
                "media_reference_id": str(media.uuid),
                "reply_to": parent.pk if parent else None,
            }
        )
        if not form.is_valid():
            raise BadBundleError(f"note: {form.errors}")
        note: Annotation = form.save(
            group=media.group,
            created_by=self.person,
            origin=_uuid(key),
            media_ref_uuid=self._pointed_at(row.get("media_ref_uuid"), media.group),
        )
        files = [field for field in NOTE_FILES if row.get(field)]
        for field in files:
            setattr(note, field, self.bundle.open(str(row[field])))
        if files:
            self._stored.save(note)
        self._tag(note, row)
        self.notes.append(note)
        return note

    def _pointed_at(self, old: object, group: Group | None) -> UUID | None:
        """The recording a note points at: the copy here, or else as it was told.

        That one can still come, see _recording. The page asks for it with the
        rights of the reader, so a link to it shows nothing that is private.
        """
        if not old:
            return None
        name = _uuid(old)
        if not name:
            raise BadBundleError("media_ref_uuid")
        here = self._made(old, group) if group else None
        return here.uuid if here else name

    def _mend_link(self, note: Annotation, row: Row) -> None:
        """An earlier version lost the link of a note that came alone."""
        kind = Annotation.AnnotationType.MEDIA_REF
        if note.annotation_type == kind and not note.media_ref_uuid:
            link = self._pointed_at(row.get("media_ref_uuid"), note.group)
            Annotation.objects.filter(pk=note.pk).update(media_ref_uuid=link)

    def _tag(self, item: MediaStore | Annotation, row: Row) -> None:
        """Only remember them: a tag in use is locked until the import ends.

        One that is too long is cut, as a name is: it must not stop the rest.
        """
        names = str(row.get("tags") or "").split(",")
        # Small letters first: that can make a name longer
        self._tags.append((item, [name.strip().lower()[:100] for name in names]))


def erased_in(group: Group) -> set[UUID]:
    found = Erased.objects.filter(collection=group.origin)
    return set(found.values_list("item", flat=True))


def _uuid(value: object) -> UUID | None:
    try:
        return UUID(str(value))
    except ValueError:
        return None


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
