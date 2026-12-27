"""The page behind a shared link: a preview in a chat, then the item itself."""

import io
import re
import uuid
from html import unescape

import pytest
from django.core.files.base import ContentFile
from django.test import Client
from PIL import Image

from papadapi.conftest import AnnotationFactory, GroupFactory, MediaStoreFactory
from papadapi.exhibit.models import Exhibit, ExhibitBlock

pytestmark = pytest.mark.django_db

SITE = "https://songs.example"


@pytest.fixture(autouse=True)
def _site(settings):
    settings.PUBLIC_APP_URL = SITE


def picture(size=(3000, 2000), kind="PNG"):
    out = io.BytesIO()
    Image.new("RGB", size, "red").save(out, kind)
    return ContentFile(out.getvalue(), f"p.{kind.lower()}")


def share(kind, item):
    return f"/api/v1/share/{kind}/{item.uuid}/"


def said(page, name):
    """What the page tells a chat program about *name*."""
    found = re.search(rf'<meta property="og:{name}" content="([^"]*)"', page)
    return unescape(found[1]) if found else None


def with_picture_note(media, **more):
    note = AnnotationFactory(
        media_reference_id=str(media.uuid), group=media.group, **more
    )
    note.annotation_image = picture()
    note.save()
    return note


@pytest.fixture
def rain():
    return MediaStoreFactory(
        group=GroupFactory(is_public=True), name="Rain & <b>wind</b>", is_public=True,
        description="<p>Sung in Hampi.</p>",
    )  # fmt: skip


def test_a_chat_shows_the_name_and_leads_to_the_recording(client, rain):
    page = client.get(share("media", rain)).content.decode()
    assert said(page, "title") == rain.name
    assert said(page, "description") == "Sung in Hampi."
    target = f"{SITE}/groups/{rain.group_id}/media/{rain.uuid}"
    assert said(page, "url") == target
    assert f"url={target}" in page
    assert "<b>wind" not in page


def test_the_picture_of_a_note_is_small_enough_for_a_chat(client, rain):
    with_picture_note(rain)
    page = client.get(share("media", rain)).content.decode()
    address = said(page, "image")
    assert address.startswith(SITE)
    answer = client.get(address.removeprefix(SITE))
    assert answer["Content-Type"] == "image/jpeg"
    assert max(Image.open(io.BytesIO(answer.content)).size) <= 1200


def test_without_a_picture_the_icon_of_the_site_shows(client, rain):
    page = client.get(share("media", rain)).content.decode()
    assert said(page, "image") == f"{SITE}/icon-512.png"
    assert client.get(share("media", rain) + "picture/").status_code == 404


def test_a_broken_picture_is_not_an_error_of_the_server(client, rain):
    note = with_picture_note(rain)
    note.annotation_image = ContentFile(b"not a picture", "p.png")
    note.save()
    assert client.get(share("media", rain) + "picture/").status_code == 404


@pytest.mark.parametrize("hidden", ["recording", "collection", "bin", "unknown"])
def test_nothing_that_is_not_public_gets_out(client, rain, hidden):
    with_picture_note(rain)
    if hidden == "recording":
        rain.is_public = False
    elif hidden == "bin":
        rain.is_delete = True
    elif hidden == "unknown":
        rain.uuid = uuid.uuid4()
    else:
        rain.group.is_public = False
        rain.group.save()
    if hidden != "unknown":
        rain.save()
    answer = client.get(share("media", rain))
    assert answer.status_code == 404
    assert b"Rain" not in answer.content
    assert client.get(share("media", rain) + "picture/").status_code == 404


def test_a_public_exhibit_borrows_a_public_picture(client, rain):
    note = with_picture_note(rain)
    exhibit = Exhibit.objects.create(title="Monsoon", group=rain.group, is_public=True)
    ExhibitBlock.objects.create(
        exhibit=exhibit, block_type="annotation", annotation_uuid=note.uuid, order=0
    )
    page = client.get(share("exhibit", exhibit)).content.decode()
    assert said(page, "title") == "Monsoon"
    assert said(page, "url") == f"{SITE}/exhibits/{exhibit.uuid}"
    assert client.get(share("exhibit", exhibit) + "picture/").status_code == 200
    rain.is_public = False
    rain.save()
    assert client.get(share("exhibit", exhibit) + "picture/").status_code == 404


def test_a_private_exhibit_stays_private(client, rain):
    exhibit = Exhibit.objects.create(title="Mine", group=rain.group, is_public=False)
    assert client.get(share("exhibit", exhibit)).status_code == 404


def test_only_reading(rain):
    assert Client().post(share("media", rain)).status_code == 405
