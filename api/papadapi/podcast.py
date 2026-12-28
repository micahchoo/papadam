"""A public collection as a feed for podcast apps."""

from __future__ import annotations

import re
from email.utils import format_datetime
from typing import TYPE_CHECKING
from xml.etree.ElementTree import (
    Element,
    SubElement,
    register_namespace,
    tostring,
)

from django.conf import settings
from django.db.models import Q
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect
from django.views.decorators.http import require_safe

from papadapi.common.functions import plain
from papadapi.common.models import Group
from papadapi.sharing import public_recordings

if TYPE_CHECKING:
    from uuid import UUID

    from django.db.models import QuerySet
    from django.http import HttpRequest

    from papadapi.archive.models import MediaStore

MOST = 300
_ITUNES = "http://www.itunes.com/dtds/podcast-1.0.dtd"
_ATOM = "http://www.w3.org/2005/Atom"
register_namespace("itunes", _ITUNES)
register_namespace("atom", _ATOM)
# XML has no way to write these at all
_FORBIDDEN = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\ufffe\uffff]")


def _episodes() -> QuerySet[MediaStore]:
    plays = Q(file_extension__startswith="audio/") | Q(
        file_extension__startswith="video/"
    )
    return public_recordings().filter(plays).exclude(upload__in=["", None])


def _add(parent: Element, name: str, text: str = "", **more: str) -> Element:
    made = SubElement(parent, name, more)
    made.text = _FORBIDDEN.sub("", text) or None
    return made


@require_safe
def podcast_feed(request: HttpRequest, group_id: int) -> HttpResponse:
    group = get_object_or_404(Group, pk=group_id, is_public=True, is_active=True)
    site = settings.PUBLIC_APP_URL.rstrip("/")
    rss = Element("rss", {"version": "2.0"})
    channel = SubElement(rss, "channel")
    _add(channel, "title", group.name)
    _add(channel, "link", f"{site}/groups/{group.pk}")
    _add(channel, "description", plain(group.description) or group.name)
    _add(channel, f"{{{_ITUNES}}}author", group.name)
    _add(channel, f"{{{_ITUNES}}}image", href=f"{site}/icon-512.png")
    _add(
        channel,
        f"{{{_ATOM}}}link",
        href=f"{site}/api/v1/group/{group.pk}/podcast.xml",
        rel="self",
        type="application/rss+xml",
    )
    for media in _episodes().filter(group=group).order_by("-created_at")[:MOST]:
        item = SubElement(channel, "item")
        page = f"{site}/groups/{group.pk}/media/{media.uuid}"
        warning = f"⚠ {media.warning}\n\n" if media.warning else ""
        _add(item, "title", media.name)
        _add(item, "link", page)
        _add(item, "description", warning + plain(media.description))
        _add(item, "guid", str(media.uuid), isPermaLink="false")
        _add(item, "pubDate", format_datetime(media.created_at))
        if media.speaker:
            _add(item, f"{{{_ITUNES}}}author", media.speaker)
        if media.warning:
            _add(item, f"{{{_ITUNES}}}explicit", "true")
        # The link of a file lives for some hours only, and an app keeps this one
        _add(
            item,
            "enclosure",
            url=f"{site}/api/v1/podcast/{media.uuid}/",
            length=str(media.orig_size),
            type=media.file_extension,
        )
    body = tostring(rss, encoding="utf-8", xml_declaration=True)
    return HttpResponse(body, content_type="application/rss+xml; charset=utf-8")


@require_safe
def podcast_file(request: HttpRequest, uuid: UUID) -> HttpResponse:
    return redirect(get_object_or_404(_episodes(), uuid=uuid).upload.url)
