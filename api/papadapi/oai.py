"""OAI-PMH 2.0: how libraries and museum programs collect what an archive has.

Omeka, DSpace, Europeana and others ask one address and get the recordings in
Dublin Core. They ask without a login, so they get what every visitor sees.
See https://www.openarchives.org/OAI/openarchivesprotocol.html
"""

from __future__ import annotations

import re
from datetime import UTC, date, datetime, time, timedelta
from email.utils import parseaddr
from typing import TYPE_CHECKING, Any
from urllib.parse import urlsplit
from uuid import UUID
from xml.etree.ElementTree import (
    Element,
    SubElement,
    register_namespace,
    tostring,
)

from django.conf import settings
from django.db.models import DateTimeField
from django.db.models.functions import Greatest, Trunc
from django.http import HttpResponse, QueryDict
from django.utils import timezone
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_http_methods

from papadapi.archive.models import MediaStore
from papadapi.common.functions import plain
from papadapi.sharing import open_file_address, public_recordings

if TYPE_CHECKING:
    from collections.abc import Iterator

    from django.db.models import QuerySet
    from django.http import HttpRequest

PAGE = 100
_OAI = "http://www.openarchives.org/OAI/2.0/"
_XSI = "http://www.w3.org/2001/XMLSchema-instance"
_OAI_DC = "http://www.openarchives.org/OAI/2.0/oai_dc/"
_DC = "http://purl.org/dc/elements/1.1/"
register_namespace("xsi", _XSI)
register_namespace("oai_dc", _OAI_DC)
register_namespace("dc", _DC)
_FORBIDDEN = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\ufffe\uffff]")

_TYPES = {"audio": "Sound", "video": "MovingImage", "image": "StillImage"}
_RIGHTS = {
    MediaStore.Licence.ASK: "Ask the community before you use it.",
    MediaStore.Licence.SHARE: "https://creativecommons.org/licenses/by-nc-nd/4.0/",
    MediaStore.Licence.USE: "https://creativecommons.org/licenses/by/4.0/",
    MediaStore.Licence.FREE: "https://creativecommons.org/publicdomain/zero/1.0/",
}
# What each question may and must say
_MAY = {
    "Identify": set(),
    "ListMetadataFormats": {"identifier"},
    "ListSets": {"resumptionToken"},
    "ListIdentifiers": {"from", "until", "set", "metadataPrefix", "resumptionToken"},
    "ListRecords": {"from", "until", "set", "metadataPrefix", "resumptionToken"},
    "GetRecord": {"identifier", "metadataPrefix"},
}


class _ProblemError(Exception):
    def __init__(self, code: str, words: str = "") -> None:
        super().__init__(words)
        self.code = code


# ── The question ──────────────────────────────────────────────────────────────


def _asked(query: QueryDict) -> dict[str, str]:
    verb = query.get("verb", "")
    if verb not in _MAY or len(query.getlist("verb")) != 1:
        raise _ProblemError("badVerb", "Unknown verb.")
    if set(query) - {"verb"} - _MAY[verb] or any(
        len(query.getlist(key)) != 1 for key in query
    ):
        raise _ProblemError("badArgument", "An argument is wrong or there twice.")
    return {key: str(query[key]) for key in query}


def _moment(text: str, *, end: bool = False) -> datetime:
    """A day or a second. A day as the end holds the whole day."""
    try:
        if re.fullmatch(r"\d{4}-\d\d-\d\d", text):
            whole = datetime.combine(date.fromisoformat(text), time(), UTC)
            return whole + timedelta(days=1, seconds=-1) if end else whole
        return datetime.strptime(text, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=UTC)
    except (ValueError, OverflowError) as exc:
        raise _ProblemError("badArgument", "A date is wrong.") from exc


def _host() -> str:
    return urlsplit(settings.PUBLIC_APP_URL).hostname or "localhost"


def _identifier(media: MediaStore) -> str:
    return f"oai:{_host()}:{media.uuid}"


# ── What there is ─────────────────────────────────────────────────────────────


def _recordings() -> QuerySet[Any]:
    # A recording also appears on the day when its collection opens
    changed = Trunc(
        Greatest("updated_at", "group__updated_at"),
        "second",
        output_field=DateTimeField(),
    )
    found = public_recordings().select_related("group").prefetch_related("tags")
    return found.annotate(changed=changed)


def _one(identifier: str) -> MediaStore:
    before, _, uuid = identifier.rpartition(":")
    try:
        found: MediaStore | None = _recordings().filter(uuid=UUID(uuid)).first()
    except ValueError:
        found = None
    if not found or before != f"oai:{_host()}":
        raise _ProblemError("idDoesNotExist", "It is not here, or not public.")
    return found


def _list(asked: dict[str, str]) -> tuple[list[MediaStore], str]:
    """One page, and the word with which to ask for the next one."""
    token = asked.get("resumptionToken")
    after = 0
    if token is not None:
        if len(asked) > 2:
            raise _ProblemError("badArgument", "resumptionToken stands alone.")
        parts = token.split("!")
        if len(parts) != 4 or not re.fullmatch(r"\d{1,18}", parts[0]):
            raise _ProblemError("badResumptionToken")
        after = int(parts[0])
        names = ("from", "until", "set")
        asked = {k: v for k, v in zip(names, parts[1:], strict=True) if v}
    else:
        _check_format(asked)
    found = _recordings()
    try:
        first = _moment(asked["from"]) if "from" in asked else None
        last = _moment(asked["until"], end=True) if "until" in asked else None
    except _ProblemError as exc:
        if token is not None:
            raise _ProblemError("badResumptionToken") from exc
        raise
    if first and last:
        if len(asked["from"]) != len(asked["until"]):
            raise _ProblemError("badArgument", "Both days, or both seconds.")
        if first > last:
            raise _ProblemError("badArgument", "from is later than until.")
    if first:
        found = found.filter(changed__gte=first)
    if last:
        found = found.filter(changed__lte=last)
    if "set" in asked:
        number = asked["set"].removeprefix("collection-")
        if not re.fullmatch(r"\d{1,9}", number):
            raise _ProblemError("noRecordsMatch")
        found = found.filter(group_id=int(number))
    # By number: a recording that changes in between does not push others out
    page = list(found.filter(pk__gt=after).order_by("pk")[: PAGE + 1])
    if not page:
        raise _ProblemError("noRecordsMatch", "Nothing fits.")
    more = ""
    if len(page) > PAGE:
        page = page[:PAGE]
        rest = [asked.get(k, "") for k in ("from", "until", "set")]
        more = "!".join([str(page[-1].pk), *rest])
    return page, more


def _check_format(asked: dict[str, str]) -> None:
    prefix = asked.get("metadataPrefix")
    if prefix is None:
        raise _ProblemError("badArgument", "metadataPrefix is missing.")
    if prefix != "oai_dc":
        raise _ProblemError("cannotDisseminateFormat", "Only oai_dc.")


# ── The answer ────────────────────────────────────────────────────────────────


def _add(parent: Element, name: str, text: str = "") -> Element:
    made = SubElement(parent, name)
    made.text = _FORBIDDEN.sub("", text) or None
    return made


def _repeat(question: Element, asked: dict[str, str]) -> None:
    for key, value in asked.items():
        question.set(key, _FORBIDDEN.sub("", value))


def _time(moment: datetime) -> str:
    return moment.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def _header(parent: Element, media: MediaStore) -> None:
    header = _add(parent, "header")
    _add(header, "identifier", _identifier(media))
    _add(header, "datestamp", _time(media.changed))  # type: ignore[attr-defined]
    _add(header, "setSpec", f"collection-{media.group.pk}")


def _dublin_core(media: MediaStore) -> Iterator[tuple[str, str]]:
    site = settings.PUBLIC_APP_URL.rstrip("/")
    yield "title", media.name
    yield "creator", media.speaker
    if media.warning:
        yield "description", f"Warning: {media.warning}"
    yield "description", plain(media.description)
    for tag in media.tags.all():
        yield "subject", tag.name
    yield "publisher", media.group.name
    yield "date", media.happened
    yield "language", media.language
    yield "coverage", media.place
    yield "type", _TYPES.get(media.file_extension.split("/")[0], "")
    yield "format", media.file_extension
    yield "identifier", f"{site}/groups/{media.group.pk}/media/{media.uuid}"
    if media.upload:
        yield "identifier", open_file_address(media)
    yield "rights", _RIGHTS.get(MediaStore.Licence(media.licence), "")


def _record(parent: Element, media: MediaStore) -> None:
    record = _add(parent, "record")
    _header(record, media)
    dc = SubElement(
        _add(record, "metadata"),
        f"{{{_OAI_DC}}}dc",
        {f"{{{_XSI}}}schemaLocation": f"{_OAI_DC} {_OAI_DC[:-1]}.xsd"},
    )
    for name, text in _dublin_core(media):
        if text:
            _add(dc, f"{{{_DC}}}{name}", text)


def _email() -> str:
    """The standard asks for one. Without a mail server it is only a name."""
    address = parseaddr(settings.DEFAULT_FROM_EMAIL)[1]
    return f"webmaster@{_host()}" if address.endswith("@localhost") else address


def _identify(out: Element, asked: dict[str, str]) -> None:
    oldest = _recordings().order_by("changed").first()
    first = oldest.changed if oldest else timezone.now()
    for name, text in (
        ("repositoryName", settings.SITE_NAME),
        ("baseURL", _address()),
        ("protocolVersion", "2.0"),
        ("adminEmail", _email()),
        ("earliestDatestamp", _time(first)),
        ("deletedRecord", "no"),
        ("granularity", "YYYY-MM-DDThh:mm:ssZ"),
    ):
        _add(out, name, text)


def _formats(out: Element, asked: dict[str, str]) -> None:
    if "identifier" in asked:
        _one(asked["identifier"])
    one = _add(out, "metadataFormat")
    _add(one, "metadataPrefix", "oai_dc")
    _add(one, "schema", f"{_OAI_DC[:-1]}.xsd")
    _add(one, "metadataNamespace", _OAI_DC)


def _sets(out: Element, asked: dict[str, str]) -> None:
    if "resumptionToken" in asked:
        raise _ProblemError("badResumptionToken")  # it gives all of them at once
    groups = public_recordings().order_by("group_id")
    for pk, name in groups.values_list("group_id", "group__name").distinct():
        one = _add(out, "set")
        _add(one, "setSpec", f"collection-{pk}")
        _add(one, "setName", name)


def _page(out: Element, asked: dict[str, str]) -> None:
    page, more = _list(asked)
    write = _record if asked["verb"] == "ListRecords" else _header
    for media in page:
        write(out, media)
    if more or "resumptionToken" in asked:
        _add(out, "resumptionToken", more)  # an empty one says: this was the last


def _get(out: Element, asked: dict[str, str]) -> None:
    _check_format(asked)
    if "identifier" not in asked:
        raise _ProblemError("badArgument", "identifier is missing.")
    _record(out, _one(asked["identifier"]))


_ANSWERS = {
    "Identify": _identify,
    "ListMetadataFormats": _formats,
    "ListSets": _sets,
    "ListIdentifiers": _page,
    "ListRecords": _page,
    "GetRecord": _get,
}


def _address() -> str:
    return f"{settings.PUBLIC_APP_URL.rstrip('/')}/api/v1/oai/"


@csrf_exempt  # changes nothing, and the standard lets programs ask with POST
@require_http_methods(["GET", "HEAD", "POST"])
def oai(request: HttpRequest) -> HttpResponse:
    root = Element(
        "OAI-PMH",
        {
            "xmlns": _OAI,
            f"{{{_XSI}}}schemaLocation": f"{_OAI} {_OAI}OAI-PMH.xsd",
        },
    )
    _add(root, "responseDate", _time(timezone.now()))
    question = _add(root, "request", _address())
    try:
        asked = _asked(request.POST if request.method == "POST" else request.GET)
        answer = Element(asked["verb"])
        _ANSWERS[asked["verb"]](answer, asked)
    except _ProblemError as problem:
        if problem.code not in ("badVerb", "badArgument"):
            _repeat(question, asked)
        _add(root, "error", str(problem)).set("code", problem.code)
    else:
        _repeat(question, asked)
        root.append(answer)
    body = tostring(root, encoding="utf-8", xml_declaration=True)
    return HttpResponse(body, content_type="text/xml; charset=utf-8")
