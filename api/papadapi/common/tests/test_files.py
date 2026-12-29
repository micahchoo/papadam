"""A stored file opens only through a signed link, and only until it expires."""

from __future__ import annotations

import importlib
import time
from urllib.parse import urlsplit

import pytest
from django.apps import apps
from django.core.files.base import ContentFile
from django.core.files.storage import default_storage
from django.test import Client
from rest_framework.test import APIClient

from papadapi.common.storage import PrivateS3Storage
from papadapi.conftest import GroupFactory, MediaStoreFactory, UserFactory

CONTENT = bytes(range(256)) * 4
FOLDER = "stream/0f0f0f0f-1111-2222-3333-444444444444"


def save(name: str, content: bytes = CONTENT) -> str:
    default_storage.delete(name)
    return default_storage.save(name, ContentFile(content))


def get(url: str, **headers: str):
    return Client().get(url, headers=headers)


def body(response) -> bytes:
    return b"".join(response.streaming_content)


def test_link_opens_the_file() -> None:
    r = get(default_storage.url(save("archive/song.mp3")))
    assert r.status_code == 200
    assert r["Content-Type"] == "audio/mpeg"
    assert body(r) == CONTENT


def test_link_stops_working(monkeypatch, settings) -> None:
    url = default_storage.url(save("archive/song.mp3"))
    now = time.time()
    monkeypatch.setattr(time, "time", lambda: now + settings.FILE_LINK_SECONDS)
    assert get(url).status_code == 200
    monkeypatch.setattr(
        time, "time", lambda: now + 2 * settings.FILE_LINK_SECONDS + 1
    )
    assert get(url).status_code == 403


def test_link_is_stable_so_the_browser_can_cache(monkeypatch, settings) -> None:
    step = settings.FILE_LINK_SECONDS
    monkeypatch.setattr(time, "time", lambda: 10.0 * step)
    first = default_storage.url("a.mp3")
    monkeypatch.setattr(time, "time", lambda: 11.0 * step - 1)
    assert default_storage.url("a.mp3") == first


def test_link_does_not_open_another_file() -> None:
    save("archive/other.mp3")
    url = default_storage.url(save("archive/song.mp3"))
    assert get(url.replace("song", "other")).status_code == 403


@pytest.mark.parametrize("token", ["x", "-", "9999999999-", "9999999999-abc", "²-a"])
def test_made_up_link_is_refused(token: str) -> None:
    save("archive/song.mp3")
    assert get(f"/api/v1/files/{token}/archive/song.mp3").status_code == 403


def test_later_end_time_needs_a_new_signature() -> None:
    url = default_storage.url(save("archive/song.mp3"))
    token = url.split("/files/")[1].split("/")[0]
    end, signature = token.split("-")
    forged = url.replace(token, f"{int(end) + 9999}-{signature}")
    assert get(forged).status_code == 403


def test_playlist_link_opens_its_own_segments_only() -> None:
    url = default_storage.url(save(f"{FOLDER}/stream_128k.m3u8"))
    save(f"{FOLDER}/stream_128k0.ts")
    save("archive/song.mp3")
    base = url.rsplit("/", 1)[0]
    r = get(f"{base}/stream_128k0.ts")
    assert r.status_code == 200
    assert r["Content-Type"] == "video/mp2t"
    prefix = base.removesuffix(FOLDER)
    assert get(f"{prefix}archive/song.mp3").status_code == 403


@pytest.mark.parametrize("name", ["annotate/audio/x.m3u8", "archive/x.m3u8"])
def test_uploaded_playlist_does_not_open_its_folder(name: str) -> None:
    url = default_storage.url(save(name))
    neighbour = save(name.replace("x.m3u8", "private.mp3"))
    assert get(url).status_code == 200
    assert get(url.replace(name, neighbour)).status_code == 403


@pytest.mark.parametrize(
    ("asked", "first", "last"),
    [
        ("bytes=0-", 0, 1023),
        ("bytes=10-19", 10, 19),
        ("bytes=-24", 1000, 1023),
        ("bytes=1000-99999", 1000, 1023),
    ],
)
def test_player_can_ask_for_a_part(asked: str, first: int, last: int) -> None:
    r = get(default_storage.url(save("archive/song.mp3")), Range=asked)
    assert r.status_code == 206
    assert r["Content-Range"] == f"bytes {first}-{last}/{len(CONTENT)}"
    assert body(r) == CONTENT[first : last + 1]


@pytest.mark.parametrize("asked", ["bytes=5000-", "bytes=9-3", "bytes=-0"])
def test_part_outside_the_file_is_refused(asked: str) -> None:
    r = get(default_storage.url(save("archive/song.mp3")), Range=asked)
    assert r.status_code == 416


@pytest.mark.parametrize("name", ["archive/a.html", "archive/a.svg", "archive/a"])
def test_file_that_could_run_a_script_is_only_downloaded(name: str) -> None:
    r = get(default_storage.url(save(name, b"<script>alert(1)</script>")))
    assert r["Content-Disposition"] == "attachment"
    assert r["Content-Type"] == "application/octet-stream"
    assert r["X-Content-Type-Options"] == "nosniff"


def test_missing_and_empty_files() -> None:
    assert get(default_storage.url("archive/none.mp3")).status_code == 404
    assert body(get(default_storage.url(save("archive/empty.mp3", b"")))) == b""


STORAGE = "http://minio:9000"


@pytest.fixture
def behind_the_door(settings, monkeypatch):
    settings.FILES_THROUGH_PROXY = True
    settings.AWS_S3_ENDPOINT_URL = STORAGE + "/"
    storage = PrivateS3Storage(
        endpoint_url=STORAGE, bucket_name="b", access_key="user", secret_key="secret"
    )
    # The files stay in memory; only the key for the door is of the real storage
    monkeypatch.setattr(
        type(default_storage), "signed_request",
        lambda _, method, name: storage.signed_request(method, name), raising=False,
    )  # fmt: skip


@pytest.mark.usefixtures("behind_the_door")
def test_the_door_gets_a_key_for_the_file_and_no_bytes() -> None:
    url = default_storage.url(save("archive/song.mp3"))
    r = get(url, **{"X-Files-From": STORAGE, "Range": "bytes=9-"})
    assert r.content == b""
    assert r["X-File-Path"] == "/b/archive/song.mp3"
    assert r["X-File-Range"] == f"bytes=9-{len(CONTENT) - 1}"
    assert r["Content-Type"] == "audio/mpeg"
    head = Client().head(url, headers={"X-Files-From": STORAGE})
    # A key to look does not open, and the other way round
    assert head["X-File-Authorization"] != r["X-File-Authorization"]


@pytest.mark.usefixtures("behind_the_door")
def test_the_door_gets_no_key_without_a_good_link(monkeypatch, settings) -> None:
    url = default_storage.url(save("archive/song.mp3"))
    door = {"X-Files-From": STORAGE}
    save("archive/other.mp3")
    refused = [
        (get(url.replace("song", "other"), **door), 403),
        # Without a Range the storage says it, to the door: see tests/test_door.py
        (get(default_storage.url("archive/gone.mp3"), **door, Range="bytes=0-"), 404),
        (get(url, **door, Range="bytes=5000-"), 416),
    ]
    late = time.time() + 2 * settings.FILE_LINK_SECONDS + 1
    monkeypatch.setattr(time, "time", lambda: late)
    refused.append((get(url, **door), 403))
    for r, status in refused:
        assert r.status_code == status
        assert not [name for name in r.headers if name.startswith("X-File")]


@pytest.mark.usefixtures("behind_the_door")
def test_a_whole_file_for_the_door_does_not_wait_for_the_storage(monkeypatch) -> None:
    url = default_storage.url(save("archive/song.mp3"))

    def away(*_: object) -> int:
        raise ConnectionError("The storage is away.")

    monkeypatch.setattr(default_storage, "size", away, raising=False)
    r = get(url, **{"X-Files-From": STORAGE})
    assert (r.status_code, r["X-File-Path"]) == (200, "/b/archive/song.mp3")
    # No part: the door must ask for all of it
    assert r["X-File-Range"] == ""


def withhold(song, admin) -> None:
    form = {"action": "admin_withhold_media", "_selected_action": [song.pk]}
    assert admin.post("/nimda/archive/mediastore/", form).status_code == 302


def close(song, admin) -> None:
    keeper = APIClient()
    keeper.force_authenticate(song.created_by)
    r = keeper.patch(f"/api/v1/archive/{song.uuid}/", {"is_public": "false"})
    assert r.status_code == 200


@pytest.mark.django_db
@pytest.mark.usefixtures("behind_the_door")
@pytest.mark.parametrize("part", [{}, {"Range": "bytes=0-"}])
@pytest.mark.parametrize("hide", [withhold, close])
def test_a_link_from_before_a_recording_was_hidden_works_until_its_end(
    monkeypatch, settings, admin_client, hide, part
) -> None:
    group = GroupFactory(is_public=True)
    song = MediaStoreFactory(
        group=group, created_by=UserFactory(), upload=save("archive/song.mp3")
    )
    group.users.add(song.created_by)
    page = f"/api/v1/archive/{song.uuid}/"
    old = urlsplit(get(page).json()["upload"]).path
    hide(song, admin_client)
    # A visitor gets no new link; the signature of the old one is still good
    assert get(page).status_code in (401, 403, 404)
    door = {"X-Files-From": STORAGE, **part}
    r = get(old, **door)
    assert (r.status_code, r["X-File-Path"]) == (200, "/b/archive/song.mp3")
    late = time.time() + 2 * settings.FILE_LINK_SECONDS + 1
    monkeypatch.setattr(time, "time", lambda: late)
    r = get(old, **door)
    assert r.status_code == 403
    assert not [name for name in r.headers if name.startswith("X-File")]


@pytest.mark.usefixtures("behind_the_door")
@pytest.mark.parametrize(
    ("switched_on", "door"),
    [(False, STORAGE), (True, None), (True, "http://another:9000")],
)
def test_without_a_door_that_can_fetch_it_the_file_comes_from_here(
    settings, switched_on, door
) -> None:
    settings.FILES_THROUGH_PROXY = switched_on
    url = default_storage.url(save("archive/song.mp3"))
    r = get(url, **({"X-Files-From": door} if door else {}))
    assert body(r) == CONTENT
    assert not [name for name in r.headers if name.startswith("X-File")]


def test_name_with_spaces_and_accents() -> None:
    name = save("archive/há de chorar #1?.mp3")
    assert body(get(default_storage.url(name))) == CONTENT


@pytest.mark.django_db
@pytest.mark.parametrize(
    ("stored", "expected"),
    [
        ("http://minio:9000/papadam/transcripts/a.vtt", "transcripts/a.vtt"),
        ("http://elsewhere/a.vtt", ""),
        ("", ""),
    ],
)
def test_old_transcript_links_become_names(stored: str, expected: str) -> None:
    media = MediaStoreFactory(transcript_name=stored)
    importlib.import_module(
        "papadapi.archive.migrations.0024_transcript_name"
    ).url_to_name(apps, None)
    media.refresh_from_db()
    assert media.transcript_name == expected
