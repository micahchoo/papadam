"""What the list of collections and one collection say, and how many trips it takes."""

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext
from rest_framework.test import APIClient

from papadapi.conftest import (
    AnnotationFactory,
    GroupFactory,
    MediaStoreFactory,
    TagFactory,
    UserFactory,
)

pytestmark = pytest.mark.django_db

JOINED = "/api/v1/group/?membership=joined"
ONLY_IN_ONE_COLLECTION = {"users", "extra_group_questions", "tag_pictures"}


@pytest.fixture
def keeper():
    return UserFactory(username="keeper")


@pytest.fixture
def client(keeper):
    client = APIClient()
    client.force_authenticate(keeper)
    return client


def collection(keeper, *, people=0, recordings=0):
    group = GroupFactory()
    group.users.add(keeper, through_defaults={"role": "keeper"})
    group.users.add(*UserFactory.create_batch(people))
    MediaStoreFactory.create_batch(recordings, group=group)
    return group


def address(group):
    return f"/api/v1/group/{group.pk}/"


def trips(client, url):
    with CaptureQueriesContext(connection) as asked:
        assert client.get(url).status_code == 200
    return len(asked)


def roles(response):
    return {person["username"]: person["role"] for person in response.data["users"]}


def test_more_people_do_not_take_more_trips(client, keeper):
    small, big = collection(keeper, people=1), collection(keeper, people=8)
    assert trips(client, address(small)) == trips(client, address(big))


def test_more_collections_in_the_list_do_not_take_more_trips(client, keeper):
    collection(keeper, people=1, recordings=1)
    one = trips(client, JOINED)
    for _ in range(4):
        collection(keeper, people=3, recordings=2)
    assert len(client.get(JOINED).data["results"]) == 5
    assert trips(client, JOINED) == one


def test_the_list_counts_people_and_recordings_of_each_collection(client, keeper):
    empty = collection(keeper)
    full = collection(keeper, people=3, recordings=2)
    listed = {g["id"]: g for g in client.get(JOINED).data["results"]}
    for group in (empty, full):
        whole = client.get(address(group)).data
        assert whole["users_count"] == len(whole["users"])
        # All that the list says is also what the collection itself says
        assert listed[group.pk] == {k: whole[k] for k in listed[group.pk]}
    assert listed[empty.pk]["media_count"] == 0
    assert (listed[full.pk]["users_count"], listed[full.pk]["media_count"]) == (4, 2)


def test_the_list_leaves_out_what_only_one_collection_shows(client, keeper):
    group = collection(keeper)
    in_list = client.get(JOINED).data["results"][0]
    assert set(client.get(address(group)).data) - set(in_list) == ONLY_IN_ONE_COLLECTION


def test_who_joins_or_creates_gets_the_whole_collection(client, keeper):
    joined = client.post(f"{address(GroupFactory())}join/")
    made = client.post("/api/v1/group/", {"name": "River"})
    for answer, role in ((joined, "contributor"), (made, "keeper")):
        assert set(answer.data) >= ONLY_IN_ONE_COLLECTION
        assert roles(answer) == {keeper.username: role}
        assert answer.data["users_count"] == 1


def test_the_answer_to_a_change_of_people_is_the_new_state(client, keeper):
    """An answer from members that were read before the change would be wrong."""
    group, friend = collection(keeper), UserFactory(username="friend")
    who = {"user": str(friend.pk)}

    def put(what, **more):
        return client.put(f"/api/v1/group/{what}/{group.pk}/", {**who, **more})

    added = put("add_user")
    assert roles(added) == {"keeper": "keeper", "friend": "contributor"}
    assert added.data["users_count"] == 2
    assert roles(put("set_role", role="listener"))["friend"] == "listener"
    removed = put("remove_user")
    assert roles(removed) == {"keeper": "keeper"}
    assert removed.data["users_count"] == 1


def test_what_is_in_the_bin_is_not_counted(client, keeper):
    group = collection(keeper)
    rain, seeds = TagFactory(name="rain"), TagFactory(name="seeds")
    for binned in (False, True):
        tags = [rain, seeds] if binned else [rain]
        media = MediaStoreFactory(group=group, is_delete=binned)
        note = AnnotationFactory(group=group, is_delete=binned)
        media.tags.set(tags)
        note.tags.set(tags)
    whole = client.get(address(group)).data
    assert whole["media_count"] == 1
    assert client.get(JOINED).data["results"][0]["media_count"] == 1
    # One recording and one note
    tags = client.get(f"/api/v1/group/taggraph/{group.pk}/").data["nodes"]
    assert [(t["name"], t["value"]) for t in tags] == [("rain", 2)]
