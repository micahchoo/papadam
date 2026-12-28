"""A person cuts the silence at both ends before the recording is saved."""

import subprocess

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile

from papadapi.archive.models import MediaStore

pytestmark = pytest.mark.django_db


@pytest.fixture(params=["mp3", "webm", "m4a"])
def sound(request, tmp_path):
    path = tmp_path / f"a.{request.param}"
    tone = ["-f", "lavfi", "-i", "sine=440:duration=10"]
    subprocess.run(["ffmpeg", "-v", "error", *tone, str(path)], check=True, timeout=30)
    return path


def send(client, path, **cut):
    kind = {"m4a": "audio/mp4", "mp3": "audio/mpeg"}.get(path.suffix[1:], "audio/webm")
    file = SimpleUploadedFile(path.name, path.read_bytes(), kind)
    form = {"name": "a", "group": client.group.pk, "upload": file, **cut}
    return client.post("/api/v1/archive/", form)


def seconds(media, tmp_path):
    copy = tmp_path / f"stored{media.upload.name[-5:].replace('/', '_')}"
    copy.write_bytes(media.upload.read())
    show = ["-show_entries", "format=duration", "-of", "csv=p=0"]
    done = subprocess.run(
        ["ffprobe", "-v", "error", *show, str(copy)],
        capture_output=True, text=True, check=True, timeout=30,
    )  # fmt: skip
    return float(done.stdout)


@pytest.mark.parametrize(
    ("cut", "left"),
    [
        ({"cut_start": "2.5", "cut_end": "6.5"}, 4),
        ({"cut_start": "7"}, 3),
        ({"cut_end": "3"}, 3),
        ({}, 10),
    ],
)
def test_only_the_chosen_part_is_stored(member_client, sound, tmp_path, cut, left):
    r = send(member_client, sound, **cut)
    assert r.status_code == 200, r.data
    media = MediaStore.objects.get(uuid=r.data["uuid"])
    assert seconds(media, tmp_path) == pytest.approx(left, abs=0.2)
    assert media.orig_size == media.upload.size


@pytest.mark.parametrize(
    "cut",
    [
        {"cut_start": "5", "cut_end": "5"},
        {"cut_start": "-1"},
        {"cut_start": "nan"},
        {"cut_end": "-i /etc/passwd"},
    ],
)
def test_a_wrong_cut_stores_nothing(member_client, tmp_path, cut):
    path = tmp_path / "a.mp3"
    path.write_bytes(b"x")
    assert send(member_client, path, **cut).status_code == 400
    assert not MediaStore.objects.exists()


def test_a_file_that_cannot_be_cut_is_refused_not_lost_quietly(member_client, tmp_path):
    path = tmp_path / "a.mp3"
    path.write_bytes(b"not a sound")
    assert send(member_client, path, cut_start="1").status_code == 400


def test_a_video_starts_with_a_picture_near_the_cut(member_client, tmp_path):
    path = tmp_path / "a.webm"
    picture = ["-f", "lavfi", "-i", "testsrc=duration=8:size=160x120:rate=10"]
    coding = ["-c:v", "libvpx", "-g", "10"]
    command = ["ffmpeg", "-v", "error", *picture, *coding, str(path)]
    subprocess.run(command, check=True, timeout=30)
    r = send(member_client, path, cut_start="3.5", cut_end="6")
    assert r.status_code == 200, r.data
    media = MediaStore.objects.get(uuid=r.data["uuid"])
    assert 2.3 <= seconds(media, tmp_path) <= 3.7
