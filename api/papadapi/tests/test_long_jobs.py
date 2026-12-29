"""Work of hours keeps no recording waiting, and does not meet its own kind."""

import asyncio
import threading
from unittest.mock import AsyncMock, patch

import pytest
from asgiref.sync import sync_to_async
from django.core.files.base import ContentFile
from django.core.files.storage import default_storage

from papadapi.archive.tasks import (
    clean_sound_task,
    convert_to_hls_audio,
    fetch_link_task,
    hide_faces_task,
    hide_voice_task,
    programme_task,
)
from papadapi.common.bin import erase_at_once
from papadapi.common.proof import prove_files
from papadapi.common.tasks import back_up_nightly, erase_daily, prove_nightly
from papadapi.conftest import MediaStoreFactory

ARCHIVE = "papadapi.archive.tasks."
COMMON = "papadapi.common.tasks."
# The work behind each job, and what the queue gives it
NIGHT = [
    (back_up_nightly, COMMON + "back_up", ()),
    (prove_nightly, COMMON + "prove_files", ()),
    (erase_daily, COMMON + "erase_due", ()),
]
MEDIA: list[tuple] = [
    (clean_sound_task, ARCHIVE + "make_clean", (1,)),
    (programme_task, ARCHIVE + "make_programme", (1,)),
    (fetch_link_task, ARCHIVE + "fetch_link", ("", "", 1, "", "")),
    (hide_voice_task, ARCHIVE + "make_hidden", (1, "", "", "", False)),
    (hide_faces_task, ARCHIVE + "make_faceless", (1, "", "", "", False, [])),
]


def pair(first, second):
    return pytest.param(first, second, id=f"{first[0].__name__}-{second[0].__name__}")


class Work:
    """Goes on until the test ends it, as an ffmpeg of an hour does."""

    def __init__(self):
        self.began, self.may_end = threading.Event(), threading.Event()

    def __call__(self, *args):
        self.began.set()
        assert self.may_end.wait(20)
        return 0


@pytest.fixture(autouse=True)
def _a_folder_for_the_backup(settings, tmp_path):
    settings.BACKUP_DIR = str(tmp_path)


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("job", [*NIGHT, *MEDIA], ids=lambda job: job[0].__name__)
async def test_a_recording_gets_ready_during_long_work(job, tmp_path):
    task, work_of, args = job
    media = await sync_to_async(MediaStoreFactory)(file_extension="audio/mpeg")
    work = Work()
    with (
        patch(work_of, work),
        patch(ARCHIVE + "internal_url", return_value="x"),
        patch(ARCHIVE + "audio_streams", AsyncMock()),
        patch(ARCHIVE + "upload_hls_folder", AsyncMock()),
        patch(ARCHIVE + "sound_shape", AsyncMock(return_value=[])),
    ):
        long = asyncio.create_task(task({}, *args))
        try:
            assert await asyncio.to_thread(work.began.wait, 5)
            short = asyncio.create_task(convert_to_hls_audio({}, media.pk, tmp_path))
            done, _ = await asyncio.wait([short], timeout=5)
        finally:
            work.may_end.set()
            await long
            await short
        assert done
    await media.arefresh_from_db()
    assert media.stream_name


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize(
    ("first", "second"),
    [
        pair(NIGHT[0], NIGHT[2]),  # an erased file would be missing in the backup
        pair(NIGHT[2], NIGHT[1]),
        pair(NIGHT[0], NIGHT[0]),  # the first had no more time, but its thread goes on
        pair(MEDIA[4], MEDIA[0]),  # both need memory and disk
    ],
)
async def test_two_of_a_kind_wait_for_each_other(first, second):
    works = [Work(), Work()]
    with patch(first[1], works[0]):
        one = asyncio.create_task(first[0]({}, *first[2]))
        assert await asyncio.to_thread(works[0].began.wait, 5)
        with patch(second[1], works[1]):
            if first is second:
                one.cancel()
            two = asyncio.create_task(second[0]({}, *second[2]))
            assert not await asyncio.to_thread(works[1].began.wait, 0.5)
            works[0].may_end.set()
            assert await asyncio.to_thread(works[1].began.wait, 5)
            works[1].may_end.set()
            await asyncio.gather(one, two, return_exceptions=True)


@pytest.mark.django_db(transaction=True)
def test_what_is_erased_while_the_proof_reads_is_not_reported():
    recordings = [
        MediaStoreFactory(upload=ContentFile(b"song", f"{n}.mp3")) for n in "abc"
    ]
    lost, taken, _ = sorted(recordings, key=lambda media: media.upload.name)
    default_storage.delete(lost.upload.name)
    look = default_storage.exists

    def erased_meanwhile(name):
        if name == lost.upload.name:  # the proof reads in the order of the names
            taken.delete()
            erase_at_once(taken.upload.name)
        return look(name)

    with patch.object(default_storage, "exists", erased_meanwhile):
        assert prove_files() == 1  # only the one that is really lost
