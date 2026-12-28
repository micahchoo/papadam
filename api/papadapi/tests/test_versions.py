"""Other versions of a recording: who may make them, and what goes along."""

import json
import subprocess
from uuid import UUID

import pytest
from django.core.files.base import ContentFile
from django.core.files.storage import default_storage
from rest_framework.test import APIClient

from papadapi.archive import versions
from papadapi.archive.models import MediaStore
from papadapi.common.models import Membership
from papadapi.conftest import GroupFactory, MediaStoreFactory, TagFactory, UserFactory

pytestmark = pytest.mark.django_db


@pytest.fixture
def jobs(monkeypatch):
    queued = []
    monkeypatch.setattr(
        versions, "enqueue", lambda name, *args: queued.append((name, *args)) or "job"
    )
    monkeypatch.setattr(versions, "start_conversion", lambda media: None)
    return queued


@pytest.fixture
def keeper():
    group = GroupFactory(is_public=True)
    person = UserFactory()
    group.users.add(person, through_defaults={"role": Membership.Role.KEEPER})
    client = APIClient()
    client.force_authenticate(person)
    client.person, client.group = person, group
    return client


@pytest.fixture
def song(keeper, tmp_path, monkeypatch):
    path = tmp_path / "song.mp3"
    tone = ["-f", "lavfi", "-i", "sine=440:duration=8"]
    subprocess.run(["ffmpeg", "-v", "error", *tone, str(path)], check=True, timeout=30)
    song = MediaStoreFactory(
        group=keeper.group, name="Song of Sita", speaker="Sita", happened="1974",
        description="Sita sings", file_extension="audio/mpeg", warning="A death",
    )  # fmt: skip
    song.upload = ContentFile(path.read_bytes(), name="sita.mp3")
    song.save()
    song.tags.add(TagFactory(name="rain"))
    monkeypatch.setattr(versions, "internal_url", lambda field: str(path))
    return song


def url(media, what):
    return f"/api/v1/archive/{media.uuid}/{what}/"


def test_a_clean_version_stands_beside_the_original(keeper, song, jobs):
    before = song.upload.name
    assert keeper.post(url(song, "clean-sound")).data == {"job_id": "job"}
    versions.make_clean(*jobs[0][1:])
    data = keeper.get(f"/api/v1/archive/{song.uuid}/").data
    assert data["clean_sound"]
    song.refresh_from_db()
    assert song.upload.name == before
    name = song.clean_sound.name
    assert default_storage.exists(name)
    assert name in song.stored(), "the backup must know the file"

    assert keeper.delete(url(song, "clean-sound")).status_code == 204
    song.refresh_from_db()
    assert not song.clean_sound


def test_a_hidden_voice_takes_nothing_along_that_names_the_speaker(keeper, song, jobs):
    r = keeper.post(url(song, "hide-voice"), {"name": "A song", "close_original": True})
    assert r.status_code == 200
    song.refresh_from_db()
    assert song.is_public is False, "the original closes at once, not after the work"
    versions.make_hidden(*jobs[0][1:])
    new = MediaStore.objects.get(uuid=UUID(r.data["uuid"]))
    assert (new.name, new.is_public, new.warning) == ("A song", True, "A death")
    assert (new.happened, [t.name for t in new.tags.all()]) == ("1974", ["rain"])
    assert new.upload.name != song.upload.name
    seen = json.dumps(APIClient().get(f"/api/v1/archive/{new.uuid}/").data, default=str)
    assert "sita" not in seen.lower()


def test_a_closed_original_gives_a_closed_copy(keeper, song, jobs):
    song.is_public = False
    song.save()
    form = {"name": "x", "close_original": False}
    r = keeper.post(url(song, "hide-voice"), form)
    versions.make_hidden(*jobs[0][1:])
    assert MediaStore.objects.get(uuid=r.data["uuid"]).is_public is False


def test_only_its_author_and_keepers_change_a_recording(song, jobs):
    contributor, client = UserFactory(), APIClient()
    song.group.users.add(contributor)
    client.force_authenticate(contributor)
    chapters = {"chapters": [{"start": 0, "name": "x"}]}
    assert client.post(url(song, "clean-sound")).status_code == 403
    assert client.post(url(song, "hide-voice"), {"name": "x"}).status_code == 403
    assert client.put(url(song, "chapters"), chapters, "json").status_code == 403
    assert not jobs


# ── A short part ──────────────────────────────────────────────────────────────


def test_every_listener_can_take_a_short_part(song):
    r = APIClient().post(url(song, "clip"), {"start": 2, "seconds": 3})
    assert r.status_code == 200
    assert r["Content-Type"] == "audio/mp4"
    assert b"ftyp" in b"".join(r.streaming_content)[:12]


@pytest.mark.parametrize(
    "bad",
    [
        {"start": 2, "seconds": 61},
        {"start": -1, "seconds": 5},
        {"start": "nan", "seconds": 5},
        {"start": 2, "seconds": "nan"},
        {"start": 500, "seconds": 5},
        {},
    ],
)
def test_a_wrong_part_is_refused(song, bad):
    assert APIClient().post(url(song, "clip"), bad).status_code == 400


def test_a_closed_recording_gives_no_part(song):
    song.is_public = False
    song.save()
    r = APIClient().post(url(song, "clip"), {"start": 2, "seconds": 3})
    assert r.status_code == 404


@pytest.mark.parametrize(
    ("asked", "opened"), [("12", "?t=12"), ("", ""), ('"><script>', ""), ("१२", "")]
)
def test_a_shared_link_opens_at_a_second(song, asked, opened):
    page = APIClient().get(f"/api/v1/share/media/{song.uuid}/", {"t": asked})
    assert f'/media/{song.uuid}{opened}"' in page.content.decode()


# ── Chapters ──────────────────────────────────────────────────────────────────


def test_chapters_stand_in_their_order_and_go_along_with_a_copy(keeper, song):
    sent = [
        {"start": 30.04, "name": " The flood ", "picture": "🌧️"},
        {"start": 0, "name": "The song"},
    ]
    r = keeper.put(url(song, "chapters"), {"chapters": sent}, "json")
    assert r.data["chapters"] == [
        {"start": 0, "name": "The song", "picture": ""},
        {"start": 30, "name": "The flood", "picture": "🌧️"},
    ]
    where = {"from_group": song.group.pk, "to_group": song.group.pk}
    copy = keeper.put(f"/api/v1/archive/copy/{song.uuid}/", where)
    assert copy.data["chapters"] == r.data["chapters"]
    assert keeper.put(url(song, "chapters"), {"chapters": []}, "json").data[
        "chapters"
    ] == []


@pytest.mark.parametrize(
    "bad",
    [
        None,
        "x",
        [1],
        [{"start": "1", "name": "x"}],
        [{"start": True, "name": "x"}],
        [{"start": -1, "name": "x"}],
        [{"start": 1, "name": " "}],
        [{"start": 1, "name": "x" * 101}],
        [{"start": 1, "name": "x", "picture": "<b>"}],
        [{"start": 1, "name": "x"}, {"start": 1.01, "name": "y"}],
        [{"start": n, "name": "x"} for n in range(101)],
    ],
)
def test_wrong_chapters_change_nothing(keeper, song, bad):
    r = keeper.put(url(song, "chapters"), {"chapters": bad}, "json")
    assert r.status_code == 400
    song.refresh_from_db()
    assert song.chapters == []
