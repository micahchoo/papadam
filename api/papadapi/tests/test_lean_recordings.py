"""Recordings in a list: as many database trips for many as for few, and no names
of members in them."""

import json

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext
from rest_framework.test import APIClient

from papadapi.common.models import Question
from papadapi.conftest import (
    GroupFactory,
    MediaStoreFactory,
    TagFactory,
    UserFactory,
)

pytestmark = pytest.mark.django_db

KEEPER = {"role": "keeper"}


def client_for(person=None):
    client = APIClient()
    if person:
        client.force_authenticate(person)
    return client


@pytest.fixture
def keeper():
    return UserFactory()


def a_collection(keeper, **more):
    group = GroupFactory(**more)
    group.users.add(keeper, through_defaults=KEEPER)
    group.extra_group_questions.add(Question.objects.create(question="Which village?"))
    return group


def recordings(count, keeper, group=None):
    """Each with its own maker and tag, and its own collection unless one is given."""
    made = []
    for _ in range(count):
        media = MediaStoreFactory(
            group=group or a_collection(keeper),
            speaker="Asha",
            created_by=UserFactory(),
        )
        media.tags.add(TagFactory())
        made.append(media)
    return made


def the_archive(client, keeper, count):
    recordings(count, keeper)
    return "/api/v1/archive/?searchFrom=my_collections&page_size=50"


def similar(client, keeper, count):
    first, *_ = recordings(count + 1, keeper)
    return f"/api/v1/archive/{first.uuid}/similar/"


def a_play_list(client, keeper, count):
    wanted = [str(m.uuid) for m in recordings(count, keeper)]
    body = {"name": "Rain", "recordings": wanted}
    made = client.post("/api/v1/lists/", body, format="json")
    return f"/api/v1/lists/{made.data['uuid']}/"


def a_thing(client, keeper, count):
    wanted = [str(m.uuid) for m in recordings(count, keeper)]
    body = {"name": "Loom", "kind": "object", "recordings": wanted}
    group = a_collection(keeper)
    made = client.post(f"/api/v1/group/{group.pk}/things/", body, format="json")
    return f"/api/v1/things/{made.data['uuid']}/"


def the_bin(client, keeper, count):
    group = a_collection(keeper)
    for media in recordings(count, keeper, group):
        media.put_in_bin()
    return f"/api/v1/media-relation/bin/{group.pk}/"


def oai(client, keeper, count):
    recordings(count, keeper)
    return "/api/v1/oai/?verb=ListRecords&metadataPrefix=oai_dc"


def trips(client, address):
    client.get(address)  # what is read once and kept does not count
    with CaptureQueriesContext(connection) as seen:
        answer = client.get(address)
    assert answer.status_code == 200
    return len(seen), answer


FEW, MANY = 1, 5


def trips_for_few_and_many(place):
    def ask(count):
        person = UserFactory()
        client = client_for(person)
        return trips(client, place(client, person, count))

    few, short = ask(FEW)
    many, long = ask(MANY)
    assert len(long.content) > 2 * len(short.content)  # it did show more
    return few, many


@pytest.mark.parametrize("place", [the_archive, similar, a_play_list, a_thing, oai])
def test_many_recordings_cost_no_more_trips_than_few(place):
    few, many = trips_for_few_and_many(place)
    assert many == few


def test_the_bin_asks_only_who_may_change_each_recording():
    few, many = trips_for_few_and_many(the_bin)
    assert many - few <= MANY - FEW


@pytest.mark.parametrize("address", ["/api/v1/archive/", "/api/v1/archive/{uuid}/"])
def test_a_visitor_gets_the_collection_without_its_members(address):
    keeper = UserFactory(username="grandmother_of_the_river")
    group = a_collection(keeper, name="River songs", is_public=True)
    media = MediaStoreFactory(group=group)
    answer = client_for().get(address.format(uuid=media.uuid))
    body = answer.content.decode()
    assert keeper.username not in body
    shown = json.loads(body)
    recording = shown["results"][0] if "results" in shown else shown
    assert recording["group"]["id"] == group.pk
    assert recording["group"]["name"] == "River songs"
    assert recording["group"]["is_public"] is True
    asked = [q["question"] for q in recording["group"]["extra_group_questions"]]
    assert asked == ["Which village?"]


def test_each_answer_to_a_change_shows_the_change(keeper):
    client = client_for(keeper)
    home, away = a_collection(keeper), a_collection(keeper)
    old, new = TagFactory(), TagFactory()
    media = MediaStoreFactory(group=home)
    media.tags.add(old)

    def tags(answer):
        assert answer.status_code == 200
        return {t["name"] for t in answer.data["tags"]}

    at = f"/api/v1/archive/{media.uuid}/"
    add = f"/api/v1/archive/add_tag/{media.uuid}/"
    remove = f"/api/v1/archive/remove_tag/{media.uuid}/"
    assert tags(client.put(add, {"tags": [new.name]}, "json")) == {old.name, new.name}
    assert tags(client.put(remove, {"tags": [old.pk]}, "json")) == {new.name}
    changed = client.put(at, {"name": "Second name"}, "json")
    assert changed.data["name"] == "Second name"
    assert tags(changed) == tags(client.get(at)) == {new.name}

    wanted = {"from_group": home.pk, "to_group": away.pk, "copy_tags": True}
    copied = client.put(f"/api/v1/archive/copy/{media.uuid}/", wanted, "json")
    assert copied.data["group"]["id"] == away.pk
    assert tags(copied) == {new.name}
