"""One exhibit answers with what its steps show, the same as one by one."""

import json

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext
from rest_framework.test import APIClient

from papadapi.archive.models import MediaStore
from papadapi.conftest import (
    AnnotationFactory,
    GroupFactory,
    MediaStoreFactory,
    TagFactory,
    UserFactory,
)
from papadapi.exhibit.models import Exhibit, ExhibitBlock

pytestmark = pytest.mark.django_db

A = "/api/v1"


def client_for(person=None):
    client = APIClient()
    if person:
        client.force_authenticate(person)
    return client


def note_on(media, address="{}", **more):
    return AnnotationFactory(
        media_reference_id=address.format(media.uuid),
        group=media.group,
        created_by=UserFactory(),
        **more,
    )


def exhibit_of(group, *items, **more):
    exhibit = Exhibit.objects.create(title="Monsoon", group=group, **more)
    for order, item in enumerate(items):
        what = "media" if isinstance(item, MediaStore) else "annotation"
        ExhibitBlock.objects.create(
            exhibit=exhibit,
            block_type=what,
            order=order,
            **{f"{what}_uuid": item.uuid},
        )
    return exhibit


def blocks_of(exhibit, client):
    response = client.get(f"{A}/exhibit/{exhibit.uuid}/")
    assert response.status_code == 200
    return json.loads(response.content)["blocks"]


def one_by_one(block, client):
    """What the page asked for each step before."""
    if block["media_uuid"]:
        response = client.get(f"{A}/archive/{block['media_uuid']}/")
    else:
        response = client.get(f"{A}/annotate/{block['annotation_uuid']}/")
    return json.loads(response.content) if response.status_code == 200 else None


@pytest.fixture
def people():
    return {name: UserFactory() for name in ("member", "keeper", "outsider")}


@pytest.fixture
def collections(people):
    made = [GroupFactory(is_public=True), GroupFactory(is_public=False)]
    for group in made:
        for role, name in (("contributor", "member"), ("keeper", "keeper")):
            group.users.add(people[name], through_defaults={"role": role})
    closed = GroupFactory(is_public=True, is_active=False)
    return [*made, closed]


@pytest.fixture
def everything(collections):
    """Recordings and notes in every state that decides who may open them."""
    items = []
    for group in collections:
        for state in ("open", "private", "binned", "taken away", "erased"):
            media = MediaStoreFactory(group=group, is_public=state != "private")
            media.tags.add(TagFactory())
            notes = [
                note_on(media),
                note_on(media, "http://old.site/api/v1/archive/{}/"),
                note_on(media),
            ]
            notes[2].put_in_bin()
            items += [media, *notes]
            if state == "binned":
                media.put_in_bin()
            if state == "taken away":
                MediaStore.objects.filter(pk=media.pk).update(is_delete=True)
            if state == "erased":
                MediaStore.objects.filter(pk=media.pk).delete()
    lost = AnnotationFactory(media_reference_id="nowhere", group=collections[0])
    return [*items, lost]


@pytest.mark.parametrize("name", ["visitor", "outsider", "member", "keeper"])
def test_each_step_holds_what_this_person_can_open(
    name, people, collections, everything
):
    client = client_for(people.get(name))
    blocks = blocks_of(exhibit_of(collections[0], *everything), client)
    assert len(blocks) == len(everything)
    for block in blocks:
        asked = one_by_one(block, client)
        kind, other = (
            ("recording", "note") if block["media_uuid"] else ("note", "recording")
        )
        assert block[kind] == asked
        assert block[other] is None
    opened = [b for b in blocks if b["recording"] or b["note"]]
    assert 0 < len(opened) < len(blocks)


def test_more_steps_do_not_take_more_trips(collections):
    def trips(count):
        items = []
        for _ in range(count):
            media = MediaStoreFactory(group=GroupFactory(), created_by=UserFactory())
            media.tags.add(TagFactory())
            note = note_on(media)
            note.tags.add(TagFactory())
            items += [media, note]
        exhibit = exhibit_of(collections[0], *items)
        with CaptureQueriesContext(connection) as asked:
            blocks = blocks_of(exhibit, client_for())
        assert all(b["recording"] or b["note"] for b in blocks)
        return len(asked)

    assert trips(12) == trips(2)


def test_the_same_recording_twice_shows_twice(collections):
    media = MediaStoreFactory(group=collections[0])
    blocks = blocks_of(exhibit_of(collections[0], media, media), client_for())
    assert [b["recording"]["uuid"] for b in blocks] == [str(media.uuid)] * 2


def test_an_exhibit_without_steps_opens(collections):
    assert blocks_of(exhibit_of(collections[0]), client_for()) == []


def test_the_list_of_exhibits_stays_small(collections):
    exhibit_of(collections[0], MediaStoreFactory(group=collections[0]))
    [exhibit] = client_for().get(f"{A}/exhibit/").data["results"]
    assert "recording" not in exhibit["blocks"][0]
