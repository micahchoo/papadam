"""Lists that a person makes, and one file of them for a radio station."""

import json
import re
import subprocess

import pytest
from django.core.files.base import ContentFile
from django.core.files.storage import default_storage
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import connection
from django.test.utils import CaptureQueriesContext
from rest_framework.test import APIClient

from papadapi.archive import play_lists
from papadapi.archive.models import PlayList
from papadapi.conftest import GroupFactory, MediaStoreFactory, UserFactory

pytestmark = pytest.mark.django_db


def client_for(person=None):
    client = APIClient()
    if person:
        client.force_authenticate(person)
    client.person = person
    return client


@pytest.fixture
def asha():
    return client_for(UserFactory(first_name="Asha"))


@pytest.fixture
def songs():
    group = GroupFactory(is_public=True)
    return MediaStoreFactory.create_batch(
        3, group=group, file_extension="audio/mpeg"
    )


def make(client, recordings, **more):
    wanted = {"name": "Rain", "recordings": [str(r.uuid) for r in recordings], **more}
    return client.post("/api/v1/lists/", wanted, format="json")


def names(answer):
    return [r["name"] for r in answer.data["recordings"]]


def test_a_list_keeps_the_order_of_its_owner(asha, songs):
    a, b, c = songs
    made = make(asha, [c, a, c])
    assert names(made) == [c.name, a.name]
    address = f"/api/v1/lists/{made.data['uuid']}/"
    more = {"recordings": [str(b.uuid), str(a.uuid)]}
    assert asha.post(f"{address}add/", more, "json").data["count"] == 3
    assert names(asha.get(address)) == [c.name, a.name, b.name]
    changed = {"recordings": [str(b.uuid), str(c.uuid)]}
    assert names(asha.patch(address, changed, "json")) == [b.name, c.name]
    assert asha.get("/api/v1/lists/").data[0]["count"] == 2
    assert asha.delete(address).status_code == 204
    assert asha.get("/api/v1/lists/").data == []


def test_more_lists_do_not_take_more_trips(asha, songs):
    def trips():
        with CaptureQueriesContext(connection) as asked:
            answer = asha.get("/api/v1/lists/")
        return len(asked), {each["name"]: each["count"] for each in answer.data}

    make(asha, [], name="Empty")
    make(asha, songs, name="Full")
    make(client_for(UserFactory()), songs, name="Of another person")
    few, counts = trips()
    assert counts == {"Empty": 0, "Full": len(songs)}
    for n in range(8):
        make(asha, songs[:1], name=f"One {n}")
    many, counts = trips()
    assert len(counts) == 10
    assert many == few


def test_a_change_answers_in_short_only_to_who_asks_for_it(asha, songs):
    a, b, c = songs
    address = f"/api/v1/lists/{make(asha, songs).data['uuid']}/"
    turned = {"recordings": [str(m.uuid) for m in (c, b, a)]}
    long = asha.patch(address, {"recordings": [str(b.uuid), str(a.uuid)]}, "json")
    assert names(long) == [b.name, a.name]
    short = asha.patch(f"{address}?answer=short", turned, "json").data
    assert short == {
        "uuid": long.data["uuid"], "name": "Rain", "is_shared": False, "count": 3,
    }  # fmt: skip
    assert names(asha.get(address)) == [c.name, b.name, a.name]


def test_the_link_of_a_list_never_opens_a_closed_recording(asha, songs):
    group = GroupFactory(is_public=False)
    group.users.add(asha.person)
    secret = MediaStoreFactory(group=group)
    made = make(asha, [songs[0], secret])
    assert len(names(made)) == 2
    address = f"/api/v1/lists/{made.data['uuid']}/"
    assert client_for().get(address).status_code == 404
    asha.patch(address, {"is_shared": True}, "json")
    seen = client_for().get(address)
    assert names(seen) == [songs[0].name]
    assert (seen.data["mine"], seen.data["by"]) == (False, "Asha")


def test_nobody_changes_the_list_of_another_person(asha, songs):
    made = make(asha, songs, is_shared=True)
    address = f"/api/v1/lists/{made.data['uuid']}/"
    other = client_for(UserFactory())
    assert other.patch(address, {"name": "Mine"}, "json").status_code == 404
    assert other.delete(address).status_code == 404
    assert other.post(f"{address}programme/").status_code == 404
    assert client_for().patch(address, {"name": "Mine"}, "json").status_code == 401


def test_what_a_person_may_not_read_does_not_enter_their_list(asha):
    secret = MediaStoreFactory(group=GroupFactory(is_public=False))
    assert make(asha, [secret]).status_code == 400
    assert PlayList.objects.count() == 0, "half a list helps nobody"


def test_a_recording_that_is_closed_for_a_while_comes_back_to_its_list(asha, songs):
    a, b, c = songs
    address = f"/api/v1/lists/{make(asha, songs).data['uuid']}/"
    b.is_public = False
    b.save()
    moved = asha.patch(address, {"recordings": [str(c.uuid), str(a.uuid)]}, "json")
    assert names(moved) == [c.name, a.name]
    b.is_public = True
    b.save()
    assert names(asha.get(address)) == [c.name, a.name, b.name]


# ── The radio programme ───────────────────────────────────────────────────────


def tone(path, seconds, loud):
    source = ["-f", "lavfi", "-i", f"sine=440:duration={seconds}"]
    how = ["-af", f"volume={loud}dB"]
    command = ["ffmpeg", "-v", "error", "-y", *source, *how, str(path)]
    subprocess.run(command, check=True, timeout=30)
    return path.read_bytes()


def about(name, tmp_path):
    path = tmp_path / "made.mp3"
    path.write_bytes(default_storage.open(name).read())
    show = ["ffprobe", "-v", "error", "-show_format", "-of", "json", str(path)]
    seconds = json.loads(subprocess.check_output(show))["format"]["duration"]
    ear = ["ffmpeg", "-i", str(path), "-af", "ebur128", "-f", "null", "-"]
    said = subprocess.run(ear, capture_output=True, text=True, check=True).stderr
    return float(seconds), float(re.findall(r"I:\s+(-?[\d.]+) LUFS", said)[-1])


@pytest.fixture
def programme(asha, songs, tmp_path, monkeypatch):
    monkeypatch.setattr(play_lists, "enqueue", lambda name, *args: "job")
    for song, seconds, loud in zip(songs, (4, 5, 1), (-30, 0, 0), strict=True):
        song.upload = ContentFile(tone(tmp_path / "t.mp3", seconds, loud), "t.mp3")
        song.save()
    songs[2].file_extension = "image/png"
    songs[2].save()
    made = PlayList.objects.get(uuid=make(asha, songs).data["uuid"])
    voice = SimpleUploadedFile("v.wav", tone(tmp_path / "v.wav", 2, 0), "audio/wav")
    address = f"/api/v1/lists/{made.uuid}/"
    assert asha.post(f"{address}greeting/", {"greeting": voice}).status_code == 200
    assert asha.post(f"{address}programme/").data == {"job_id": "job"}
    play_lists.make_programme(made.pk)
    made.refresh_from_db()
    return made


def test_a_quiet_and_a_loud_recording_become_one_even_programme(
    asha, programme, tmp_path
):
    seconds, loudness = about(programme.programme.name, tmp_path)
    # Greeting and two sounds, each with a breath after it; the picture is silent
    assert seconds == pytest.approx(2 + 4 + 5 + 3, abs=0.5)
    assert loudness == pytest.approx(-23, abs=2.5)
    assert asha.get(f"/api/v1/lists/{programme.uuid}/").data["programme"]
    assert programme.programme.name in programme.stored(), "the backup must know it"


def test_a_voice_that_is_taken_away_leaves_the_programme_too(
    asha, programme, songs, django_capture_on_commit_callbacks
):
    name = programme.programme.name
    with django_capture_on_commit_callbacks(execute=True):
        songs[0].put_in_bin()
    programme.refresh_from_db()
    assert not programme.programme
    assert not default_storage.exists(name)


def test_a_list_of_pictures_makes_no_programme(asha, songs):
    for song in songs:
        song.file_extension = "image/png"
        song.save()
    uuid = make(asha, songs).data["uuid"]
    assert asha.post(f"/api/v1/lists/{uuid}/programme/").status_code == 400
