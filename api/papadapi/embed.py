"""A small player for other websites: one recording with its notes.

It is a page of its own and not the app: another site must not be able to frame
pages where a person is logged in. It asks for no login, so it shows only what
every visitor may see.
"""

from __future__ import annotations

from typing import TYPE_CHECKING
from uuid import UUID

from django.conf import settings
from django.contrib.auth.models import AnonymousUser
from django.http import FileResponse, Http404, HttpResponse
from django.shortcuts import get_object_or_404
from django.utils.html import format_html, format_html_join
from django.utils.safestring import SafeString, mark_safe
from django.views.decorators.clickjacking import xframe_options_exempt
from django.views.decorators.http import require_safe

from papadapi.annotate.models import Annotation
from papadapi.common.functions import plain
from papadapi.common.permissions import visible_items
from papadapi.common.stored_files import fetched
from papadapi.sharing import public_recordings

if TYPE_CHECKING:
    from django.db.models import QuerySet
    from django.http import HttpRequest

    from papadapi.archive.models import MediaStore

_PAGE = """<!doctype html>
<html>
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="robots" content="noindex">
<title>{name}</title>
<style>{style}</style>
</head>
<body>
<h1><a href="{url}" target="_blank" rel="noopener">{name} ↗</a></h1>
<p class="who">{who}</p>
{player}
<ol>{notes}</ol>
<script>{script}</script>
</body>
</html>
"""

_STYLE = mark_safe("""
body{margin:0;padding:12px;font:16px/1.4 system-ui,sans-serif;color:#1a1a1a;
background:#fff}
h1{font-size:18px;margin:0}h1 a{color:inherit}
.who{margin:2px 0 10px;color:#555;font-size:14px}
audio,video,img{width:100%;display:block}video{background:#000;max-height:60vh}
img{height:auto}
summary{padding:12px;background:#fef3c7;cursor:pointer}
ol{list-style:none;margin:10px 0 0;padding:0}
li{border-top:1px solid #ddd;padding:8px 0;overflow-wrap:anywhere}
button{font:inherit;font-size:14px;background:#1e3a5f;color:#fff;border:0;
padding:6px 10px;margin-right:8px;cursor:pointer}
""")  # noqa: S308 — no words of a person in it

_SCRIPT = mark_safe("""
const player=document.querySelector('.main');
document.addEventListener('click',e=>{const at=e.target.dataset?.at;
if(at===undefined||!player.play)return;
player.closest('details')?.setAttribute('open','');
player.currentTime=Number(at);player.play();});
document.addEventListener('play',e=>{for(const other of
document.querySelectorAll('audio,video'))if(other!==e.target)other.pause();},true);
""")  # noqa: S308 — no words of a person in it


def _start(target: str) -> int | None:
    """The second of "t=12.5,20"; None when the note is about the whole."""
    first = target.partition("t=")[2].partition("&")[0].partition(",")[0]
    try:
        seconds = float(first)
    except ValueError:
        return None
    return int(seconds) if 0 <= seconds < 1_000_000 else None


def _note(note: Annotation) -> SafeString:
    start = _start(note.media_target or "")
    parts = [
        format_html(
            '<button data-at="{}">▶ {}</button>',
            start,
            f"{start // 60}:{start % 60:02}",
        )
        if start is not None
        else "",
        plain(note.annotation_text or ""),
    ]
    if note.annotation_audio:
        # After the conversion it is a stream, which not every browser plays by itself
        parts.append(
            format_html(
                '<audio controls preload="none"><source src="{}"{}>'
                '<source src="/api/v1/embed/note/{}/" type="audio/mp4"></audio>',
                note.annotation_audio.url,
                mark_safe(' type="application/vnd.apple.mpegurl"')  # noqa: S308
                if note.annotation_audio.name.endswith(".m3u8")
                else "",
                note.uuid,
            )
        )
    if note.annotation_image:
        url = note.annotation_image.url
        parts.append(format_html('<img loading="lazy" alt="" src="{}">', url))
    return format_html("<li>{}</li>", format_html_join("", "{}", ((p,) for p in parts)))


def _player(media: MediaStore) -> SafeString:
    kind = media.file_extension.split("/")[0]
    if not media.upload:
        return SafeString("")
    if kind == "image":
        player = format_html('<img class="main" alt="" src="{}">', media.upload.url)
    elif kind == "video":
        player = format_html(
            '<video class="main" controls playsinline preload="metadata" src="{}">'
            "</video>",
            media.upload.url,
        )
    else:
        player = format_html(
            '<audio class="main" controls preload="metadata" src="{}"></audio>',
            media.upload.url,
        )
        if media.cover:
            picture = format_html('<img alt="" src="{}">', media.cover.url)
            player = format_html("{}{}", picture, player)
    if media.warning:
        # The words before a hard story go along to every site
        return format_html(
            "<details><summary>⚠ {}</summary>{}</details>", media.warning, player
        )
    return player


def _public_notes(recording: UUID) -> QuerySet[Annotation]:
    get_object_or_404(public_recordings(), uuid=recording)
    return Annotation.objects.filter(
        visible_items(AnonymousUser()),
        media_reference_id=str(recording),
        is_delete=False,
    )


@require_safe
def embed_note(request: HttpRequest, uuid: UUID) -> FileResponse:
    """A spoken note as one file."""
    note = get_object_or_404(Annotation, uuid=uuid, is_delete=False)
    try:
        recording = UUID(str(note.media_reference_id))
    except ValueError as exc:
        raise Http404 from exc
    note = get_object_or_404(_public_notes(recording), uuid=uuid)
    if not note.annotation_audio:
        raise Http404
    with fetched(note.annotation_audio.name) as path:
        # An open file stays readable after its folder is gone
        voice = open(path, "rb")  # noqa: SIM115 — the response closes it
    return FileResponse(voice, content_type="audio/mp4")


@xframe_options_exempt
@require_safe
def embed_page(request: HttpRequest, uuid: UUID) -> HttpResponse:
    media = get_object_or_404(public_recordings(), uuid=uuid)
    notes = _public_notes(uuid).filter(reply_to=None).order_by("id")[:200]
    seen = sorted(notes, key=lambda n: _start(n.media_target or "") or 0)
    site = settings.PUBLIC_APP_URL.rstrip("/")
    return HttpResponse(
        format_html(
            _PAGE,
            name=media.name,
            who=" · ".join(filter(None, [media.speaker, media.group.name])),
            url=f"{site}/groups/{media.group.pk}/media/{uuid}",
            style=_STYLE,
            script=_SCRIPT,
            player=_player(media),
            notes=format_html_join("", "{}", ((_note(n),) for n in seen)),
        )
    )
