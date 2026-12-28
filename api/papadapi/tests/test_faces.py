"""A face that somebody hides is gone from the new file, for ever."""

import io
import subprocess
from itertools import pairwise
from uuid import UUID

import pytest
from django.core.files.base import ContentFile
from PIL import Image

from papadapi.archive import versions
from papadapi.archive.models import MediaStore
from papadapi.common.face_tools import (
    Area,
    hide_in_photo,
    hide_in_video,
    read_areas,
)
from papadapi.common.ffmpeg import ConversionError
from papadapi.conftest import MediaStoreFactory
from papadapi.tests.test_versions import jobs, keeper, url  # noqa: F401 — fixtures

pytestmark = pytest.mark.django_db
LEFT = {"x": 0, "y": 0, "w": 50, "h": 100}


def stripes(size=(200, 100)):
    """Black and white lines: a small copy of a face has as much detail."""
    picture = Image.new("RGB", size)
    picture.putdata([(255 * (x // 4 % 2),) * 3 for _ in range(size[1])
                     for x in range(size[0])])  # fmt: skip
    return picture


def detail(picture, box):
    """The largest step between two neighbours in a row."""
    part = picture.crop(box).convert("L")
    row = [part.getpixel((x, part.height // 2)) for x in range(part.width)]
    return max(abs(a - b) for a, b in pairwise(row))


def frame(path, second):
    out = subprocess.run(
        ["ffmpeg", "-v", "error", "-ss", str(second), "-i", str(path), "-frames:v", "1",
         "-f", "image2pipe", "-c:v", "png", "-"],
        capture_output=True, check=True, timeout=30,
    ).stdout  # fmt: skip
    return Image.open(io.BytesIO(out))


@pytest.fixture
def film(tmp_path):
    """Two seconds with sound, and words about the place in the file."""
    picture, path = tmp_path / "s.png", tmp_path / "f.mp4"
    stripes().save(picture)
    subprocess.run(
        ["ffmpeg", "-v", "error", "-loop", "1", "-t", "2", "-i", str(picture),
         "-f", "lavfi", "-t", "2", "-i", "sine", "-pix_fmt", "yuv420p", "-crf", "5",
         "-metadata", "comment=Hampi", str(path)],
        check=True, timeout=60,
    )  # fmt: skip
    return path


def test_the_marked_part_of_a_photo_is_gone_and_the_rest_stays(tmp_path):
    path, out = tmp_path / "p.jpg", tmp_path / "o.jpg"
    exif = Image.Exif()
    exif[0x010E] = "Sita of Hampi"
    stripes().save(path, quality=95, exif=exif.tobytes())
    hide_in_photo(str(path), [Area(0, 0, 50, 100)], str(out))
    made = Image.open(out)
    assert detail(made, (0, 0, 98, 100)) < 20
    assert detail(made, (110, 0, 200, 100)) > 150
    assert b"Sita" not in out.read_bytes()
    assert not made.getexif()


def test_a_photo_that_the_phone_turned_hides_what_the_person_marked(tmp_path):
    path, out = tmp_path / "p.jpg", tmp_path / "o.jpg"
    exif = Image.Exif()
    exif[0x0112] = 6  # stored on its side
    picture = Image.new("RGB", (100, 200), "white")
    picture.paste("red", (0, 0, 100, 100))  # the upper half, as people see it
    picture.rotate(90, expand=True).save(path, quality=95, exif=exif.tobytes())
    hide_in_photo(str(path), [Area(0, 0, 100, 40)], str(out))
    made = Image.open(out)
    assert made.size == (100, 200)
    assert made.getpixel((50, 150))[1] > 200


def test_a_face_in_a_video_is_hidden_only_in_its_time(film, tmp_path):
    out = tmp_path / "o.mp4"
    areas = [Area(0, 0, 50, 100, 0, 1), Area(50, 0, 50, 100)]
    hide_in_video(str(film), areas, str(out))
    early, late = frame(out, 0.3), frame(out, 1.6)
    left, right = (4, 0, 96, 100), (104, 0, 196, 100)
    assert detail(early, left) < 40
    assert detail(late, left) > 120
    assert detail(early, right) < 40
    assert detail(late, right) < 40
    assert b"Hampi" not in out.read_bytes()
    show = ["ffprobe", "-v", "error", "-show_entries", "stream=codec_type"]
    streams = subprocess.run([*show, str(out)], capture_output=True, check=True).stdout
    assert b"audio" in streams


def test_what_is_no_photo_makes_nothing(tmp_path):
    (tmp_path / "p.jpg").write_bytes(b"words")
    with pytest.raises(ConversionError):
        hide_in_photo(str(tmp_path / "p.jpg"), [Area(0, 0, 5, 5)], str(tmp_path / "o"))


@pytest.mark.parametrize(
    "raw",
    [None, [], "x", [1], [{}], [{**LEFT, "w": 0}], [{**LEFT, "x": float("nan")}],
     [{**LEFT, "x": 100}], [{**LEFT, "y": -1}], [{**LEFT, "start": 3, "end": 2}],
     [{**LEFT, "end": "2"}], [LEFT] * 31, [LEFT, {"x": 1}]],
)  # fmt: skip
def test_one_wrong_place_stops_all(raw):
    assert read_areas(raw) is None


def test_an_area_over_the_edge_covers_until_the_edge():
    assert Area(90, 90, 50, 50).pixels(200, 100) == (180, 90, 20, 10)
    assert Area(99.99, 0, 0.001, 1).pixels(10, 10)[2] >= 1


@pytest.fixture
def photo(keeper):  # noqa: F811
    out = io.BytesIO()
    stripes().save(out, "PNG")
    made = MediaStoreFactory(
        group=keeper.group, name="Sita", speaker="Sita", description="Sita",
        file_extension="image/png",
    )  # fmt: skip
    made.upload = ContentFile(out.getvalue(), "sita.png")
    made.save()
    return made


def test_a_new_photo_arises_and_the_old_one_closes(keeper, photo, jobs):  # noqa: F811
    form = {"name": "A singer", "close_original": True, "areas": [LEFT]}
    r = keeper.post(url(photo, "hide-faces"), form, format="json")
    assert r.status_code == 200
    versions.make_faceless(*jobs[0][1:])
    photo.refresh_from_db()
    assert not photo.is_public
    new = MediaStore.objects.get(uuid=UUID(r.data["uuid"]))
    assert new.is_public
    assert "Sita" not in f"{new.name}{new.speaker}{new.description}{new.orig_name}"
    assert new.file_extension == "image/jpeg"
    assert detail(Image.open(new.upload.open()), (0, 0, 98, 100)) < 20


def test_nothing_closes_when_no_face_is_marked(keeper, photo, jobs, client):  # noqa: F811
    form = {"name": "A singer", "close_original": True, "areas": []}
    r = keeper.post(url(photo, "hide-faces"), form, format="json")
    assert r.status_code == 400
    photo.refresh_from_db()
    assert photo.is_public
    assert not jobs
    assert client.post(url(photo, "hide-faces"), form).status_code == 401
