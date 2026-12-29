"""Expiring links to stored files, and the endpoint that serves them.

The bucket is private. Whoever may read a record gets a signed link with it;
the signature is the permission, so an <audio> tag needs no login header.
"""

from __future__ import annotations

import mimetypes
import re
import time
from typing import TYPE_CHECKING
from urllib.parse import quote

from django.conf import settings
from django.core.files.storage import default_storage
from django.http import HttpResponse, StreamingHttpResponse
from django.utils.crypto import constant_time_compare, salted_hmac
from django.views.decorators.http import require_safe

if TYPE_CHECKING:
    from django.http import HttpRequest
    from django.http.response import HttpResponseBase

# An HLS playlist names its segments relative to itself, so its link must open
# the whole folder. Only folders that the transcoder writes qualify: an upload
# named x.m3u8 lands beside the files of other people.
_HLS_FILE = re.compile(
    r"(?P<folder>stream/[0-9a-f-]{36}|annotate/(?:audio|video)/\d+)/[^/]+"
)

# These run in the visitor's browser on the site's own address. Anything else,
# such as HTML or SVG with a script inside, is offered as a download instead.
_INLINE_TYPES = re.compile(r"(audio|video)/[\w.+-]+|image/(png|jpeg|gif|webp|avif|bmp)")
_TYPES = {
    ".m3u8": "application/vnd.apple.mpegurl",
    ".ts": "video/mp2t",
    ".vtt": "text/vtt",
}


def hls_folder(name: str) -> str | None:
    """The folder of a playlist that the transcoder wrote, with a / at the end."""
    hls = _HLS_FILE.fullmatch(name) if name.endswith(".m3u8") else None
    return f"{hls['folder']}/" if hls else None


def _signature(scope: str, expires: int) -> str:
    value = f"{expires}:{scope}"
    return salted_hmac("papadam.files", value, algorithm="sha256").hexdigest()


def file_link(name: str) -> str:
    """Return a link to *name* that works for one to two lifetimes.

    The end moves in steps, so the link stays the same within a step and the
    browser can cache the file.
    """
    lifetime = settings.FILE_LINK_SECONDS
    expires = (int(time.time()) // lifetime + 2) * lifetime
    folder = hls_folder(name)
    scope = f"folder:{folder.rstrip('/')}" if folder else f"file:{name}"
    base = getattr(settings, "PUBLIC_API_URL", "").rstrip("/")
    token = f"{expires}-{_signature(scope, expires)}"
    return f"{base}/api/v1/files/{token}/{quote(name)}"


def link_is_valid(token: str, name: str) -> bool:
    expires, _, signature = token.partition("-")
    if not expires.isdecimal() or int(expires) < time.time():
        return False
    scopes = [f"file:{name}"]
    if hls := _HLS_FILE.fullmatch(name):
        scopes.append(f"folder:{hls['folder']}")
    return any(
        constant_time_compare(signature, _signature(scope, int(expires)))
        for scope in scopes
    )


def parse_range(header: str, size: int) -> tuple[int, int] | None:
    """Return the first and last byte asked for, or None for the whole file.

    Raises ValueError when the range lies outside the file.
    """
    match = re.fullmatch(r"bytes=(\d*)-(\d*)", header.strip())
    if not match or match.groups() == ("", ""):
        return None
    first, last = match.groups()
    if first == "":
        start, end = max(size - int(last), 0), size - 1
    else:
        start, end = int(first), min(int(last or size - 1), size - 1)
    if start > end:
        raise ValueError("range outside the file")
    return start, end


def _content_type(name: str) -> str:
    suffix = name[name.rfind(".") :].lower()
    return _TYPES.get(suffix) or mimetypes.guess_type(name)[0] or ""


def _past_django(request: HttpRequest, name: str) -> dict[str, str] | None:
    """What the door needs to fetch the file itself, or None to stream it here.

    A download holds a thread for as long as the slowest phone needs, and there are
    32. The door (deploy/Caddyfile) says from which storage it can fetch; an older
    door says nothing. It keeps these headers from the visitor.
    """
    door = request.headers.get("X-Files-From", "")
    if not settings.FILES_THROUGH_PROXY or not door:
        return None
    if door != settings.AWS_S3_ENDPOINT_URL.rstrip("/"):
        return None
    path, signed = default_storage.signed_request(request.method, name)  # type: ignore[attr-defined]  # TYPE_DEBT: PrivateS3Storage method, unknown to Django's stubs
    return {
        "X-File-Path": path,
        "X-File-Authorization": signed["Authorization"],
        "X-File-Date": signed["X-Amz-Date"],
        "X-File-Sha256": signed["X-Amz-Content-SHA256"],
    }


@require_safe
def serve_file(request: HttpRequest, token: str, name: str) -> HttpResponseBase:
    if not link_is_valid(token, name):
        return HttpResponse(
            "This link has expired. Open the page again for a new one.",
            status=403,
            content_type="text/plain",
        )
    past = _past_django(request, name)
    asked = request.headers.get("Range", "")
    size, part = 0, None
    # With the door, a whole file needs no size: the storage says whether it is there
    if asked or not past:
        try:
            size = default_storage.size(name)
        except FileNotFoundError:
            return HttpResponse("Not found.", status=404, content_type="text/plain")
        try:
            part = parse_range(asked, size)
        except ValueError:
            return HttpResponse(
                status=416, headers={"Content-Range": f"bytes */{size}"}
            )

    start, end = part or (0, size - 1)
    response: HttpResponseBase
    if past:
        response = HttpResponse(headers=past)
        response["X-File-Range"] = f"bytes={start}-{end}" if part else ""
    else:
        body = (
            default_storage.stream(name, start, end)  # type: ignore[attr-defined]  # TYPE_DEBT: LinkedStorage method, unknown to Django's stubs
            if request.method == "GET" and size
            else ()
        )
        response = StreamingHttpResponse(body, status=206 if part else 200)
        response["Content-Length"] = str(end - start + 1)
        if part:
            response["Content-Range"] = f"bytes {start}-{end}/{size}"
    response["Accept-Ranges"] = "bytes"
    response["Cache-Control"] = "private, max-age=3600"
    response["X-Content-Type-Options"] = "nosniff"
    content_type = _content_type(name)
    if content_type in _TYPES.values() or _INLINE_TYPES.fullmatch(content_type):
        response["Content-Type"] = content_type
    else:
        response["Content-Type"] = "application/octet-stream"
        response["Content-Disposition"] = "attachment"
    return response
