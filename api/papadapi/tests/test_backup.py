"""The nightly backup. Postgres itself is replaced: see the note at _database."""

import json
import uuid
from contextlib import contextmanager
from datetime import timedelta
from unittest.mock import patch

import pytest
from django.core.files.base import ContentFile
from django.core.files.storage import default_storage
from django.core.management import call_command
from django.core.management.base import CommandError
from django.utils import timezone

from papadapi.annotate.models import Annotation
from papadapi.archive.models import MediaStore
from papadapi.common import backup
from papadapi.common.management.commands.backup import LOST_FILES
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
    if default_storage.exists(folder):  # a note of another test had the same number
        for name in default_storage.listdir(folder)[1]:
            default_storage.delete(f"{folder}/{name}")
    voice = f"{folder}/{uuid.uuid4().hex[:8]}_"  # as the transcoder names it
    playlist = default_storage.save(f"{voice}.m3u8", ContentFile(b"list"))
    default_storage.save(f"{voice}0.ts", ContentFile(b"sound"))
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


def in_newest(folder):
    return json.loads((backup.nights(folder)[-1] / "files.json").read_text()).keys()


def test_a_lost_file_is_named_and_everything_else_is_kept(tmp_path, media):
    lost = media.upload.name
    default_storage.delete(lost)
    with pytest.raises(backup.BackupError, match=lost):
        backup.back_up(tmp_path)
    assert last(tmp_path)["ok"] is False
    assert last(tmp_path)["missing"] == [lost]
    # The database, and each file that is there
    assert (backup.nights(tmp_path)[-1] / "database.dump").exists()
    assert in_newest(tmp_path) == saved(tmp_path) == file_names() - {lost}


def ending(folder):
    """What scripts/update.sh gets from the command."""
    with pytest.raises(CommandError) as failed:
        call_command("backup", str(folder))
    return failed.value.returncode


@pytest.fixture
def lost(media):
    name = media.upload.name
    default_storage.delete(name)
    return name


def test_only_lost_files_have_an_ending_of_their_own(tmp_path, lost):
    assert ending(tmp_path) == LOST_FILES
    assert LOST_FILES not in (0, 1, 2)  # those of Python and of Django


def test_a_disk_that_is_full_does_not_look_like_a_lost_file(tmp_path, media):
    real = backup._fetch

    def full(name, path):
        if name == media.upload.name:
            raise OSError("No space left on device")
        return real(name, path)

    with patch.object(backup, "_fetch", full):
        assert ending(tmp_path) == 1


def test_a_storage_that_goes_away_does_not_look_like_lost_files(tmp_path, lost):
    with patch.object(default_storage, "exists", side_effect=OSError("away")):
        assert ending(tmp_path) == 1


def test_an_empty_storage_does_not_look_like_lost_files(tmp_path, media):
    backup.back_up(tmp_path, NOW - timedelta(days=1))
    new = "archive/new.mp3"  # so that this backup misses something
    MediaStore.objects.filter(pk=media.pk).update(transcript_name=new)
    for name in saved(tmp_path):  # a disk that is not mounted, or a new empty one
        default_storage.delete(name)
    assert ending(tmp_path) == 1
    assert last(tmp_path)["missing"] == [new]


def test_a_failed_dump_does_not_look_like_lost_files(tmp_path, lost):
    with patch.object(backup, "dump", side_effect=backup.BackupError("pg_dump")):
        assert ending(tmp_path) == 1


def test_a_file_that_comes_back_makes_the_next_backup_whole(tmp_path, media):
    lost = media.upload.name
    default_storage.delete(lost)
    with pytest.raises(backup.BackupError):
        backup.back_up(tmp_path, NOW)
    default_storage.save(lost, ContentFile(b"song"))
    backup.back_up(tmp_path, NOW + timedelta(days=1))
    assert last(tmp_path)["ok"] is True
    assert lost in in_newest(tmp_path)


def test_what_a_backup_has_stays_when_the_storage_loses_it(tmp_path, media):
    backup.back_up(tmp_path, NOW)
    whole = in_newest(tmp_path)
    for name in whole:  # also every piece of the voice note
        default_storage.delete(name)
    for day in range(1, backup.KEEP_DAYS + 3):
        backup.back_up(tmp_path, NOW + timedelta(days=day))
    assert in_newest(tmp_path) == saved(tmp_path) == whole


def test_a_lost_voice_note_is_named(tmp_path, media):
    voice = Annotation.objects.get().annotation_audio.name
    folder = voice.rpartition("/")[0]
    for name in default_storage.listdir(folder)[1]:
        default_storage.delete(f"{folder}/{name}")
    with pytest.raises(backup.BackupError, match=voice):
        backup.back_up(tmp_path)


def test_the_old_voice_of_a_note_leaves_the_backup(tmp_path, media):
    note = Annotation.objects.get()
    folder = note.annotation_audio.name.rpartition("/")[0]
    backup.back_up(tmp_path, NOW)
    old = {name for name in saved(tmp_path) if name.startswith(folder)}
    for name in old:
        default_storage.delete(name)
    new = default_storage.save(f"{folder}/b.m3u8", ContentFile(b"list"))
    Annotation.objects.filter(pk=note.pk).update(annotation_audio=new)
    backup.back_up(tmp_path, NOW + timedelta(days=31))
    assert {n for n in saved(tmp_path) if n.startswith(folder)} == {new}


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
        pytest.raises(backup.BackupError, match="Not complete"),
    ):
        backup.back_up(tmp_path)
    assert len(backup.nights(tmp_path)) == 1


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
