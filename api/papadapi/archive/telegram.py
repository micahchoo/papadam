"""Fetch new messages of the Telegram bot. The server asks; so it needs no open door.

Set TELEGRAM_BOT_TOKEN and TELEGRAM_BOT_NAME, which @BotFather gives for nothing.
"""

from __future__ import annotations

from functools import partial
from http.client import HTTPException
from typing import TYPE_CHECKING, Any

import structlog
from django.conf import settings
from django.core.cache import cache

from .chats import Message, Voice, answer, call, fetch

if TYPE_CHECKING:
    from typing import IO

log = structlog.get_logger(__name__)
_NEXT = "telegram:next"
_ENDINGS = {"voice": ".ogg", "audio": ".mp3", "video": ".mp4", "video_note": ".mp4"}
_MIMES = {"voice": "audio/ogg", "audio": "audio/mpeg"}


def _ask(method: str, **data: object) -> Any:
    token = settings.TELEGRAM_BOT_TOKEN
    return call(f"{settings.TELEGRAM_API}/bot{token}/{method}", data)["result"]


def _fetch(file_id: str, target: IO[bytes]) -> None:
    path = _ask("getFile", file_id=file_id)["file_path"]
    token = settings.TELEGRAM_BOT_TOKEN
    fetch(f"{settings.TELEGRAM_API}/file/bot{token}/{path}", target)


def _read(message: dict[str, Any]) -> Message:
    sender = message.get("from", {})
    names = [sender.get("first_name", ""), sender.get("last_name", "")]
    read = Message(
        chat=f"telegram:{message['chat']['id']}",
        who=" ".join(name for name in names if name),
        text=message.get("text") or message.get("caption") or "",
        language=sender.get("language_code") or "en",
    )
    for kind, ending in _ENDINGS.items():
        if kind in message:
            file = message[kind]
            read.voice = Voice(
                mime=file.get("mime_type") or _MIMES.get(kind, "video/mp4"),
                size=file.get("file_size", 0),
                ending=ending,
                fetch=partial(_fetch, file["file_id"]),
            )
    return read


def fetch_new() -> int:
    """Answer every waiting message once. Returns how many there were."""
    if not settings.TELEGRAM_BOT_TOKEN:
        return 0
    try:
        waiting = _ask(
            "getUpdates", offset=cache.get(_NEXT, 0), allowed_updates=["message"]
        )
    except (OSError, HTTPException, ValueError, KeyError) as exc:
        log.warning("telegram_silent", error=type(exc).__name__)
        return 0
    for update in waiting:
        # Before the work: a message that breaks something must not come for ever
        cache.set(_NEXT, update["update_id"] + 1, None)
        message = update.get("message")
        # In a group the bot would write down what people say to each other
        # A slow run and the next one can both hold the same message
        if not cache.add(f"telegram:{update['update_id']}", 1, 24 * 3600):
            continue
        if not message or message["chat"].get("type") != "private":
            continue
        try:
            reply = answer(_read(message))
            _ask("sendMessage", chat_id=message["chat"]["id"], text=reply)
        except (OSError, HTTPException, ValueError, KeyError) as exc:
            log.warning("telegram_message_failed", error=type(exc).__name__)
    return len(waiting)
