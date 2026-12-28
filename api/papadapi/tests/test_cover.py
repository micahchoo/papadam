"""A photo that makes a recording easy to recognise in a list."""

import io
from datetime import timedelta

import pytest
from django.core.files.base import ContentFile
from django.core.files.storage import default_storage
from django.core.files.uploadedfile import SimpleUploadedFile
from django.utils import timezone
from django.utils.html import escape
from PIL import Image
from rest_framework.test import APIClient

from papadapi.archive.models import MediaStore
from papadapi.common.bin import erase_due
from papadapi.common.stored_files import file_names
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


def stored(link):
    return link.split("?")[0].split("/cover/")[1]


def size_of(link):
    with default_storage.open(f"cover/{stored(link)}") as file, Image.open(file) as it:
        return it.size


@pytest.fixture
def commits(django_capture_on_commit_callbacks):
    return lambda: django_capture_on_commit_callbacks(execute=True)


def files_of_covers():
    return set(default_storage.listdir("cover")[1])


def test_a_list_gets_a_small_square_that_is_sharp_on_a_good_phone(author, media):
    client_for(author).post(url(media), {"cover": photo()})
    (row,) = APIClient().get("/api/v1/archive/").data["results"]
    width, height = size_of(row["cover_small"])
    shown_at, points = 80, 3
    assert width == height >= shown_at * points
    assert width < min(size_of(row["cover"]))


def test_an_older_cover_without_a_small_one_still_shows(media):
    name = default_storage.save("cover/old.jpg", photo())
    MediaStore.objects.filter(pk=media.pk).update(cover=name)
    seen = APIClient().get(f"/api/v1/archive/{media.uuid}/").data
    assert (bool(seen["cover"]), seen["cover_small"]) == (True, None)


def test_the_small_one_changes_and_goes_with_the_cover(author, media, commits):
    client = client_for(author)
    others = files_of_covers() if default_storage.exists("cover") else set()
    first = client.post(url(media), {"cover": photo()}).data
    with commits():
        second = client.post(url(media), {"cover": photo(colour="blue")}).data
    assert first["cover_small"] != second["cover_small"]
    now = {stored(second["cover"]), stored(second["cover_small"])}
    assert files_of_covers() - others == now
    with commits():
        client.delete(url(media))
    assert client.get(f"/api/v1/archive/{media.uuid}/").data["cover_small"] is None
    assert files_of_covers() - others == set()


def test_a_copy_keeps_the_small_one_until_it_is_erased_too(author, media, commits):
    client = client_for(author)
    small = stored(client.post(url(media), {"cover": photo()}).data["cover_small"])
    to = {"from_group": media.group.pk, "to_group": media.group.pk}
    copy = client.put(f"/api/v1/archive/copy/{media.uuid}/", to, format="json").data
    assert stored(copy["cover_small"]) == small
    for uuid, stays in ((media.uuid, True), (copy["uuid"], False)):
        client.delete(f"/api/v1/archive/{uuid}/")
        with commits():
            erase_due(timezone.now() + timedelta(days=99))
        assert (small in files_of_covers()) is stays


def test_a_backup_has_the_small_one(author, media):
    r = client_for(author).post(url(media), {"cover": photo()})
    assert f"cover/{stored(r.data['cover_small'])}" in file_names()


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
    assert max(size_of(made.data["cover_small"])) < max(size_of(made.data["cover"]))
    with Image.open(MediaStore.objects.get(uuid=made.data["uuid"]).upload) as whole:
        assert whole.size == (3000, 1000)


def test_a_broken_picture_is_kept_without_a_cover(author, media):
    file = SimpleUploadedFile("letter.jpg", b"no picture", "image/jpeg")
    form = {"name": "A letter", "group": media.group.pk, "upload": file}
    made = client_for(author).post("/api/v1/archive/", form)
    assert (made.status_code, bool(made.data["cover"])) == (200, False)
