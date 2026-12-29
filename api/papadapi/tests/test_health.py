"""What the administrator sees about the site."""

import json
from datetime import timedelta
from unittest.mock import patch

import pytest
from django.utils import timezone
from rest_framework.test import APIClient

from papadapi import health
from papadapi.archive.models import MediaStore
from papadapi.conftest import MediaStoreFactory, UserFactory

pytestmark = pytest.mark.django_db
URL = "/api/v1/health-report/"


@pytest.fixture
def report():
    client = APIClient()
    client.force_authenticate(UserFactory(is_superuser=True))
    return lambda: {row["name"]: row for row in client.get(URL).data}


def test_only_an_administrator_sees_it():
    client = APIClient()
    assert client.get(URL).status_code in (401, 403)
    client.force_authenticate(UserFactory())
    assert client.get(URL).status_code == 403


def test_one_broken_part_does_not_hide_the_others(report):
    # The tests have no Redis, so the worker is away here
    seen = report()
    assert seen["worker"]["state"] == "bad"
    assert seen["storage"]["state"] == "good"
    assert set(seen) == set(health._CHECKS)


def test_counts_the_recordings_that_need_help(report):
    assert report()["conversions"]["state"] == "good"
    media = MediaStoreFactory(file_extension="audio/mpeg")
    failed = MediaStore.ProcessingStatus.PROCESSING_ERROR
    MediaStore.objects.filter(pk=media.pk).update(media_processing_status=failed)
    assert (report()["conversions"]["state"], report()["conversions"]["number"]) == (
        "bad",
        1,
    )


@pytest.mark.parametrize(
    ("hours", "ok", "state"),
    [(5, True, "good"), (5, False, "bad"), (40, True, "bad"), (None, True, "bad")],
)
def test_an_old_or_failed_backup_is_bad(report, tmp_path, settings, hours, ok, state):
    settings.BACKUP_DIR = str(tmp_path)
    if hours:
        at = (timezone.now() - timedelta(hours=hours)).isoformat()
        (tmp_path / "last.json").write_text(json.dumps({"at": at, "ok": ok}))
    assert report()["backup"]["state"] == state


def test_a_backup_that_is_not_complete_names_the_recordings(
    report, tmp_path, settings
):
    settings.BACKUP_DIR = str(tmp_path)
    lost = MediaStoreFactory(name="Harvest song", is_public=True)
    MediaStore.objects.filter(pk=lost.pk).update(upload="archive/lost.mp3")
    MediaStoreFactory(name="Safe song", is_public=True)
    missing = ["archive/lost.mp3", "cover/lost.jpg"]
    end = {"at": timezone.now().isoformat(), "ok": False, "missing": missing}
    (tmp_path / "last.json").write_text(json.dumps(end))
    row = report()["backup"]
    assert (row["state"], row["number"]) == ("bad", len(missing))
    assert len(row["items"]) == 1
    # A failure of an older kind has no such list
    (tmp_path / "last.json").write_text(json.dumps({**end, "missing": []}))
    assert "number" not in report()["backup"]


def test_no_backup_folder_is_off_and_not_good(report):
    assert report()["backup"]["state"] == "off"


def test_an_almost_full_disk_is_bad(report):
    with patch("papadapi.common.disk.shutil.disk_usage") as usage:
        usage.return_value.total, usage.return_value.free = 100, 9
        assert report()["disk"]["state"] == "bad"
