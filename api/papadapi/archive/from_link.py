"""A recording from an address on the internet.

The server fetches what a person names, so it must never reach what only the
server can reach: the database, the storage, the router. Each address, also
each one that a redirect names, is looked up here, must be a public one, and
the connection goes to exactly that number.
"""

from __future__ import annotations

import http.client
import ipaddress
import mimetypes
import os
import re
import socket
import ssl
import tempfile
import time
from contextlib import contextmanager
from typing import IO, TYPE_CHECKING, cast
from urllib.parse import quote, unquote, urljoin, urlsplit
from uuid import UUID, uuid4

import structlog
from django.core.files import File
from django.shortcuts import get_object_or_404
from rest_framework import serializers, status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from papadapi.archive.conversion import start_conversion
from papadapi.archive.models import MediaStore
from papadapi.common.activity import Did, Kind, write_down
from papadapi.common.models import Group
from papadapi.common.permissions import role_in
from papadapi.queue import enqueue
from papadapi.users.models import User

if TYPE_CHECKING:
    from collections.abc import Iterator

    from rest_framework.request import Request

log = structlog.get_logger(__name__)

LARGEST = 1024**3
_PATIENCE = 20
_WHOLE_PATIENCE = 45 * 60
_REDIRECTS = 5
_PORTS = {None, 80, 443, 8080, 8443}


class LinkError(Exception):
    """Why nothing can come from this address. The code is for the page."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


def public_number(host: str, port: int) -> str:
    """The number of a host on the open internet; refuses all others."""
    try:
        found = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    except (OSError, UnicodeError) as exc:
        raise LinkError("unreachable") from exc
    numbers = [str(entry[4][0]) for entry in found]
    for number in numbers:
        address = ipaddress.ip_address(number.split("%")[0])
        # An old number inside a new one: judge the old one
        if isinstance(address, ipaddress.IPv6Address):
            address = address.ipv4_mapped or address.sixtofour or address
        if not address.is_global or address.is_multicast:
            raise LinkError("not_public")
    return numbers[0]


def _connect(
    host: str, port: int, *, secure: bool, inside: bool
) -> http.client.HTTPConnection:
    number = host if inside else public_number(host, port)
    connection = http.client.HTTPConnection(host, port, timeout=_PATIENCE)
    wire = socket.create_connection((number, port), timeout=_PATIENCE)
    if secure:
        wire = ssl.create_default_context().wrap_socket(wire, server_hostname=host)
    connection.sock = wire
    return connection


def _kind(answer: http.client.HTTPResponse, path: str) -> str:
    kind = (answer.getheader("Content-Type") or "").split(";")[0].strip().lower()
    if kind in ("", "application/octet-stream", "binary/octet-stream"):
        kind = mimetypes.guess_type(path)[0] or ""
    if kind == "application/ogg":
        kind = "audio/ogg"
    # A drawing (SVG) can hold a program
    if not re.fullmatch(r"(audio|video|image)/[\w.+-]+", kind) or "svg" in kind:
        raise LinkError("no_recording")
    return kind


def connected(
    url: str, *, inside: bool = False
) -> tuple[http.client.HTTPConnection, str]:
    """A connection to the host of *url*, and the path for the question.

    *inside* lets an address of the own network through. Only a setting of the
    server may say so, never a person.
    """
    try:
        parts = urlsplit(url)
        port = parts.port
    except ValueError as exc:
        raise LinkError("no_address") from exc
    secure = parts.scheme == "https"
    if parts.scheme not in ("http", "https") or not parts.hostname:
        raise LinkError("no_address")
    if parts.username or (port not in _PORTS and not inside):
        raise LinkError("not_public")
    connection = _connect(
        parts.hostname,
        port or (443 if secure else 80),
        secure=secure,
        inside=inside,
    )
    path = quote(parts.path or "/", safe="/%:@!$&'()*+,;=~-._")
    query = quote(parts.query, safe="/%:@!$&'()*+,;=~-._?")
    return connection, f"{path}?{query}" if query else path


@contextmanager
def opened(url: str) -> Iterator[tuple[http.client.HTTPResponse, str, str]]:
    """The answer of the address, its kind and the name of the file."""
    for _ in range(_REDIRECTS + 1):
        connection = None
        try:
            connection, path = connected(url)
            connection.request(
                "GET",
                path,
                headers={"User-Agent": "papadam", "Accept-Encoding": "identity"},
            )
            answer = connection.getresponse()
            if answer.status in (301, 302, 303, 307, 308):
                url = urljoin(url, answer.getheader("Location") or "")
                continue
            if answer.status != 200:
                raise LinkError("unreachable")
            if int(answer.getheader("Content-Length") or 0) > LARGEST:
                raise LinkError("too_large")
            file = urlsplit(url).path
            name = os.path.basename(unquote(file)) or "recording"
            yield answer, _kind(answer, file), name[-200:]
            return
        except (OSError, http.client.HTTPException, ValueError) as exc:
            raise LinkError("unreachable") from exc
        finally:
            if connection:
                connection.close()
    raise LinkError("unreachable")


def _copy(answer: http.client.HTTPResponse, target: IO[bytes]) -> int:
    size, began = 0, time.monotonic()
    while part := answer.read(256 * 1024):
        size += len(part)
        # The header can be absent or wrong
        if size > LARGEST or time.monotonic() - began > _WHOLE_PATIENCE:
            raise LinkError("too_large")
        target.write(part)
    said = answer.getheader("Content-Length")
    if not size or (said and int(said) != size):
        raise LinkError("unreachable")
    return size


class LinkForm(serializers.Serializer):
    url = serializers.CharField(max_length=2_000)
    group = serializers.IntegerField()
    name = serializers.CharField(max_length=300, allow_blank=True, default="")


class FromLinkView(APIView):
    """Looks at the address at once, so that the person hears of a mistake now."""

    permission_classes = [IsAuthenticated]

    def post(self, request: Request) -> Response:
        form = LinkForm(data=request.data)
        form.is_valid(raise_exception=True)
        group = get_object_or_404(Group, pk=form.validated_data["group"])
        if not _may_add(cast("User", request.user), group):
            self.permission_denied(request)
        url = form.validated_data["url"].strip()
        try:
            with opened(url) as (_, _, file_name):
                pass
        except LinkError as error:
            return Response(
                {"code": error.code}, status=status.HTTP_422_UNPROCESSABLE_ENTITY
            )
        name = form.validated_data["name"].strip() or os.path.splitext(file_name)[0]
        new = str(uuid4())
        job = enqueue(
            "fetch_link_task", new, request.user.pk, group.pk, name[:300], url
        )
        return Response({"job_id": job, "uuid": new}, status=status.HTTP_202_ACCEPTED)


def _may_add(person: User, group: Group) -> bool:
    return group.is_active and role_in(person, group) in ("contributor", "keeper")


def fetch_link(
    new: str, person_id: UUID, group_id: int, name: str, url: str
) -> int:
    person = User.objects.get(pk=person_id)
    group = Group.objects.get(pk=group_id)
    # It can wait behind other work, and things change meanwhile
    if not _may_add(person, group):
        raise LinkError("not_allowed")
    with opened(url) as (answer, kind, file_name), tempfile.TemporaryFile() as held:
        size = _copy(answer, held)
        held.seek(0)
        media = MediaStore(
            uuid=UUID(new),
            name=name,
            # Where it comes from matters as much as who recorded it
            description=url,
            group=group,
            created_by=person,
            orig_name=file_name,
            orig_size=size,
            file_extension=kind,
        )
        media.upload = File(held, name=file_name)
        media.save()
    start_conversion(media)
    write_down(person, group, Did.ADDED, Kind.RECORDING, media.name, media.uuid)
    return media.pk
