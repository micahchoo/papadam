"""Send a voice note in Telegram or WhatsApp, and it waits for the keepers.

The guest link of a collection is the door here too: the first message carries
its token, so a stranger who finds the number can send nothing. telegram.py and
whatsapp.py bring the messages and take the answers back; this file decides.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import urllib.request
from dataclasses import dataclass
from datetime import timedelta
from http.client import HTTPException
from tempfile import NamedTemporaryFile
from typing import TYPE_CHECKING, Any

import structlog
from django.conf import settings
from django.core.files.uploadedfile import UploadedFile
from django.utils import timezone

from .guests import take_from_guest, take_out_again, usable_links
from .models import ChatDoor

if TYPE_CHECKING:
    from collections.abc import Callable
    from typing import IO

log = structlog.get_logger(__name__)

_PATIENCE = 30
_FORGET_AFTER = timedelta(days=30)
# Telegram gives a bot no larger file. WhatsApp allows 16 MB.
MOST_BYTES = 20 * 1024 * 1024

_ANSWERS = {
    "en": {
        "welcome": "Welcome to {name}. Now send a voice note. First only the members hear it.",
        "thanks": "Thank you! {name} has your voice. To take it back, write: undo",
        "undone": "It is taken back.",
        "no_door": "First open the link that a keeper of the collection gave you. A link works for some days only.",
        "large": "This is too large for a chat. Please use the link of the collection.",
        "again": "Your voice did not arrive. Please send it again.",
        "help": "Send a voice note. To take back the last one, write: undo",
    },
    "hi": {
        "welcome": "{name} में आपका स्वागत है। अब एक वॉइस नोट भेजें। पहले केवल सदस्य उसे सुनते हैं।",
        "thanks": "धन्यवाद! {name} को आपकी आवाज़ मिल गई। वापस लेने के लिए लिखें: undo",
        "undone": "इसे वापस ले लिया गया है।",
        "no_door": "पहले वह लिंक खोलें जो संग्रह के संरक्षक ने आपको दिया। लिंक कुछ ही दिन चलता है।",
        "large": "यह चैट के लिए बहुत बड़ा है। कृपया संग्रह का लिंक इस्तेमाल करें।",
        "again": "आपकी आवाज़ नहीं पहुँची। कृपया फिर से भेजें।",
        "help": "एक वॉइस नोट भेजें। पिछला वापस लेने के लिए लिखें: undo",
    },
    "kn": {
        "welcome": "{name} ಗೆ ಸ್ವಾಗತ. ಈಗ ಧ್ವನಿ ಸಂದೇಶ ಕಳುಹಿಸಿ. ಮೊದಲು ಸದಸ್ಯರು ಮಾತ್ರ ಕೇಳುತ್ತಾರೆ.",
        "thanks": "ಧನ್ಯವಾದಗಳು! {name} ಗೆ ನಿಮ್ಮ ಧ್ವನಿ ಸಿಕ್ಕಿದೆ. ಹಿಂಪಡೆಯಲು ಬರೆಯಿರಿ: undo",
        "undone": "ಅದನ್ನು ಹಿಂಪಡೆಯಲಾಗಿದೆ.",
        "no_door": "ಮೊದಲು ಸಂಗ್ರಹದ ಪಾಲಕರು ಕೊಟ್ಟ ಲಿಂಕ್ ತೆರೆಯಿರಿ. ಲಿಂಕ್ ಕೆಲವು ದಿನ ಮಾತ್ರ ಕೆಲಸ ಮಾಡುತ್ತದೆ.",
        "large": "ಇದು ಚಾಟ್‌ಗೆ ತುಂಬಾ ದೊಡ್ಡದು. ದಯವಿಟ್ಟು ಸಂಗ್ರಹದ ಲಿಂಕ್ ಬಳಸಿ.",
        "again": "ನಿಮ್ಮ ಧ್ವನಿ ತಲುಪಲಿಲ್ಲ. ದಯವಿಟ್ಟು ಮತ್ತೆ ಕಳುಹಿಸಿ.",
        "help": "ಧ್ವನಿ ಸಂದೇಶ ಕಳುಹಿಸಿ. ಕೊನೆಯದನ್ನು ಹಿಂಪಡೆಯಲು ಬರೆಯಿರಿ: undo",
    },
    "ta": {
        "welcome": "{name} உங்களை வரவேற்கிறது. இப்போது ஒரு குரல் செய்தி அனுப்புங்கள். முதலில் உறுப்பினர்கள் மட்டுமே கேட்பார்கள்.",
        "thanks": "நன்றி! {name} உங்கள் குரலைப் பெற்றது. திரும்பப் பெற எழுதுங்கள்: undo",
        "undone": "அது திரும்பப் பெறப்பட்டது.",
        "no_door": "முதலில் தொகுப்பின் பொறுப்பாளர் கொடுத்த இணைப்பைத் திறக்கவும். இணைப்பு சில நாட்கள் மட்டுமே இயங்கும்.",
        "large": "இது அரட்டைக்கு மிகப் பெரியது. தொகுப்பின் இணைப்பைப் பயன்படுத்துங்கள்.",
        "again": "உங்கள் குரல் வந்து சேரவில்லை. மீண்டும் அனுப்புங்கள்.",
        "help": "ஒரு குரல் செய்தி அனுப்புங்கள். கடைசியைத் திரும்பப் பெற எழுதுங்கள்: undo",
    },
}


class TooLargeError(Exception):
    """The file is larger than the message said."""


@dataclass
class Voice:
    """A sound or a film of a message. It is fetched only when it may come in."""

    mime: str
    size: int
    ending: str
    fetch: Callable[[IO[bytes]], None]


@dataclass
class Message:
    chat: str
    who: str
    text: str = ""
    voice: Voice | None = None
    language: str = "en"


def _fingerprint(chat: str) -> str:
    key = settings.SECRET_KEY.encode()
    return hmac.new(key, chat.encode(), hashlib.sha256).hexdigest()


def answer(message: Message) -> str:
    """Do what the message asks for. Returns what to write back."""
    words = _ANSWERS.get(message.language.split("-")[0].lower(), _ANSWERS["en"])
    ChatDoor.objects.filter(used_at__lt=timezone.now() - _FORGET_AFTER).delete()
    chat = _fingerprint(message.chat)
    if message.voice:
        return _keep(chat, message, message.voice, words)
    parts = message.text.split()
    link = usable_links().filter(token__in=parts[-1:]).first()
    if link:
        ChatDoor.objects.update_or_create(chat=chat, defaults={"token": link.token})
        return words["welcome"].format(name=link.group.name)
    door = ChatDoor.objects.filter(chat=chat).first()
    if message.text.strip().lower() in ("undo", "/undo"):
        if door and door.last:
            take_out_again(door.last)
            return words["undone"]
        return words["help"]
    return words["help"] if door else words["no_door"]


def _keep(chat: str, message: Message, voice: Voice, words: dict[str, str]) -> str:
    door = ChatDoor.objects.filter(chat=chat).first()
    link = door and usable_links().filter(token=door.token).first()
    if not door or not link:
        return words["no_door"]
    if voice.size > MOST_BYTES:
        return words["large"]
    with NamedTemporaryFile(suffix=voice.ending) as file:
        try:
            voice.fetch(file)
        except TooLargeError:
            return words["large"]
        except (OSError, HTTPException, ValueError, KeyError) as exc:
            log.warning("chat_voice_lost", error=type(exc).__name__)
            return words["again"]
        size = file.tell()
        file.seek(0)
        who = message.who or link.group.name
        sent = UploadedFile(file, f"voice{voice.ending}", voice.mime, size)
        media = take_from_guest(door.token, who, message.text.strip() or who, sent)
    if media is None:
        return words["no_door"]
    door.last = media
    door.save()
    return words["thanks"].format(name=media.group.name)


# ── Talking to the two services ───────────────────────────────────────────────


def call(address: str, data: object = None, **headers: str) -> Any:
    """One request; the answer is JSON. The address can hold a secret: no log of it."""
    body = None if data is None else json.dumps(data).encode()
    sent = {"Content-Type": "application/json", **headers}
    request = urllib.request.Request(address, body, sent)  # noqa: S310 — from settings
    with urllib.request.urlopen(request, timeout=_PATIENCE) as got:  # noqa: S310
        return json.load(got)


def fetch(address: str, target: IO[bytes], **headers: str) -> None:
    request = urllib.request.Request(address, headers=headers)  # noqa: S310
    with urllib.request.urlopen(request, timeout=_PATIENCE) as got:  # noqa: S310
        left = MOST_BYTES + 1
        while left > 0 and (piece := got.read(min(left, 64 * 1024))):
            target.write(piece)
            left -= len(piece)
    if left <= 0:
        raise TooLargeError
