"""Voice notes to a WhatsApp business number (the Cloud API of Meta).

Meta sends each message to /api/v1/whatsapp/ and signs it with the secret of
the app. The worker does the work, because Meta sends again when it must wait.
"""

from __future__ import annotations

import hashlib
import hmac
import json
from functools import partial
from typing import TYPE_CHECKING, Any

import structlog
from django.conf import settings
from django.core.cache import cache
from django.http import Http404, HttpResponse
from django.utils.decorators import method_decorator
from django.views import View
from django.views.decorators.csrf import csrf_exempt

from papadapi.queue import enqueue

from .chats import Message, Voice, answer, call, fetch

if TYPE_CHECKING:
    from typing import IO

    from django.http import HttpRequest

log = structlog.get_logger(__name__)
_ENDINGS = {"audio/ogg": ".ogg", "audio/mpeg": ".mp3", "audio/mp4": ".m4a",
            "audio/amr": ".amr", "audio/aac": ".aac", "video/mp4": ".mp4",
            "video/3gpp": ".3gp"}  # fmt: skip


def _is_signed(request: HttpRequest) -> bool:
    secret = settings.WHATSAPP_APP_SECRET.encode()
    if not secret:
        return False
    right = "sha256=" + hmac.new(secret, request.body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(
        right.encode(), request.headers.get("X-Hub-Signature-256", "").encode()
    )


@method_decorator(csrf_exempt, name="dispatch")
class WhatsAppView(View):
    def get(self, request: HttpRequest) -> HttpResponse:
        """Meta asks once whether this address is ours."""
        word = settings.WHATSAPP_VERIFY_WORD
        sent = request.GET.get("hub.verify_token", "")
        if not word or not hmac.compare_digest(word.encode(), sent.encode()):
            raise Http404
        challenge = request.GET.get("hub.challenge", "")
        return HttpResponse(challenge, content_type="text/plain")

    def post(self, request: HttpRequest) -> HttpResponse:
        if not _is_signed(request):
            return HttpResponse(status=403)
        try:
            for message in _messages(json.loads(request.body)):
                # Meta can send the same message twice
                if cache.add(f"whatsapp:{message['id']}", 1, 24 * 3600):
                    enqueue("whatsapp_task", message)
        except (ValueError, KeyError, TypeError, AttributeError) as exc:
            log.warning("whatsapp_unreadable", error=type(exc).__name__)
        return HttpResponse(status=200)


def _messages(sent: dict[str, Any]) -> list[dict[str, Any]]:
    found = []
    for entry in sent.get("entry", []):
        for change in entry.get("changes", []):
            value = change.get("value", {})
            names = {
                person["wa_id"]: person.get("profile", {}).get("name", "")
                for person in value.get("contacts", [])
            }
            found += [
                {**message, "who": names.get(message["from"], "")}
                for message in value.get("messages", [])
            ]
    return found


def _key() -> dict[str, str]:
    return {"Authorization": f"Bearer {settings.WHATSAPP_TOKEN}"}


def _fetch(media_id: str, target: IO[bytes]) -> None:
    address = call(f"{settings.WHATSAPP_API}/{media_id}", **_key())["url"]
    fetch(address, target, **_key())


def receive(message: dict[str, Any]) -> None:
    """The job behind one message."""
    kind = message.get("type", "")
    file = message.get(kind, {}) if kind in ("audio", "video") else {}
    mime = file.get("mime_type", "").split(";")[0]
    voice = file and Voice(
        mime=mime,
        size=0,  # it is not said; fetch() stops in time
        ending=_ENDINGS.get(mime, ".ogg"),
        fetch=partial(_fetch, file["id"]),
    )
    read = Message(
        chat=f"whatsapp:{message['from']}",
        who=message.get("who", ""),
        text=message.get("text", {}).get("body", "") or file.get("caption", ""),
        voice=voice or None,
    )
    call(
        f"{settings.WHATSAPP_API}/{settings.WHATSAPP_NUMBER_ID}/messages",
        {
            "messaging_product": "whatsapp",
            "to": message["from"],
            "text": {"body": answer(read)},
        },
        **_key(),
    )
