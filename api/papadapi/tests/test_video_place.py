"""A video, and a photo of an iPhone, forget where they were taken."""

import io
import shutil
import struct
import subprocess

import pytest
from django.core.files.base import ContentFile
from django.core.files.storage import default_storage
from django.core.management import call_command
from PIL import Image

from papadapi.archive.models import MediaStore
from papadapi.common.photos import without_place
from papadapi.conftest import MediaStoreFactory

HOME = "+12.9716+077.5946"


def film(tmp_path, ending, *options):
    if not shutil.which("ffmpeg"):
        pytest.skip("needs ffmpeg")
    path = tmp_path / f"film.{ending}"
    subprocess.run(
        [shutil.which("ffmpeg"), "-v", "error", "-f", "lavfi",
         "-i", "testsrc=size=64x64:rate=5:duration=1",
         "-metadata", f"location={HOME}/", "-metadata", "title=Rain",
         "-metadata", f"com.apple.quicktime.location.ISO6709={HOME}+920.0/",
         *options, str(path)],
        check=True,
    )  # fmt: skip
    return path.read_bytes()


def told(tmp_path, data):
    path = tmp_path / "look"
    path.write_bytes(data)
    done = subprocess.run(
        [shutil.which("ffprobe"), "-v", "error", "-show_format", "-show_streams",
         "-count_frames", str(path)],
        check=True, capture_output=True, text=True,
    )  # fmt: skip
    return done.stdout


@pytest.mark.parametrize(
    ("ending", "options"),
    [
        ("mp4", ()),
        ("mp4", ("-movflags", "+faststart")),
        ("mov", ()),
        ("mov", ("-movflags", "use_metadata_tags")),
    ],
)
def test_a_video_loses_its_place_and_nothing_else(tmp_path, ending, options):
    data = film(tmp_path, ending, *options)
    clean = without_place(ContentFile(data, f"film.{ending}")).read()
    assert len(clean) == len(data)
    before, after = told(tmp_path, data), told(tmp_path, clean)
    assert "+12.97" in before, "the test needs a film with a place"
    assert "12.97" not in after
    assert "77.59" not in after
    for line in ("nb_read_frames=5", "TAG:title=Rain"):
        assert line in before
        assert line in after


def test_the_place_that_an_android_phone_writes(tmp_path):
    data = film(tmp_path, "3gp", "-c:v", "h263", "-s", "128x96")
    loci = data.index(b"loci")
    size = struct.unpack(">I", data[loci - 4 : loci])[0]
    clean = without_place(ContentFile(data, "film.3gp")).read()
    assert b"loci" not in clean
    assert not any(clean[loci + 4 : loci - 4 + size])
    assert "nb_read_frames=5" in told(tmp_path, clean)


def test_a_video_without_a_place_stays_the_same_file():
    box = ContentFile(struct.pack(">I4s4sI", 16, b"ftyp", b"mp42", 0), "a.mp4")
    assert without_place(box) is box


@pytest.mark.parametrize(
    "broken",
    [
        struct.pack(">I4s", 0, b"moov"),
        struct.pack(">I4s", 3, b"moov") + b"x" * 40,
        struct.pack(">I4s", 9999, b"moov") + b"\xa9xyz" * 3,
        struct.pack(">I4sQ", 1, b"moov", 2**63),
        struct.pack(">I4s", 48, b"moov") + struct.pack(">I4s", 4, b"udta") * 5,
    ],
)
def test_a_broken_video_ends_and_is_stored_as_it_is(broken):
    data = struct.pack(">I4s4sI", 16, b"ftyp", b"mp42", 0) + broken
    assert without_place(ContentFile(data, "a.mp4")).read() == data


def heic(order="MM"):
    """As much of the photo of an iPhone as holds the place"""
    exif = Image.Exif()
    exif.endian = ">" if order == "MM" else "<"
    exif[0x010F] = "Phone maker"
    east, north = (77.0, 35.0, 40.56), (12.0, 58.0, 17.76)
    exif.get_ifd(0x8825).update({1: "N", 2: north, 3: "E", 4: east})
    head = struct.pack(">I4s4sI", 16, b"ftyp", b"heic", 0)
    tiff = exif.tobytes()
    body = struct.pack(">I", 6) + tiff + b"the picture"
    return head + struct.pack(">I4s", len(body) + 8, b"mdat") + body, tiff


def test_a_photo_of_an_iphone_loses_its_place():
    data, tiff = heic()
    clean = without_place(ContentFile(data, "a.heic")).read()
    assert len(clean) == len(data)
    assert clean.endswith(b"the picture")
    start = data.index(tiff)
    after = Image.Exif()
    after.load(clean[start : start + len(tiff)])
    assert after[0x010F] == "Phone maker"
    assert not after.get_ifd(0x8825)
    before = Image.Exif()
    before.load(tiff)
    assert before.get_ifd(0x8825)[1] == "N", "the test needs a photo with a place"


def test_a_cut_photo_of_an_iphone_is_stored_as_it_is():
    data, tiff = heic()
    for end in range(16, len(data), 7):
        without_place(ContentFile(data[:end], "a.heic")).read()


@pytest.mark.django_db
def test_old_files_are_cleaned_once(tmp_path, django_capture_on_commit_callbacks):
    data = film(tmp_path, "mov")
    media = MediaStoreFactory(upload=ContentFile(b"empty", "a.mov"))
    old = default_storage.save("upload/old.mov", ContentFile(data))
    MediaStore.objects.filter(pk=media.pk).update(upload=old)
    song = MediaStoreFactory(upload=ContentFile(b"song", "s.mp3"))
    out = io.StringIO()
    call_command("take_out_places", "--look", stdout=out)
    media.refresh_from_db()
    assert media.upload.name == old
    assert "1 file" in out.getvalue()
    with django_capture_on_commit_callbacks(execute=True):
        call_command("take_out_places", stdout=out)
    media.refresh_from_db()
    assert media.upload.name != old
    assert b"12.97" not in media.upload.read()
    assert not default_storage.exists(old)
    name = song.upload.name
    song.refresh_from_db()
    assert song.upload.name == name
    again = io.StringIO()
    call_command("take_out_places", stdout=again)
    assert "0 files" in again.getvalue()
