"""A photo does not tell where it was taken, or with which phone."""

import io

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from PIL import Image, PngImagePlugin

from papadapi.annotate.models import Annotation
from papadapi.archive.models import MediaStore
from papadapi.conftest import MediaStoreFactory

pytestmark = pytest.mark.django_db

SECRET = "PhoneOfAsha"
GPS, MAKE, ORIENTATION = 0x8825, 0x010F, 0x0112


def photo(kind="JPEG", turned=6, **more):
    exif = Image.Exif()
    exif[MAKE] = SECRET
    exif[ORIENTATION] = turned
    exif.get_ifd(GPS)[2] = (15.0, 20.0, 6.0)
    picture = Image.linear_gradient("L").convert("RGB").resize((60, 40))
    out = io.BytesIO()
    picture.save(out, kind, exif=exif, **more)
    assert SECRET.encode() in out.getvalue()
    return out.getvalue()


def add_note(client, media, content, name="p.jpg"):
    r = client.post(
        "/api/v1/annotate/",
        {
            "media_reference_id": str(media.uuid),
            "media_target": "t=0,1",
            "annotation_type": "image",
            "annotation_text": "",
            "tags": "",
            "annotation_image": SimpleUploadedFile(name, content, "image/jpeg"),
        },
        format="multipart",
    )
    assert r.status_code == 201, r.data
    return Annotation.objects.get(uuid=r.data["uuid"]).annotation_image.read()


@pytest.mark.parametrize(
    ("kind", "more"),
    [
        ("JPEG", {"comment": SECRET, "xmp": SECRET.encode()}),
        ("WEBP", {"xmp": SECRET.encode()}),
        ("PNG", {}),
    ],
)
def test_the_picture_stays_and_the_details_go(member_client, member_media, kind, more):
    if kind == "PNG":
        text = PngImagePlugin.PngInfo()
        text.add_text("Author", SECRET)
        more = {"pnginfo": text}
    stored = add_note(member_client, member_media, photo(kind, **more))
    assert SECRET.encode() not in stored
    with Image.open(io.BytesIO(stored)) as picture:
        assert (picture.format, picture.size) == (kind, (60, 40))
        assert GPS not in picture.getexif()
        # Without this an upright photo would lie on its side
        assert picture.getexif()[ORIENTATION] == 6


def test_a_photo_that_tells_nothing_is_not_changed(member_client, member_media):
    out = io.BytesIO()
    Image.new("RGB", (9, 9), "red").save(out, "JPEG")
    assert add_note(member_client, member_media, out.getvalue()) == out.getvalue()


@pytest.mark.parametrize("content", [b"", b"\xff\xd8\xff not a photo", b"GIF89a"])
def test_a_broken_photo_is_kept_as_it_came(content):
    media = MediaStoreFactory(name="x")
    media.upload = SimpleUploadedFile("x.jpg", content)
    media.save()
    media.refresh_from_db()
    assert media.upload.read() == content


def test_a_photo_added_as_a_recording_is_cleaned_too(member_client, group_with_member):
    r = member_client.post(
        "/api/v1/archive/",
        {
            "name": "House",
            "description": "",
            "group": group_with_member.id,
            "tags": "",
            "upload": SimpleUploadedFile("h.jpg", photo(), "image/jpeg"),
        },
        format="multipart",
    )
    assert r.status_code in (200, 201), r.data
    media = MediaStore.objects.get(name="House")
    assert SECRET.encode() not in media.upload.read()


def test_sound_is_not_touched():
    media = MediaStoreFactory(name="x")
    sound = b"ID3" + bytes(range(256)) * 50
    media.upload = SimpleUploadedFile("x.mp3", sound)
    media.save()
    media.refresh_from_db()
    assert media.upload.read() == sound
