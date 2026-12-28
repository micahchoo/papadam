"""An old note holds the full address of its recording, or no uuid at all."""

import io

import pytest
from django.core.files.base import ContentFile
from django.test import Client
from PIL import Image
from rest_framework.test import APIClient

from papadapi.conftest import (
    AnnotationFactory,
    GroupFactory,
    MediaStoreFactory,
    UserFactory,
)
from papadapi.exhibit.models import Exhibit, ExhibitBlock

pytestmark = pytest.mark.django_db

A = "/api/v1"
WHOLE = "http://old.site/api/v1/archive/{}/"
BROKEN = "http://old.site/gone/"


def client_for(person):
    client = APIClient()
    client.force_authenticate(person)
    return client


@pytest.fixture
def me():
    return UserFactory()


@pytest.fixture
def friend():
    return UserFactory()


@pytest.fixture
def song(me, friend):
    group = GroupFactory(is_public=True)
    group.users.add(me, friend)
    return MediaStoreFactory(group=group, created_by=me, name="My song")


@pytest.fixture
def old_note(song, me):
    def make(address, **more):
        note = AnnotationFactory(
            media_reference_id=str(song.uuid),
            group=song.group,
            **{"created_by": me, **more},
        )
        # update(), because save() stores the bare uuid
        note.media_reference_id = address.format(song.uuid)
        type(note).objects.filter(pk=note.pk).update(
            media_reference_id=note.media_reference_id
        )
        return note

    return make


def in_news(client, kind):
    r = client.get(f"{A}/news/")
    assert r.status_code == 200
    return [(item["recording"], item["recording_name"]) for item in r.data[kind]]


def test_the_news_name_the_recording(old_note, song, me, friend):
    for address in (WHOLE, BROKEN):
        old_note(address, is_question=True, created_by=friend)
        old_note(address, created_by=friend, reply_to=old_note(address))
    # The one without a recording is left out: there is nothing to open
    for kind in ("questions", "items"):
        assert in_news(client_for(me), kind) == [(str(song.uuid), "My song")]


def test_a_proposed_change_names_the_recording(old_note, song, me, friend):
    for address in (WHOLE, BROKEN):
        note = old_note(address)
        r = client_for(friend).post(
            f"{A}/annotate/{note.uuid}/change/", {"text": "Better words"}
        )
        assert r.status_code == 201
    r = client_for(me).get(f"{A}/note-changes/")
    assert r.status_code == 200
    waiting = [(c["recording"], c["recording_name"]) for c in r.data["waiting"]]
    assert waiting == [(str(song.uuid), "My song")]


@pytest.mark.parametrize(("address", "status"), [(WHOLE, 201), (BROKEN, 400)])
def test_an_answer_to_it(old_note, friend, address, status):
    parent = old_note(address)
    r = client_for(friend).post(
        f"{A}/media-relation/replies/{parent.uuid}/", {"annotation_text": "Yes"}
    )
    assert r.status_code == status


def test_a_shared_exhibition_shows_its_picture(old_note, song):
    exhibit = Exhibit.objects.create(title="Songs", group=song.group, is_public=True)
    out = io.BytesIO()
    Image.new("RGB", (30, 20), "red").save(out, "PNG")
    for order, address in enumerate((BROKEN, WHOLE)):
        picture = ContentFile(out.getvalue(), "p.png")
        note = old_note(address, annotation_image=picture)
        ExhibitBlock.objects.create(
            exhibit=exhibit,
            block_type="annotation",
            annotation_uuid=note.uuid,
            order=order,
        )
    page = Client().get(f"{A}/share/exhibit/{exhibit.uuid}/")
    assert page.status_code == 200
    assert f"/share/exhibit/{exhibit.uuid}/picture/" in page.content.decode()
