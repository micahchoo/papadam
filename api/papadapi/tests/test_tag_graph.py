"""The tags of a collection, and which of them are used together."""

import pytest
from rest_framework.test import APIClient

from papadapi.conftest import (
    AnnotationFactory,
    GroupFactory,
    MediaStoreFactory,
    TagFactory,
    UserFactory,
)

pytestmark = pytest.mark.django_db


@pytest.fixture
def group():
    return GroupFactory(is_public=True)


@pytest.fixture
def tags():
    return {name: TagFactory(name=name) for name in ("song", "rain", "secret")}


@pytest.fixture
def add(group, tags):
    def _add(*names, **fields):
        media = MediaStoreFactory(group=group, **fields)
        media.tags.set([tags[n] for n in names])
        return media

    return _add


def graph(group, user=None):
    client = APIClient()
    if user:
        client.force_authenticate(user)
    data = client.get(f"/api/v1/group/taggraph/{group.id}/").data
    names = {n["id"]: n["name"] for n in data["nodes"]}
    return (
        {n["name"]: n["value"] for n in data["nodes"]},
        {
            frozenset((names[k["source"]], names[k["target"]])): k["value"]
            for k in data["links"]
        },
        len(data["links"]),
    )


def test_counts_items_and_names_each_pair_once(group, add, tags):
    add("song", "rain")
    note_on = add("song", "rain")
    note = AnnotationFactory(group=group, media_reference_id=str(note_on.uuid))
    note.tags.set([tags["song"]])
    used, together, pairs = graph(group)
    assert used == {"song": 3, "rain": 2}
    assert together == {frozenset(("song", "rain")): 2}
    assert pairs == 1


def test_items_without_tags_add_no_nameless_tag(group, add):
    add()
    assert graph(group)[0] == {}


def test_deleted_recordings_do_not_count(group, add):
    add("song", "rain", is_delete=True)
    add("song")
    assert graph(group) == ({"song": 1}, {}, 0)


def test_a_visitor_learns_nothing_from_private_recordings(group, add):
    add("song", "secret", is_public=False)
    add("song")
    assert graph(group) == ({"song": 1}, {}, 0)
    member = UserFactory()
    group.users.add(member)
    assert graph(group, member)[0] == {"song": 2, "secret": 1}
