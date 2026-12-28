"""Voice notes from Telegram and WhatsApp, with a stand-in for their servers."""

import hashlib
import hmac
import json
import threading
from datetime import timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from unittest.mock import patch

import pytest
from django.core.cache import cache
from django.test import Client
from django.utils import timezone
from rest_framework.test import APIClient

from papadapi.archive import telegram, whatsapp
from papadapi.archive.models import ChatDoor, GuestLink, MediaStore
from papadapi.conftest import GroupFactory, UserFactory

pytestmark = pytest.mark.django_db(transaction=True)
SOUND = b"OggS" + b"voice" * 100
TOKEN = "42:secret"


class Service:
    """What both services do, as far as this app uses them."""

    def __init__(self):
        self.waiting, self.written, self.broken = [], [], False
        self.lost = False
        service = self

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                if self.path.endswith("/media-1"):
                    self.reply({"url": f"{service.address}/raw"})
                else:
                    self.reply(SOUND, lost=service.lost)

            def do_POST(self):
                size = int(self.headers["Content-Length"])
                data = json.loads(self.rfile.read(size))
                method = self.path.rsplit("/", 1)[-1]
                if method == "getUpdates":
                    first = data["offset"]
                    new = [u for u in service.waiting if u["update_id"] >= first]
                    self.reply({"ok": True, "result": new})
                elif method == "getFile":
                    self.reply({"ok": True, "result": {"file_path": "voice/1.oga"}})
                else:
                    text = data["text"]
                    if method != "sendMessage":
                        text = text["body"]
                    service.written.append(text)
                    self.reply({"ok": True, "result": {}})

            def reply(self, data, lost=False):
                self.send_response(500 if service.broken or lost else 200)
                self.end_headers()
                self.wfile.write(
                    data if isinstance(data, bytes) else json.dumps(data).encode()
                )

            def log_message(self, *args):
                pass

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.address = f"http://127.0.0.1:{self.server.server_address[1]}"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()


@pytest.fixture
def service(settings):
    memory = "django.core.cache.backends.locmem.LocMemCache"
    settings.CACHES = {"default": {"BACKEND": memory}}
    cache.clear()
    service = Service()
    settings.TELEGRAM_API = settings.WHATSAPP_API = service.address
    settings.TELEGRAM_BOT_TOKEN, settings.TELEGRAM_BOT_NAME = TOKEN, "papadam_bot"
    settings.WHATSAPP_TOKEN = settings.WHATSAPP_APP_SECRET = "w"
    settings.WHATSAPP_NUMBER_ID, settings.WHATSAPP_VERIFY_WORD = "77", "tree"
    with patch("papadapi.archive.guests.start_conversion"):
        yield service
    service.server.shutdown()


@pytest.fixture
def link():
    return GuestLink.objects.create(
        group=GroupFactory(name="Voices"), left=2,
        expires_at=timezone.now() + timedelta(days=1),
    )  # fmt: skip


def write(service, chat=5, kind="private", **message):
    """A person writes to the bot, and the worker looks for new messages."""
    sender = {"first_name": "Devi", "language_code": message.pop("language", "en")}
    service.waiting.append(
        {
            "update_id": len(service.waiting) + 1,
            "message": {"chat": {"id": chat, "type": kind}, "from": sender, **message},
        }
    )
    before = len(service.written)
    telegram.fetch_new()
    return " ".join(service.written[before:])


VOICE = {"voice": {"file_id": "f", "file_size": len(SOUND), "mime_type": "audio/ogg"}}


def test_a_voice_note_waits_for_the_keepers(service, link):
    assert "Voices" in write(service, text=f"/start {link.token}")
    assert "Thank you" in write(service, **VOICE)
    media = MediaStore.objects.get()
    assert (media.group, media.speaker) == (link.group, "Devi")
    assert (media.is_public, media.from_guest) == (False, True)
    assert media.upload.read() == SOUND


def test_a_stranger_can_send_nothing(service, link):
    assert "link" in write(service, **VOICE)
    assert "link" in write(service, text="/start wrong-token")
    write(service, chat=5, text=f"/start {link.token}")
    assert "link" in write(service, chat=6, **VOICE)
    assert not MediaStore.objects.exists()


def test_the_link_ends_for_the_chat_too(service, link):
    write(service, text=f"/start {link.token}")
    write(service, **VOICE)
    write(service, **VOICE)
    assert "link" in write(service, **VOICE), "two places were left, and both are used"
    GuestLink.objects.update(left=9, token="another")
    assert "link" in write(service, **VOICE)
    assert MediaStore.objects.count() == 2


def test_a_person_takes_their_last_voice_back(service, link):
    write(service, text=f"/start {link.token}")
    write(service, **VOICE)
    assert "taken back" in write(service, text=" Undo ")
    assert MediaStore.objects.get().is_delete


def test_each_message_is_answered_once_also_after_trouble(service, link):
    write(service, text=f"/start {link.token}")
    write(service, **VOICE)
    telegram.fetch_new()
    assert MediaStore.objects.count() == 1
    service.broken = True
    assert write(service, text="hello") == ""
    service.broken = False
    telegram.fetch_new()
    assert len(service.written) == 3


def test_it_is_silent_in_a_group_and_speaks_the_language_of_the_person(service, link):
    assert write(service, kind="group", text=f"/start {link.token}") == ""
    assert not ChatDoor.objects.exists()
    assert "ಸ್ವಾಗತ" in write(service, text=f"/start {link.token}", language="kn-IN")


def test_a_file_that_is_too_large_is_not_fetched(service, link):
    write(service, text=f"/start {link.token}")
    film = {"video": {"file_id": "f", "file_size": 10**9, "mime_type": "video/mp4"}}
    assert "too large" in write(service, **film)
    assert not MediaStore.objects.exists()


def test_the_number_of_nobody_is_stored(service, link):
    write(service, chat=9876543210, text=f"/start {link.token}")
    assert "9876543210" not in str(ChatDoor.objects.values().get())


def test_a_voice_that_did_not_arrive_is_asked_for_again(service, link):
    write(service, text=f"/start {link.token}")
    service.lost = True
    assert "again" in write(service, **VOICE)
    service.lost = False
    assert "Thank you" in write(service, **VOICE)
    link.refresh_from_db()
    assert link.left == 1, "the lost one took no place"


def test_the_keeper_gets_a_link_for_each_chat_that_is_connected(service, settings):
    group = GroupFactory(name="Voices")
    boss = UserFactory(is_superuser=True)
    url = f"/api/v1/group/{group.pk}/guest-link/"
    client = APIClient()
    client.force_authenticate(boss)
    link = client.post(url, {"people": 30}).data["link"]
    assert link["chats"] == {
        "telegram": f"https://t.me/papadam_bot?start={link['token']}"
    }
    settings.WHATSAPP_NUMBER, settings.TELEGRAM_BOT_TOKEN = "9198", ""
    link = client.get(url).data["link"]
    assert link["chats"] == {
        "whatsapp": f"https://wa.me/9198?text=Voices%20{link['token']}"
    }


# ── WhatsApp ──────────────────────────────────────────────────────────────────


def post(message, secret=b"w", **more):
    value = {
        "contacts": [{"wa_id": "9198", "profile": {"name": "Devi"}}],
        "messages": [{"from": "9198", "id": f"m{hash(str(message))}", **message}],
    }
    body = json.dumps({"entry": [{"changes": [{"value": value}]}]}).encode()
    signed = "sha256=" + hmac.new(secret, body, hashlib.sha256).hexdigest()
    with patch("papadapi.archive.whatsapp.enqueue") as jobs:
        answer = Client().post(
            "/api/v1/whatsapp/", body, "application/json",
            headers={"X-Hub-Signature-256": signed},
        )  # fmt: skip
    for call in jobs.call_args_list:
        whatsapp.receive(call.args[1])
    return answer.status_code


def test_a_voice_note_from_whatsapp_goes_the_same_way(service, link):
    text = f"Voices {link.token}"
    assert post({"type": "text", "text": {"body": text}}) == 200
    note = {"id": "media-1", "mime_type": "audio/ogg; codecs=opus"}
    voice = {"type": "audio", "audio": note}
    assert post(voice) == 200
    assert post(voice) == 200, "Meta sends it again"
    media = MediaStore.objects.get()
    assert (media.speaker, media.file_extension) == ("Devi", "audio/ogg")
    assert "Thank you" in service.written[-1]


def test_only_meta_can_send_and_only_with_our_word_is_it_told_yes(service, link):
    assert post({"type": "text", "text": {"body": link.token}}, secret=b"x") == 403
    assert service.written == []
    ask = "/api/v1/whatsapp/?hub.challenge=123&hub.verify_token="
    assert Client().get(ask + "tree").content == b"123"
    assert Client().get(ask + "bush").status_code == 404


def test_without_settings_the_door_is_shut(settings, link):
    settings.WHATSAPP_APP_SECRET = settings.WHATSAPP_VERIFY_WORD = ""
    assert post({"type": "text", "text": {"body": "x"}}, secret=b"") == 403
    ask = "/api/v1/whatsapp/?hub.challenge=1&hub.verify_token="
    assert Client().get(ask).status_code == 404
    settings.TELEGRAM_BOT_TOKEN = ""
    assert telegram.fetch_new() == 0
