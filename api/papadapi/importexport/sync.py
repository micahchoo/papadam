"""Two archives exchange the new items of one collection.

One of them opens a door: a keeper gets a code and enters it in the other
archive. That one calls, each hour or when a person asks, so it can stand in a
village behind any router. It fetches what it does not have, and sends what the
other does not have. Each recording travels alone in a bundle (bundle.py), so
that a weak line continues where it broke.

Only new recordings and new notes travel. A change of a name stays where it was
made, and so does the bin; what was erased in one of the two does not come back
to it.
"""

from __future__ import annotations

import hashlib
import json
import secrets
from tempfile import TemporaryFile
from typing import IO, TYPE_CHECKING, Any, cast
from uuid import UUID

import structlog
from django.conf import settings
from django.db import transaction
from django.db.models import F
from django.http import FileResponse
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import serializers, status
from rest_framework.exceptions import PermissionDenied
from rest_framework.parsers import BaseParser
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from papadapi.annotate.models import Annotation
from papadapi.archive.from_link import LinkError, connected
from papadapi.archive.models import MediaStore
from papadapi.common.body import FieldsParser, fields_of
from papadapi.common.long_work import in_thread
from papadapi.common.models import Group
from papadapi.common.permissions import user_can_manage
from papadapi.importexport.bundle import (
    BadBundleError,
    BundleReader,
    BundleWriter,
    describe_notes,
    describe_recording,
    notes_of,
)
from papadapi.importexport.importing import Importer, erased_in
from papadapi.importexport.models import SyncDoor, SyncPartner
from papadapi.importexport.tasks import convert
from papadapi.queue import enqueue

if TYPE_CHECKING:
    import http.client
    from collections.abc import Iterator
    from contextlib import AbstractContextManager

    from rest_framework.request import Request

    from papadapi.users.models import User

log = structlog.get_logger(__name__)

PATH = "/api/v1/sync/"
_TAR = "application/x-tar"
# The other side copies whole files before it answers
_PATIENCE = 15 * 60
_LARGEST_LIST = 64 * 1024 * 1024

# {recording: [its notes]}
Items = dict[str, list[str]]


# ── What both sides do ────────────────────────────────────────────────────────


def what_is_here(group: Group) -> dict[str, Any]:
    """``items`` can travel. ``known`` is also what is in the bin or was erased.

    ``linked`` are notes that point at another recording, and ``unlinked`` those
    that should: an earlier version lost the link on the way.
    """
    recordings = MediaStore.objects.filter(group=group)
    notes = Annotation.objects.filter(group=group)
    # Each hour, and for all of them: only the columns that are read here
    can_travel = recordings.filter(is_delete=False).only("uuid", "origin", "upload")
    given: dict[str, tuple[str, list[str]]] = {
        str(m.uuid): (str(m.world_id), [])
        for m in can_travel.order_by("pk")
        if m.upload
    }
    shown = notes.filter(is_delete=False).only(
        "uuid", "origin", "media_reference_id", "annotation_type", "media_ref_uuid"
    )
    linked, unlinked = [], []
    for note in shown.order_by("pk"):
        if note.media_reference_id in given:
            given[note.media_reference_id][1].append(str(note.world_id))
        if note.annotation_type == Annotation.AnnotationType.MEDIA_REF:
            if not note.media_ref_uuid:
                unlinked.append(str(note.world_id))
            elif str(note.media_ref_uuid) in given:
                linked.append(str(note.world_id))
    known = {str(item) for item in erased_in(group)}
    for found in (recordings, notes):
        known |= {str(o or u) for o, u in found.values_list("origin", "uuid")}
    return {
        "items": dict(given.values()),
        "known": sorted(known),
        "linked": linked,
        "unlinked": unlinked,
    }


def missing(giver: dict[str, Any], taker: dict[str, Any]) -> Iterator[dict[str, Any]]:
    """What *taker* lacks, one recording at a time."""
    lost_links = set(taker["unlinked"]) & set(giver["linked"])
    known, here = set(taker["known"]) - lost_links, taker["items"]
    for recording, notes in giver["items"].items():
        if recording not in known:
            yield {"recording": recording, "notes": None}
        elif recording in here and (new := [n for n in notes if n not in known]):
            yield {"recording": recording, "notes": new}


def _pack(group: Group, person: User, ask: dict[str, Any], file: IO[bytes]) -> None:
    """One recording; with ``notes``, only those and not the recording again."""
    try:
        name = UUID(str(ask["recording"]))
        chosen = ask["notes"] and {UUID(str(n)) for n in ask["notes"]}
    except (KeyError, TypeError, ValueError) as exc:
        raise BadBundleError("a wrong question") from exc
    media = next(
        (
            m
            for field in ("uuid", "origin")
            for m in MediaStore.objects.filter(
                group=group, is_delete=False, **{field: name}
            )
        ),
        None,
    )
    if not media or not media.upload:
        raise BadBundleError("it is not here any more")
    bundle = BundleWriter(file)
    if chosen:
        notes = [n for n in notes_of(media) if n.world_id in chosen]
        row: dict[str, Any] = {"annotations": describe_notes(notes, bundle)}
    else:
        row = describe_recording(media, bundle, person)
    bundle.close({"archive": {str(media.world_id): row}})
    file.seek(0)


def pack(group: Group, person: User, ask: dict[str, Any], file: IO[bytes]) -> None:
    try:
        _pack(group, person, ask, file)
    except BadBundleError:
        raise
    except Exception as exc:  # each kind of storage has its own errors
        log.exception("sync_not_packed", group=group.pk)
        raise BadBundleError("its file is missing") from exc


def unpack(group: Group, person: User, file: IO[bytes]) -> int:
    """How many recordings and notes are new."""
    with Importer.all_or_nothing(BundleReader(file), person) as importer:
        importer.recordings_into(group, forget=False)
        transaction.on_commit(lambda: convert(importer))
    return len(importer.recordings) + len(importer.notes)


# ── The side with the door ────────────────────────────────────────────────────


def _hash(secret: str) -> str:
    return hashlib.sha256(secret.encode()).hexdigest()


class _TarParser(BaseParser):
    media_type = _TAR

    def parse(self, stream: Any, *args: Any, **kwargs: Any) -> Any:
        return stream


class SyncDoorView(APIView):
    """For the other archive. It shows the secret, and nobody logs in."""

    authentication_classes: list[Any] = []
    permission_classes = [AllowAny]
    parser_classes = [FieldsParser, _TarParser]

    def _door(self, request: Request) -> SyncDoor:
        kind, _, secret = request.headers.get("Authorization", "").partition(" ")
        door = SyncDoor.objects.filter(secret_hash=_hash(secret)).first()
        if kind != "Sync" or not door or not may_sync(door):
            raise PermissionDenied("This door is closed.")
        SyncDoor.objects.filter(pk=door.pk).update(used_at=timezone.now())
        return door

    def get(self, request: Request) -> Response:
        door = self._door(request)
        return Response({"name": door.group.name, **what_is_here(door.group)})

    def post(self, request: Request) -> FileResponse:
        """Give one recording."""
        door = self._door(request)
        file = TemporaryFile()  # noqa: SIM115 - the answer closes it
        try:
            ask = fields_of(request) if isinstance(request.data, dict) else {}
            pack(door.group, door.created_by, ask, file)
        except BadBundleError as exc:
            file.close()
            raise serializers.ValidationError({"detail": str(exc)}) from exc
        return FileResponse(file, content_type=_TAR)

    def put(self, request: Request) -> Response:
        """Take one recording."""
        door = self._door(request)
        with TemporaryFile() as file:
            sent = fields_of(request)
            if isinstance(sent, dict):  # JSON, and not a bundle
                raise serializers.ValidationError({"detail": "A bundle is needed."})
            while part := sent.read(1 << 20):
                file.write(part)
            file.seek(0)
            try:
                new = unpack(door.group, door.created_by, file)
            except BadBundleError as exc:
                raise serializers.ValidationError({"detail": str(exc)}) from exc
        return Response({"new": new})


def may_sync(side: SyncDoor | SyncPartner) -> bool:
    return (
        side.group.is_active
        and side.created_by.is_active
        and user_can_manage(side.created_by, side.group)
    )


# ── The side that calls ───────────────────────────────────────────────────────


class _RefusedError(Exception):
    """The other side does not want this one item."""


class _Caller:
    def __init__(self, partner: SyncPartner) -> None:
        self._url = partner.address + PATH
        self._head = {
            "Authorization": f"Sync {partner.secret}",
            "User-Agent": "papadam",
            "Accept-Encoding": "identity",
        }

    def ask(
        self, how: str, body: IO[bytes] | bytes | None = None, kind: str = ""
    ) -> AbstractContextManager[http.client.HTTPResponse]:
        # A redirect is not followed: it would carry the secret to another host
        connection, path = connected(self._url, inside=settings.SYNC_INSIDE)
        if connection.sock:
            connection.sock.settimeout(_PATIENCE)
        head = {**self._head, **({"Content-Type": kind} if kind else {})}
        if body is not None and not isinstance(body, bytes):
            head["Content-Length"] = str(body.seek(0, 2))
            body.seek(0)
        try:
            connection.request(how, path, body=body, headers=head)
            answer = connection.getresponse()
        except BaseException:
            connection.close()
            raise
        if answer.status in (400, 413, 500):  # 502 and so on: nobody is there
            connection.close()
            raise _RefusedError
        if answer.status != 200:
            connection.close()
            away = "unreachable" if answer.status > 500 else "no_archive"
            raise LinkError("refused" if answer.status == 403 else away)
        return _Answer(answer, connection)


class _Answer:
    def __init__(
        self, answer: http.client.HTTPResponse, connection: http.client.HTTPConnection
    ) -> None:
        self._answer, self._connection = answer, connection

    def __enter__(self) -> http.client.HTTPResponse:
        return self._answer

    def __exit__(self, *_: object) -> None:
        self._connection.close()


def _theirs(caller: _Caller) -> dict[str, Any]:
    with caller.ask("GET") as answer:
        try:
            said = json.loads(answer.read(_LARGEST_LIST))
            items = {str(k): [str(n) for n in v] for k, v in said["items"].items()}
            # An archive with an earlier version does not say the last two
            lists = {
                name: [str(k) for k in said.get(name, [])]
                for name in ("linked", "unlinked")
            }
            return {"items": items, "known": [str(k) for k in said["known"]], **lists}
        except (ValueError, KeyError, TypeError, AttributeError) as exc:
            raise LinkError("no_archive") from exc


def _fetch(caller: _Caller, partner: SyncPartner, ask: dict[str, Any]) -> int:
    question = json.dumps(ask).encode()
    with (
        caller.ask("POST", question, "application/json") as answer,
        TemporaryFile() as file,
    ):
        while part := answer.read(1 << 20):
            file.write(part)
        if answer.length:  # the line broke before the end
            raise LinkError("unreachable")
        file.seek(0)
        return unpack(partner.group, partner.created_by, file)


def _send(caller: _Caller, partner: SyncPartner, ask: dict[str, Any]) -> int:
    with TemporaryFile() as file:
        pack(partner.group, partner.created_by, ask, file)
        with caller.ask("PUT", file, _TAR) as answer:
            answer.read()
    return 1


def sync(partner: SyncPartner) -> None:
    """Both ways. What arrived before a break stays."""
    count = {"received": 0, "sent": 0, "skipped": 0}
    problem = ""
    try:
        if not may_sync(partner):
            raise LinkError("not_allowed")
        caller = _Caller(partner)
        theirs, ours = _theirs(caller), what_is_here(partner.group)
        for work, name, items in (
            (_fetch, "received", missing(theirs, ours)),
            (_send, "sent", missing(ours, theirs)),
        ):
            for ask in items:
                try:
                    count[name] += work(caller, partner, ask)
                except (_RefusedError, BadBundleError) as exc:
                    # One bad recording must not hold up all that come after it
                    count["skipped"] += 1
                    log.warning("sync_skipped", item=ask["recording"], why=str(exc))
    except LinkError as error:
        problem = error.code
    except (OSError, ValueError) as error:  # also what http.client says
        log.info("sync_broke", partner=partner.pk, why=str(error))
        problem = "unreachable"
    except Exception:
        log.exception("sync_failed", partner=partner.pk)
        problem = "failed"
    now = timezone.now()
    SyncPartner.objects.filter(pk=partner.pk).update(
        tried_at=now,
        problem=problem,
        received=F("received") + count["received"],
        sent=F("sent") + count["sent"],
        skipped=count["skipped"],
        **({} if problem else {"worked_at": now}),
    )


def _sync_one(partner_id: int) -> None:
    partner = SyncPartner.objects.filter(pk=partner_id).first()
    if partner:
        sync(partner)


def _sync_all() -> int:
    partners = list(SyncPartner.objects.filter(group__is_active=True))
    for partner in partners:
        sync(partner)
    return len(partners)


# In a thread, because a slow line would block the other jobs
async def sync_task(ctx: dict, partner_id: int) -> None:
    await in_thread(_sync_one, partner_id)


async def sync_hourly(ctx: dict) -> int:
    return await in_thread(_sync_all)


# ── For the keeper ────────────────────────────────────────────────────────────


class CodeForm(serializers.Serializer):
    code = serializers.CharField(max_length=400)

    def validate_code(self, code: str) -> dict[str, str]:
        address, _, secret = code.strip().partition("#")
        address = address.removesuffix("/").removesuffix("/sync")
        if not address.startswith(("http://", "https://")) or len(secret) < 20:
            raise serializers.ValidationError("This is not a code from an archive.")
        return {"address": address[:300], "secret": secret[:100]}


class GroupSyncView(APIView):
    """GET says how it stands. The parts: door, partner, now."""

    permission_classes = [IsAuthenticated]

    def _group(self, request: Request, group_id: int) -> Group:
        group = get_object_or_404(Group, pk=group_id, is_active=True)
        if not user_can_manage(request.user, group):
            self.permission_denied(request)
        return group

    def _say(self, group: Group, code: str = "") -> Response:
        door = SyncDoor.objects.filter(group=group).first()
        partner = SyncPartner.objects.filter(group=group).first()
        shown = ("address", "tried_at", "worked_at", "problem", "received", "sent")
        return Response(
            {
                "code": code,
                "door": door and {"used_at": door.used_at},
                "partner": partner
                and {k: getattr(partner, k) for k in (*shown, "skipped")},
            }
        )

    def get(self, request: Request, group_id: int) -> Response:
        return self._say(self._group(request, group_id))


class GroupSyncDoorView(GroupSyncView):
    def post(self, request: Request, group_id: int) -> Response:
        """A new code. The old one stops: it may be in the wrong hands."""
        group = self._group(request, group_id)
        secret = secrets.token_urlsafe(32)
        me = cast("User", request.user)
        SyncDoor.objects.filter(group=group).delete()
        SyncDoor.objects.create(group=group, secret_hash=_hash(secret), created_by=me)
        return self._say(group, f"{settings.PUBLIC_APP_URL.rstrip('/')}/sync#{secret}")

    def delete(self, request: Request, group_id: int) -> Response:
        group = self._group(request, group_id)
        SyncDoor.objects.filter(group=group).delete()
        return self._say(group)


class GroupSyncPartnerView(GroupSyncView):
    def put(self, request: Request, group_id: int) -> Response:
        group = self._group(request, group_id)
        form = CodeForm(data=request.data)
        form.is_valid(raise_exception=True)
        SyncPartner.objects.filter(group=group).delete()
        partner = SyncPartner.objects.create(
            group=group,
            created_by=cast("User", request.user),
            **form.validated_data["code"],
        )
        try:
            _theirs(_Caller(partner))  # hear of a mistake now, not in an hour
        except (LinkError, _RefusedError, OSError, ValueError) as error:
            partner.delete()
            code = error.code if isinstance(error, LinkError) else "unreachable"
            return Response(
                {"code": code}, status=status.HTTP_422_UNPROCESSABLE_ENTITY
            )
        enqueue("sync_task", partner.pk)
        return self._say(group)

    def post(self, request: Request, group_id: int) -> Response:
        """Now, and not at the next hour."""
        group = self._group(request, group_id)
        partner = get_object_or_404(SyncPartner, group=group)
        return Response({"job_id": enqueue("sync_task", partner.pk)})

    def delete(self, request: Request, group_id: int) -> Response:
        group = self._group(request, group_id)
        SyncPartner.objects.filter(group=group).delete()
        return self._say(group)
