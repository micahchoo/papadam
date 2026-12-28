"""The files stay what people sent, and an almost full disk is said in time."""

from datetime import timedelta
from unittest.mock import patch
from uuid import uuid4

import pytest
from django.core.files.base import ContentFile
from django.core.files.storage import default_storage
from django.utils import timezone
from rest_framework.test import APIClient

from papadapi.common.models import FileProof
from papadapi.common.proof import DAYS, prove_files
from papadapi.conftest import GroupFactory, MediaStoreFactory, UserFactory

pytestmark = pytest.mark.django_db

NOW = timezone.now()


def client_for(person=None):
    client = APIClient()
    if person:
        client.force_authenticate(person)
    return client


@pytest.fixture
def song():
    media = MediaStoreFactory(group=GroupFactory(name="Songs"), name="Song")
    media.upload = ContentFile(uuid4().bytes, name="song.mp3")
    media.save()
    return media


def overwrite(media, content):
    with default_storage.open(media.upload.name, "wb") as f:
        f.write(content)


def report(admin):
    rows = client_for(admin).get("/api/v1/health-report/").data
    return next(r for r in rows if r["name"] == "files")


def test_within_a_month_every_change_is_found(song):
    admin = UserFactory(is_superuser=True)
    assert report(admin)["state"] == "off"
    assert prove_files(NOW) == 0
    assert report(admin) == {"name": "files", "state": "good", "number": 1}
    original = song.upload.read()
    overwrite(song, original[:-1] + b"?")
    nights = [prove_files(NOW + timedelta(days=d)) for d in range(1, DAYS + 1)]
    assert nights[-1] == 1
    # From the night it was found it stays bad, and is looked at each night
    assert nights == sorted(nights)
    found = report(admin)
    assert (found["state"], found["number"]) == ("bad", 1)
    assert found["items"][0]["recording"] == "Song"

    overwrite(song, original)
    assert prove_files(NOW + timedelta(days=DAYS + 1)) == 0


def test_a_file_that_is_gone_is_found_and_an_erased_one_is_forgotten(song):
    prove_files(NOW)
    default_storage.delete(song.upload.name)
    assert prove_files(NOW + timedelta(days=DAYS + 1)) == 1
    assert FileProof.objects.get().state == "missing"
    song.delete()
    assert prove_files(NOW + timedelta(days=DAYS + 2)) == 0
    assert not FileProof.objects.exists()


def test_when_the_storage_is_away_no_file_is_called_damaged(song):
    prove_files(NOW)
    with (
        patch.object(default_storage, "exists", side_effect=OSError("away")),
        pytest.raises(OSError, match="away"),
    ):
        prove_files(NOW + timedelta(days=DAYS + 1))
    assert FileProof.objects.get().state == "good"


def test_who_can_hear_a_recording_can_see_its_proof(song):
    url = f"/api/v1/archive/{song.uuid}/proof/"
    assert client_for().get(url).data == {"proof": None}
    prove_files(NOW)
    proof = client_for().get(url).data["proof"]
    assert (proof["size"], proof["state"], len(proof["sha256"])) == (16, "good", 64)
    song.is_public = False
    song.save()
    assert client_for().get(url).status_code == 404


def test_a_full_disk_names_the_largest_but_not_what_is_closed():
    admin = UserFactory(is_superuser=True)
    closed = GroupFactory(is_public=False, name="Closed songs")
    MediaStoreFactory(group=closed, name="Secret", orig_size=900)
    MediaStoreFactory(name="Open", orig_size=800)
    client = client_for(admin)
    with patch("papadapi.common.disk.shutil.disk_usage") as usage:
        usage.return_value.total, usage.return_value.free = 100, 19
        rows = client.get("/api/v1/health-report/").data
        disk = next(r for r in rows if r["name"] == "disk")
        assert (disk["state"], disk["number"]) == ("bad", 19)
        secret, open_one = disk["items"]
        assert (secret["recording"], secret["link"]) == ("", "")
        assert (secret["collection"], secret["size"]) == ("Closed songs", 900)
        assert open_one["recording"] == "Open"
        assert client.get("/api/v1/news/").data["disk_free"] == 19
        other = client_for(UserFactory()).get("/api/v1/news/").data
        assert other["disk_free"] is None
        usage.return_value.free = 21
        assert client.get("/api/v1/news/").data["disk_free"] is None
