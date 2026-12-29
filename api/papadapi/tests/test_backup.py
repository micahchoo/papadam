"""The nightly backup. Postgres itself is replaced: see the note at _database."""

import json
from contextlib import contextmanager
from datetime import timedelta
from unittest.mock import patch

import pytest
from django.core.files.base import ContentFile
from django.core.files.storage import default_storage
from django.utils import timezone

from papadapi.annotate.models import Annotation
from papadapi.archive.models import MediaStore
from papadapi.common import backup
from papadapi.common.stored_files import file_names
from papadapi.conftest import AnnotationFactory, MediaStoreFactory

pytestmark = pytest.mark.django_db
NOW = timezone.now()


@pytest.fixture(autouse=True)
def _database():
    """The dump is a stub and "comes back" as the same database.

    The real programs are not on every computer; deploy/try-backup.sh runs them.
    """

    @contextmanager
    def restored(_dump):
        yield "default"

    with (
        patch.object(backup, "dump", lambda target: target.write_bytes(b"dump")),
        patch.object(backup, "restored", restored),
        patch.object(backup, "load"),
    ):
        yield


@pytest.fixture
def media():
    media = MediaStoreFactory()
    name = default_storage.save(f"archive/{media.uuid}.mp3", ContentFile(b"song"))
    MediaStore.objects.filter(pk=media.pk).update(
        upload=name, stream_name=f"stream/{media.uuid}/main.m3u8"
    )
    note = AnnotationFactory(media_reference_id=str(media.uuid), group=media.group)
    folder = f"annotate/audio/{note.pk}"
    playlist = default_storage.save(f"{folder}/a.m3u8", ContentFile(b"list"))
    default_storage.save(f"{folder}/a0.ts", ContentFile(b"sound"))
    Annotation.objects.filter(pk=note.pk).update(annotation_audio=playlist)
    media.refresh_from_db()
    return media


def saved(folder):
    root = folder / "files"
    return {str(p.relative_to(root)) for p in root.rglob("*") if p.is_file()}


def last(folder):
    return json.loads((folder / "last.json").read_text())


def test_every_file_is_saved_also_all_pieces_of_a_note(tmp_path, media):
    backup.back_up(tmp_path)
    names = saved(tmp_path)
    assert (tmp_path / "files" / media.upload.name).read_bytes() == b"song"
    assert {n.rsplit(".")[-1] for n in names} == {"mp3", "m3u8", "ts"}
    assert last(tmp_path)["ok"] is True


def test_a_recording_without_its_file_makes_the_backup_fail_loudly(tmp_path, media):
    backup.back_up(tmp_path, NOW - timedelta(days=1))
    default_storage.delete(media.upload.name)
    (tmp_path / "files" / media.upload.name).unlink()
    with pytest.raises(backup.BackupError, match="not in the storage"):
        backup.back_up(tmp_path, NOW)
    assert last(tmp_path)["ok"] is False
    assert len(backup.nights(tmp_path)) == 1  # the good one stays


@pytest.fixture
def people_work(media):
    """While the backup copies its first file, a person replaces the cover."""
    old = default_storage.save("cover/old.jpg", ContentFile(b"old"))
    MediaStore.objects.filter(pk=media.pk).update(cover=old)
    opened = []
    real = default_storage.open

    def open_(name, *args):
        if not opened:
            new = default_storage.save("cover/new.jpg", ContentFile(b"new"))
            MediaStore.objects.filter(pk=media.pk).update(cover=new)
            default_storage.delete(old)
        opened.append(name)
        return real(name, *args)

    with patch.object(default_storage, "open", open_):
        yield opened


def test_a_cover_replaced_during_the_backup_does_not_stop_it(
    tmp_path, media, people_work
):
    assert backup.back_up(tmp_path)["ok"] is True
    night = backup.nights(tmp_path)[-1]
    # The database of that night names no file that the backup lacks
    names = json.loads((night / "files.json").read_text()).keys()
    assert names == saved(tmp_path) == file_names()
    media.refresh_from_db()
    assert media.cover.name in names
    copied = [name for name in people_work if name in names]
    assert len(copied) == len(set(copied))  # a new try does not copy it again


def test_a_lost_file_is_reported_also_when_people_work(tmp_path, media, people_work):
    default_storage.delete(media.upload.name)
    with pytest.raises(backup.BackupError, match=media.upload.name):
        backup.back_up(tmp_path)
    assert last(tmp_path)["ok"] is False


def test_a_site_that_never_rests_gives_an_error_and_not_an_endless_backup(
    tmp_path, media
):
    def replaced_again(name, *args):
        MediaStore.objects.filter(pk=media.pk).update(upload=f"{name}+")
        raise FileNotFoundError(name)

    with (
        patch.object(default_storage, "open", replaced_again),
        pytest.raises(backup.BackupError, match="not in the storage"),
    ):
        backup.back_up(tmp_path)
    assert backup.nights(tmp_path) == []


def test_rows_that_do_not_come_back_make_it_fail(tmp_path, media):
    real = backup._counts
    answers = iter([{"MediaStore": 5}, {"MediaStore": 6}, {"MediaStore": 4}])
    with (
        patch.object(backup, "_counts", lambda using: next(answers)),
        pytest.raises(backup.BackupError, match="MediaStore"),
    ):
        backup.back_up(tmp_path)
    assert real("default")["MediaStore"] == 1


def test_a_file_is_fetched_once_but_a_decayed_one_again(tmp_path, media):
    backup.back_up(tmp_path, NOW)
    copy = tmp_path / "files" / media.upload.name
    copy.write_bytes(b"rot!")
    with patch.object(backup, "_fetch", wraps=backup._fetch) as fetch:
        for day in range(1, backup.KEEP_DAYS + 1):  # each file has its turn once
            backup.back_up(tmp_path, NOW + timedelta(days=day))
    assert [call.args[0] for call in fetch.call_args_list] == [media.upload.name]
    assert copy.read_bytes() == b"song"


def test_erased_things_leave_the_backup_after_thirty_days(tmp_path, media):
    name = media.upload.name
    backup.back_up(tmp_path, NOW)
    MediaStore.objects.all().delete()
    backup.back_up(tmp_path, NOW + timedelta(days=30))
    assert name in saved(tmp_path)
    backup.back_up(tmp_path, NOW + timedelta(days=31))
    assert name not in saved(tmp_path)


def test_a_name_cannot_lead_out_of_the_folder(tmp_path, media):
    MediaStore.objects.filter(pk=media.pk).update(transcript_name="../../outside.vtt")
    with pytest.raises(backup.BackupError, match="unsafe"):
        backup.back_up(tmp_path / "in")


def test_an_empty_site_gets_everything_back(tmp_path, media):
    backup.back_up(tmp_path)
    name = media.upload.name
    MediaStore.objects.all().delete()
    Annotation.objects.all().delete()
    default_storage.delete(name)
    backup.bring_back(tmp_path, backup.nights(tmp_path)[-1])
    assert default_storage.open(name).read() == b"song"


def test_a_site_with_recordings_is_never_overwritten(tmp_path, media):
    backup.back_up(tmp_path)
    with pytest.raises(backup.BackupError, match="empty"):
        backup.bring_back(tmp_path, backup.nights(tmp_path)[-1])
    backup.load.assert_not_called()


def test_a_restore_can_run_again_when_a_file_did_not_arrive(tmp_path, media):
    backup.back_up(tmp_path)
    name = media.upload.name
    MediaStore.objects.all().delete()
    Annotation.objects.all().delete()
    default_storage.delete(name)
    night = backup.nights(tmp_path)[-1]
    with (
        patch.object(default_storage, "save", side_effect=OSError("away")),
        pytest.raises(OSError, match="away"),
    ):
        backup.bring_back(tmp_path, night)
    backup.load.assert_not_called()  # else the site is not empty any more
    backup.bring_back(tmp_path, night)
    assert default_storage.open(name).read() == b"song"


def test_a_damaged_backup_is_refused_before_anything_changes(tmp_path, media):
    backup.back_up(tmp_path)
    MediaStore.objects.all().delete()
    Annotation.objects.all().delete()
    (tmp_path / "files" / media.upload.name).write_bytes(b"rot!")
    with pytest.raises(backup.BackupError, match="damaged"):
        backup.bring_back(tmp_path, backup.nights(tmp_path)[-1])
    backup.load.assert_not_called()
