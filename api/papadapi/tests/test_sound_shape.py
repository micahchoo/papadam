"""The shape of the sound: where people speak and where it is quiet."""

import subprocess
from unittest.mock import AsyncMock, patch

import pytest
from asgiref.sync import sync_to_async
from django.core.management import call_command

from papadapi.archive.models import MediaStore
from papadapi.archive.tasks import draw_sound
from papadapi.common import ffmpeg
from papadapi.conftest import MediaStoreFactory


def make(path, *options):
    command = ["ffmpeg", "-v", "error", *options, str(path)]
    subprocess.run(command, check=True, timeout=30)
    return str(path)


def tone(path, seconds):
    return make(path, "-f", "lavfi", "-i", f"sine=duration={seconds}")


async def test_quiet_and_loud_parts_can_be_told_apart(tmp_path):
    source = make(
        tmp_path / "a.wav", "-f", "lavfi",
        "-i", "sine=duration=4,volume=enable='lt(t,2)':volume=0",
    )  # fmt: skip
    shape = await ffmpeg.sound_shape(source)
    half = len(shape) // 2
    assert max(shape[: half - 1]) == 0
    assert min(shape[half + 1 : -1]) > 50


@pytest.mark.parametrize("seconds", [0.1, 1, 95])
async def test_the_shape_is_small_whatever_the_length(tmp_path, seconds):
    shape = await ffmpeg.sound_shape(tone(tmp_path / "a.wav", seconds))
    assert 1 <= len(shape) <= 200
    assert max(shape) == 100
    assert all(isinstance(bar, int) and 0 <= bar <= 100 for bar in shape)


async def test_silence_is_flat_and_not_an_error(tmp_path):
    source = make(tmp_path / "a.wav", "-f", "lavfi", "-i", "anullsrc", "-t", "1")
    assert set(await ffmpeg.sound_shape(source)) == {0}


async def test_a_file_without_sound_has_no_shape(tmp_path):
    source = make(tmp_path / "a.mp4", "-f", "lavfi", "-i", "testsrc=duration=1")
    assert await ffmpeg.sound_shape(source) == []


async def test_a_broken_file_is_an_error(tmp_path):
    (tmp_path / "a.mp3").write_bytes(b"no sound")
    with pytest.raises(ffmpeg.ConversionError):
        await ffmpeg.sound_shape(str(tmp_path / "a.mp3"))


@pytest.mark.django_db(transaction=True)
async def test_the_job_keeps_the_shape_with_the_recording(tmp_path):
    media = await sync_to_async(MediaStoreFactory)(file_extension="audio/wav")
    source = tone(tmp_path / "a.wav", 1)
    with patch("papadapi.archive.tasks.internal_url", return_value=source):
        await draw_sound({}, media.pk)
    await media.arefresh_from_db()
    assert max(media.sound_shape) == 100


@pytest.mark.django_db(transaction=True)
async def test_a_shape_that_fails_does_not_make_the_recording_fail():
    media = await sync_to_async(MediaStoreFactory)(file_extension="audio/wav")
    broken = AsyncMock(side_effect=subprocess.CalledProcessError(1, "ffmpeg"))
    with patch("papadapi.archive.tasks.sound_shape", broken):
        await draw_sound({}, media.pk)
    await media.arefresh_from_db()
    assert media.sound_shape == []


@pytest.mark.django_db
def test_older_recordings_get_their_shape_too():
    done = {"stream_name": "stream/x/main.m3u8", "file_extension": "audio/mpeg"}
    old = MediaStoreFactory(**done)
    MediaStoreFactory(**done, sound_shape=[1])
    MediaStoreFactory(**done, is_delete=True)
    with patch(
        "papadapi.archive.management.commands.convert_missing.enqueue_after"
    ) as enqueue:
        call_command("convert_missing")
    assert [c.args for c in enqueue.call_args_list] == [("draw_sound", old.pk)]
    assert MediaStore.objects.count() == 3
