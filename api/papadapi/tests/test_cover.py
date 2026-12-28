"""A photo that makes a recording easy to recognise in a list."""

import io

import pytest
from django.core.files.base import ContentFile
from django.core.files.uploadedfile import SimpleUploadedFile
from django.utils.html import escape
from PIL import Image
from rest_framework.test import APIClient

from papadapi.archive.models import MediaStore
from papadapi.conftest import GroupFactory, MediaStoreFactory, UserFactory

pytestmark = pytest.mark.django_db


@pytest.fixture
def author():
    return UserFactory()


@pytest.fixture
def media(author):
    group = GroupFactory(is_public=True)
    group.users.add(author)
    sound = ContentFile(b"rain", "rain.mp3")
    return MediaStoreFactory(
        group=group, created_by=author, is_public=True, upload=sound
    )


def client_for(person):
    client = APIClient()
    client.force_authenticate(person)
    return client


def url(media):
    return f"/api/v1/archive/{media.uuid}/cover/"


def photo(size=(3000, 1500), colour="red"):
    out = io.BytesIO()
    exif = Image.Exif()
    exif[0x010F] = "PhoneOfAsha"
    exif[0x0112] = 6  # lies on its side
    Image.new("RGB", size, colour).save(out, "JPEG", exif=exif)
    return SimpleUploadedFile("p.jpg", out.getvalue(), "image/jpeg")


def test_the_cover_is_small_upright_and_tells_no_place(author, media):
    r = client_for(author).post(url(media), {"cover": photo()})
    assert r.status_code == 200, r.data
    assert r.data["cover"]
    media.refresh_from_db()
    content = media.cover.read()
    assert b"PhoneOfAsha" not in content
    width, height = Image.open(io.BytesIO(content)).size
    assert width < height <= 1200
    listed = APIClient().get(f"/api/v1/archive/{media.uuid}/").data
    assert listed["cover"]


def test_what_is_not_a_picture_is_refused(author, media):
    for content in (b"", b"<svg onload=alert(1)>", b"\xff\xd8\xff"):
        file = SimpleUploadedFile("p.jpg", content, "image/jpeg")
        r = client_for(author).post(url(media), {"cover": file})
        assert r.status_code == 400
    assert client_for(author).post(url(media), {}).status_code == 400
    media.refresh_from_db()
    assert not media.cover


def test_only_who_may_change_the_recording_sets_the_cover(media):
    member = UserFactory()
    media.group.users.add(member)
    for person in (member, UserFactory()):
        r = client_for(person).post(url(media), {"cover": photo()})
        assert r.status_code == 403
    assert APIClient().post(url(media), {"cover": photo()}).status_code == 401


def test_it_can_be_replaced_and_taken_away(author, media):
    client = client_for(author)
    first = client.post(url(media), {"cover": photo()}).data["cover"]
    second = client.post(url(media), {"cover": photo(colour="blue")}).data["cover"]
    assert first != second
    assert client.delete(url(media)).status_code == 204
    media.refresh_from_db()
    assert not media.cover
    assert media.upload.read() == b"rain"


def test_a_shared_link_shows_the_cover(author, media, settings):
    settings.PUBLIC_APP_URL = "https://songs.example"
    client_for(author).post(url(media), {"cover": photo()})
    page = APIClient().get(f"/api/v1/share/media/{media.uuid}/").content.decode()
    assert escape(f"/share/media/{media.uuid}/picture/") in page


def test_a_photo_of_paper_shows_itself_in_lists(author, media):
    large = io.BytesIO()
    Image.new("RGB", (3000, 1000), "white").save(large, "PNG")
    file = SimpleUploadedFile("letter.png", large.getvalue(), "image/png")
    form = {"name": "A letter", "group": media.group.pk, "upload": file}
    made = client_for(author).post("/api/v1/archive/", form)
    assert made.status_code == 200
    with Image.open(MediaStore.objects.get(uuid=made.data["uuid"]).cover) as cover:
        assert max(cover.size) <= 1200
    with Image.open(MediaStore.objects.get(uuid=made.data["uuid"]).upload) as whole:
        assert whole.size == (3000, 1000)


def test_a_broken_picture_is_kept_without_a_cover(author, media):
    file = SimpleUploadedFile("letter.jpg", b"no picture", "image/jpeg")
    form = {"name": "A letter", "group": media.group.pk, "upload": file}
    made = client_for(author).post("/api/v1/archive/", form)
    assert (made.status_code, bool(made.data["cover"])) == (200, False)
