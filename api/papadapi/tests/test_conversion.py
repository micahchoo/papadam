"""Conversion of real files with the real ffmpeg."""

import asyncio
import contextlib
import os
import subprocess
import threading
from datetime import timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from itertools import pairwise
from pathlib import Path
from unittest.mock import AsyncMock, patch

import pytest
import structlog
from arq import Retry
from django.utils import timezone

from papadapi.archive.conversion import conversion_failed
from papadapi.archive.tasks import convert_to_hls, convert_to_hls_audio
from papadapi.common import ffmpeg
from papadapi.common.sound_tools import short_part
from papadapi.conftest import MediaStoreFactory
from papadapi.events import views as events

TONE = "-f lavfi -i sine=duration=2"


def make(folder, name, options):
    path = folder / name
    subprocess.run(
        ["ffmpeg", "-v", "error", *options.split(), str(path)], check=True, timeout=30
    )
    return str(path)


def picture(options):
    return f"-f lavfi -i testsrc=duration=1:rate=5:{options} -pix_fmt yuv420p"


def size_of(playlist):
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
         "stream=width,height", "-of", "csv=s=x:p=0", str(playlist)],
        check=True, capture_output=True, text=True, timeout=30,
    ).stdout.split()[0].strip("x")  # fmt: skip
    return tuple(map(int, out.split("x")))


def about(playlist):
    return subprocess.run(
        ["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
         "stream=profile,height", "-of", "json", str(playlist)],
        check=True, capture_output=True, text=True, timeout=30,
    ).stdout  # fmt: skip


def first_stream(playlist):
    """What ffmpeg, as a player, finds first in the playlist"""
    return subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "stream=codec_type",
         "-of", "csv=p=0", str(playlist)],
        check=True, capture_output=True, text=True, timeout=30,
    ).stdout.split()[0].strip(",")  # fmt: skip


@pytest.mark.parametrize(
    ("name", "options", "expected"),
    [
        ("browser.webm", f"{TONE} -c:a libopus -f webm", {"64k", "128k"}),
        ("old-phone.mp3", f"{TONE} -b:a 24k -ar 16000", {"64k"}),
        ("studio.mp3", f"{TONE} -b:a 320k", {"64k", "128k", "256k"}),
    ],
)
async def test_every_sound_gets_streams(tmp_path, name, options, expected):
    source = make(tmp_path, name, options)
    out = tmp_path / "out"
    out.mkdir()
    await ffmpeg.audio_streams(source, str(out))
    made = out.glob("stream_*.m3u8")
    assert {p.stem.removeprefix("stream_") for p in made} == expected
    main = (out / ffmpeg.MAIN_PLAYLIST).read_text().splitlines()
    assert {line for line in main if not line.startswith("#")} == {
        f"stream_{rate}.m3u8" for rate in expected
    }
    assert first_stream(out / ffmpeg.MAIN_PLAYLIST) == "audio"


@pytest.mark.parametrize(
    ("size", "largest"),
    [
        ("1920x1080", (1280, 720)),
        ("480x640", (480, 640)),  # a phone that was held upright
        ("640x480", (640, 480)),  # an old camera
        ("176x144", (176, 144)),  # smaller than the smallest size
    ],
)
async def test_a_video_keeps_its_shape(tmp_path, size, largest):
    source = make(tmp_path, "v.mp4", picture(f"size={size}"))
    out = tmp_path / "out"
    out.mkdir()
    await ffmpeg.video_streams(source, str(out))
    sizes = {size_of(p) for p in out.glob("stream_*.m3u8")}
    assert max(sizes) == largest
    shape = largest[0] / largest[1]
    assert all(abs(w / h - shape) < 0.02 for w, h in sizes)


async def test_the_smallest_video_suits_an_old_phone(tmp_path):
    source = make(tmp_path, "v.mp4", f"{picture('size=1280x720')} -r 60")
    out = tmp_path / "out"
    out.mkdir()
    await ffmpeg.video_streams(source, str(out))
    main = (out / ffmpeg.MAIN_PLAYLIST).read_text().splitlines()
    rates = [int(line.split("BANDWIDTH=")[1]) for line in main if "BANDWIDTH" in line]
    # A player takes the first one while it does not know the network yet
    assert rates == sorted(rates)
    assert rates[0] < 400_000
    smallest = next(line for line in main if not line.startswith("#"))
    said = about(out / smallest)
    assert "Baseline" in said
    assert '"height": 240' in said


def grain(strength, seconds):
    """A still picture, seen by a camera with this much noise."""
    return (
        f"smptebars=size=320x240:rate=25:duration={seconds},"
        f"noise=alls={strength}:allf=t,format=yuv420p"
    )


async def streams_of(folder, scene):
    """What is declared for the smallest stream, and the size and the seconds
    of each of its parts."""
    folder.mkdir()
    source = make(folder, "v.mp4", f"-f lavfi -i {scene} -c:v libx264 -crf 12")
    await ffmpeg.video_streams(source, str(folder))
    main = (folder / ffmpeg.MAIN_PLAYLIST).read_text().splitlines()
    declared = int(main[2].split("BANDWIDTH=")[1])
    lines = (folder / main[3]).read_text().splitlines()
    parts = [
        ((folder / name).stat().st_size, float(about.split(":")[1].strip(",")))
        for about, name in pairwise(lines)
        if about.startswith("#EXTINF")
    ]
    return declared, parts


async def test_a_quiet_picture_costs_much_less_than_a_busy_one(tmp_path):
    _, quiet = await streams_of(tmp_path / "quiet", grain(3, 10))
    _, busy = await streams_of(tmp_path / "busy", grain(60, 10))
    assert sum(size for size, _ in quiet) < sum(size for size, _ in busy) / 3


async def test_a_busy_part_after_a_quiet_one_fits_the_network(tmp_path):
    """A player chose the stream by what is declared. A part that needs far more
    than that stops the film."""
    quiet_then_busy = f"{grain(0, 60)}[a];{grain(60, 10)}[b];[a][b]concat"
    declared, parts = await streams_of(tmp_path / "v", quiet_then_busy)
    assert max(size * 8 / seconds for size, seconds in parts) < declared * 1.25


async def test_an_upright_video_answer_keeps_its_shape(tmp_path):
    source = make(tmp_path, "v.mp4", picture("size=1080x1920"))
    await ffmpeg.one_video_stream(source, str(tmp_path / "stream.m3u8"))
    assert size_of(tmp_path / "stream.m3u8") == (480, 854)


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("task", [convert_to_hls, convert_to_hls_audio])
async def test_a_broken_file_ends_as_an_error_and_not_as_started(tmp_path, task):
    from asgiref.sync import sync_to_async

    broken = tmp_path / "broken.mp3"
    broken.write_bytes(b"this is no sound")
    media = await sync_to_async(MediaStoreFactory)()
    with (
        patch("papadapi.archive.tasks.internal_url", return_value=str(broken)),
        pytest.raises(ffmpeg.ConversionError),
    ):
        await task({}, media.id, str(tmp_path))
    await media.arefresh_from_db()
    assert media.media_processing_status == "Processing error"


@pytest.fixture
def broken_link():
    """A signed link, as the storage makes it, to a file that is no sound."""

    class Broken(BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(200)
            self.send_header("Content-Length", "16")
            self.end_headers()
            self.wfile.write(b"this is no sound")

        def log_message(self, *_):
            pass

    with ThreadingHTTPServer(("127.0.0.1", 0), Broken) as storage:
        threading.Thread(target=storage.serve_forever, daemon=True).start()
        # So long that a cut at 500 letters falls inside the link
        name = "%E0%AE%AA" * 60
        yield (
            f"http://127.0.0.1:{storage.server_port}/papadam/{name}.mp3"
            "?AWSAccessKeyId=the-user&Signature=the-secret%3D&Expires=1"
        )
        storage.shutdown()


@pytest.mark.django_db(transaction=True)
async def test_a_broken_file_does_not_put_its_link_in_the_log(broken_link, tmp_path):
    from asgiref.sync import sync_to_async

    media = await sync_to_async(MediaStoreFactory)()
    with (
        structlog.testing.capture_logs() as lines,
        patch("papadapi.archive.tasks.internal_url", return_value=broken_link),
        pytest.raises(ffmpeg.ConversionError) as raised,
    ):
        await convert_to_hls_audio({}, media.id, str(tmp_path))
    # The queue writes the error too
    said = f"{lines} {raised.value}"
    assert "<link>" in said
    for part in ("the-secret", "the-user", "%E0"):
        assert part not in said


def test_a_part_of_a_broken_file_does_not_show_its_link(broken_link, tmp_path):
    with pytest.raises(ffmpeg.ConversionError) as raised:
        short_part(broken_link, 0, 1, str(tmp_path / "a.m4a"), video=False)
    assert "<link>" in str(raised.value)
    assert "the-secret" not in str(raised.value)


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("stored", [True, False])
async def test_when_the_job_ends_the_recording_is_ready_or_failed(tmp_path, stored):
    from asgiref.sync import sync_to_async

    source = make(tmp_path, "a.mp3", TONE)
    media = await sync_to_async(MediaStoreFactory)(file_extension="audio/mpeg")
    sent = []

    async def upload(folder, prefix):
        if not stored:
            raise OSError("the storage is full")
        sent.extend(prefix + p.name for p in Path(folder).iterdir())  # noqa: ASYNC240

    with (
        patch("papadapi.archive.tasks.internal_url", return_value=source),
        patch("papadapi.archive.tasks.upload_hls_folder", upload),
        contextlib.nullcontext() if stored else pytest.raises(OSError, match="full"),
    ):
        await convert_to_hls_audio({}, media.id, str(tmp_path / "out"))
    await media.arefresh_from_db()
    assert (media.stream_name in sent) is stored
    assert conversion_failed(media) is not stored


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize(
    "fails", [None, "conversion", "time is over", "storage"]
)
async def test_a_conversion_leaves_nothing_on_the_disk(tmp_path, fails):
    from asgiref.sync import sync_to_async

    source = make(tmp_path, "a.mp3", TONE)
    media = await sync_to_async(MediaStoreFactory)(file_extension="audio/mpeg")
    parts = []

    async def streams(url, folder):
        await ffmpeg.audio_streams(url, folder)
        parts.extend(Path(folder).iterdir())  # noqa: ASYNC240
        if fails == "conversion":
            raise ffmpeg.ConversionError("the disk is full")
        if fails == "time is over":
            raise asyncio.CancelledError

    with (
        patch("papadapi.archive.tasks.internal_url", return_value=source),
        patch("papadapi.archive.tasks.audio_streams", streams),
        patch(
            "papadapi.archive.tasks.upload_hls_folder",
            AsyncMock(side_effect=OSError if fails == "storage" else None),
        ),
        contextlib.suppress(ffmpeg.ConversionError, asyncio.CancelledError, OSError),
    ):
        await convert_to_hls_audio({}, media.id, str(tmp_path / "out"))
    assert parts
    assert list((tmp_path / "out").iterdir()) == []


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize(
    ("job", "streams", "most"),
    [
        (convert_to_hls, "video_streams", "FILM_TIME"),
        (convert_to_hls_audio, "audio_streams", "SOUND_TIME"),
    ],
)
async def test_a_conversion_without_an_end_can_soon_be_tried_again(
    tmp_path, job, streams, most
):
    from asgiref.sync import sync_to_async

    media = await sync_to_async(MediaStoreFactory)(file_extension="audio/mpeg")

    async def endless(url, folder):
        await asyncio.Event().wait()

    with (
        patch("papadapi.archive.tasks.internal_url", return_value="x"),
        patch(f"papadapi.archive.tasks.{streams}", endless),
        patch(f"papadapi.archive.tasks.{most}", 0.1, create=True),
        contextlib.suppress(TimeoutError),
    ):
        # The queue ends the job too, some time later
        await asyncio.wait_for(job({}, media.pk, str(tmp_path)), 3)
    await media.arefresh_from_db()
    assert conversion_failed(media)


@pytest.mark.django_db(transaction=True)
async def test_films_are_converted_one_at_a_time_and_sounds_do_not_wait(tmp_path):
    from asgiref.sync import sync_to_async

    source = make(tmp_path, "a.mp3", TONE)
    first, second, sound = [await sync_to_async(MediaStoreFactory)() for _ in "123"]
    at_work, may_end = asyncio.Event(), asyncio.Event()

    async def slow(url, folder):
        at_work.set()
        await may_end.wait()

    async def status(media):
        await media.arefresh_from_db()
        return media.media_processing_status

    with (
        patch("papadapi.archive.tasks.internal_url", return_value=source),
        patch("papadapi.archive.tasks.upload_hls_folder", AsyncMock()),
        patch("papadapi.archive.tasks.video_streams", slow),
    ):
        running = asyncio.create_task(convert_to_hls({}, first.id, str(tmp_path)))
        await asyncio.wait_for(at_work.wait(), 5)
        # It goes back to the queue, so that it holds no place in the worker
        with pytest.raises(Retry):
            await asyncio.wait_for(convert_to_hls({}, second.id, str(tmp_path)), 5)
        assert await status(second) == "Yet to process"
        await convert_to_hls_audio({}, sound.id, str(tmp_path))
        assert await status(sound) == "Stream completed"
        may_end.set()
        await running
        assert await status(first) == "Stream completed"
        await convert_to_hls({}, second.id, str(tmp_path))
        assert await status(second) == "Stream completed"


@pytest.mark.django_db(transaction=True)
async def test_the_next_film_starts_after_one_that_failed(tmp_path):
    from asgiref.sync import sync_to_async

    broken = tmp_path / "broken.mp4"
    broken.write_bytes(b"this is no film")
    films = [await sync_to_async(MediaStoreFactory)() for _ in "12"]
    with patch("papadapi.archive.tasks.internal_url", return_value=str(broken)):
        for film in films:
            with pytest.raises(ffmpeg.ConversionError):
                await convert_to_hls({}, film.id, str(tmp_path))


@pytest.mark.django_db(transaction=True)
async def test_a_film_that_waited_long_is_not_called_failed_when_it_starts(tmp_path):
    from asgiref.sync import sync_to_async

    film = await sync_to_async(MediaStoreFactory)(file_extension="video/mp4")
    await type(film).objects.filter(pk=film.pk).aupdate(
        updated_at=timezone.now() - timedelta(hours=20)
    )
    seen = []

    async def streams(url, folder):
        await film.arefresh_from_db()
        seen.append((film.media_processing_status, conversion_failed(film)))

    with (
        patch("papadapi.archive.tasks.internal_url", return_value="x"),
        patch("papadapi.archive.tasks.upload_hls_folder", AsyncMock()),
        patch("papadapi.archive.tasks.sound_shape", AsyncMock(return_value=[])),
        patch("papadapi.archive.tasks.video_streams", streams),
    ):
        await convert_to_hls({}, film.id, str(tmp_path))
    assert seen == [("Processing started", False)]


async def test_a_job_that_is_stopped_takes_ffmpeg_with_it(tmp_path):
    source = tmp_path / "never-ends"
    os.mkfifo(source)
    known = ffmpeg.Source(
        has_video=False, has_audio=True, short_side=0, audio_rate=64_000
    )

    def runs():
        every = subprocess.run(
            ["ps", "-eo", "args", "-ww"], check=True, capture_output=True, timeout=5
        ).stdout
        return str(source).encode() in every

    with patch("papadapi.common.ffmpeg.probe", AsyncMock(return_value=known)):
        job = asyncio.create_task(ffmpeg.audio_streams(str(source), str(tmp_path)))
        for _ in range(100):
            if runs():
                break
            await asyncio.sleep(0.05)
        else:
            pytest.fail("ffmpeg did not start")
        job.cancel()
        with pytest.raises(asyncio.CancelledError):
            await job
    assert not runs()


@pytest.mark.parametrize(
    ("success", "answer"), [(True, "complete"), (False, "failed")]
)
async def test_a_job_that_crashed_is_not_called_complete(success, answer):
    job = AsyncMock()
    job.status.return_value = events.JobStatus.complete
    job.result_info.return_value.success = success
    with (
        patch("papadapi.events.views.aioredis.from_url", return_value=AsyncMock()),
        patch("papadapi.events.views.Job", return_value=job),
    ):
        assert await events._fetch_job_status("x") == answer
