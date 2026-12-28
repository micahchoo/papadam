"""The page behind a shared link to something public.

WhatsApp and other chats show a card with a name and a picture. They read it
from the HTML and run no script, so the app itself cannot give it. This page
holds the card, and sends a person on to the item. It asks for no login, so it
knows only what every visitor may see.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, NamedTuple

from django.conf import settings
from django.contrib.auth.models import AnonymousUser
from django.core.files.storage import default_storage
from django.http import Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect
from django.utils.html import format_html
from django.utils.text import Truncator
from django.views.decorators.http import require_safe

from papadapi.annotate.models import Annotation
from papadapi.annotate.permissions import to_uuid
from papadapi.archive.models import MediaStore
from papadapi.common.functions import plain
from papadapi.common.permissions import visible_items
from papadapi.common.photos import small_photo
from papadapi.exhibit.models import Exhibit

if TYPE_CHECKING:
    from collections.abc import Iterator
    from uuid import UUID

    from django.db.models import QuerySet
    from django.http import HttpRequest

_PICTURES = (".png", ".jpg", ".jpeg", ".webp", ".gif")

_PAGE = """<!doctype html>
<html>
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{name}</title>
<meta property="og:type" content="website">
<meta property="og:title" content="{name}">
<meta property="og:description" content="{text}">
<meta property="og:url" content="{url}">
<meta property="og:image" content="{image}">
<meta http-equiv="refresh" content="0; url={url}">
</head>
<body><a href="{url}">{name}</a></body>
</html>
"""


class _Item(NamedTuple):
    name: str
    text: str
    path: str
    recordings: list[str]
    notes: list[str]


def public_recordings() -> QuerySet[MediaStore]:
    return MediaStore.objects.filter(visible_items(AnonymousUser()), is_delete=False)


def open_file_address(media: MediaStore) -> str:
    """For others who keep it: the link of a file itself lives for some hours only."""
    return f"{settings.PUBLIC_APP_URL.rstrip('/')}/api/v1/open-file/{media.uuid}/"


@require_safe
def open_file(request: HttpRequest, uuid: UUID) -> HttpResponse:
    files = public_recordings().exclude(upload__in=["", None])
    return redirect(get_object_or_404(files, uuid=uuid).upload.url)


def _find(kind: str, uuid: UUID) -> _Item:
    if kind == "media":
        media = get_object_or_404(public_recordings(), uuid=uuid)
        path = f"/groups/{media.group_id}/media/{uuid}"
        return _Item(media.name, media.description, path, [str(uuid)], [])
    if kind == "exhibit":
        exhibit = get_object_or_404(Exhibit, uuid=uuid, is_public=True)
        blocks = list(exhibit.blocks.order_by("order"))
        return _Item(
            exhibit.title,
            exhibit.description,
            f"/exhibits/{uuid}",
            [str(b.media_uuid) for b in blocks if b.media_uuid],
            [str(b.annotation_uuid) for b in blocks if b.annotation_uuid],
        )
    raise Http404


def _pictures(item: _Item) -> Iterator[str]:
    """Stored pictures that every visitor may see: covers first, then those of notes."""
    recordings = public_recordings()
    own = recordings.filter(uuid__in=item.recordings)
    for cover, name in own.values_list("cover", "upload"):
        if cover:
            yield cover
        elif name and name.lower().endswith(_PICTURES):
            yield name
    notes = Annotation.objects.filter(
        visible_items(AnonymousUser()), is_delete=False
    ).exclude(annotation_image__in=["", None])
    for note in (
        *notes.filter(uuid__in=item.notes),
        *notes.filter(media_reference_id__in=item.recordings).order_by("id"),
    ):
        name = note.annotation_image.name
        on = to_uuid(note.media_reference_id)
        if name and on and recordings.filter(uuid=on).exists():
            yield name


def _moment(seconds: str) -> str:
    """The part of a link that opens a recording at this second."""
    known = seconds.isascii() and seconds.isdigit() and len(seconds) <= 6
    return f"?t={seconds}" if known else ""


@require_safe
def share_page(request: HttpRequest, kind: str, uuid: UUID) -> HttpResponse:
    item = _find(kind, uuid)
    site = settings.PUBLIC_APP_URL.rstrip("/")
    image = (
        f"{site}/api/v1/share/{kind}/{uuid}/picture/"
        if next(_pictures(item), None)
        else f"{site}/icon-512.png"
    )
    return HttpResponse(
        format_html(
            _PAGE,
            name=item.name,
            text=Truncator(plain(item.text)).chars(200),
            url=site + item.path + _moment(request.GET.get("t", "")),
            image=image,
        )
    )


@require_safe
def share_picture(request: HttpRequest, kind: str, uuid: UUID) -> HttpResponse:
    name = next(_pictures(_find(kind, uuid)), None)
    if name is None:
        raise Http404
    with default_storage.open(name) as stored:
        picture = small_photo(stored)
    if picture is None:
        raise Http404
    return HttpResponse(
        picture,
        content_type="image/jpeg",
        headers={"Cache-Control": "public, max-age=3600"},
    )
