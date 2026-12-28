"""Notes in a list: as many database trips for many as for few. And a recording
that only stores its state leaves its notes alone."""

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext
from rest_framework.test import APIClient

from papadapi.annotate.models import Annotation
from papadapi.archive.models import MediaStore
from papadapi.conftest import (
    AnnotationFactory,
    GroupFactory,
    MediaStoreFactory,
    TagFactory,
    UserFactory,
)

pytestmark = pytest.mark.django_db

FEW, MANY = 1, 5


@pytest.fixture
def keeper():
    return UserFactory()


@pytest.fixture
def client(keeper):
    client = APIClient()
    client.force_authenticate(keeper)
    return client


@pytest.fixture
def song(keeper):
    group = GroupFactory()
    group.users.add(keeper, through_defaults={"role": "keeper"})
    return MediaStoreFactory(group=group)


def notes_on(media, count, **more):
    """Each with its own author and tag."""
    made = []
    for _ in range(count):
        note = AnnotationFactory(
            media_reference_id=str(media.uuid),
            group=media.group,
            created_by=UserFactory(),
            **more,
        )
        note.tags.add(TagFactory())
        made.append(note)
    return made


def of_the_recording(song, count):
    return f"/api/v1/annotate/search/{song.uuid}/", notes_on(song, count)


def of_the_collection(song, count):
    return f"/api/v1/annotate/?group={song.group.pk}", notes_on(song, count)


def answers_to_a_note(song, count):
    parent = AnnotationFactory(media_reference_id=str(song.uuid), group=song.group)
    address = f"/api/v1/media-relation/replies/{parent.uuid}/"
    return address, notes_on(song, count, reply_to=parent)


def that_point_to_the_recording(song, count):
    kind = Annotation.AnnotationType.MEDIA_REF
    more = {"annotation_type": kind, "media_ref_uuid": song.uuid}
    address = f"/api/v1/media-relation/media-refs/{song.uuid}/"
    return address, notes_on(song, count, **more)


def in_the_bin(song, count):
    made = notes_on(song, count)
    for note in made:
        note.put_in_bin()
    return f"/api/v1/media-relation/bin/{song.group.pk}/", made


def listed(answer):
    assert answer.status_code == 200
    found = answer.data
    if isinstance(found, dict):
        found = found["notes"] if "notes" in found else found["results"]
    return {
        str(n["uuid"]): (n["created_by"]["username"], [t["name"] for t in n["tags"]])
        for n in found
    }


def trips(client, place, song, count):
    """Also checks that the list has each note with its own author and tag."""
    address, made = place(song, count)
    client.get(address)  # what is read once and kept does not count
    with CaptureQueriesContext(connection) as asked:
        answer = client.get(address)
    assert listed(answer) == {
        str(n.uuid): (n.created_by.username, [t.name for t in n.tags.all()])
        for n in made
    }
    return len(asked)


def few_and_many(client, place, song):
    few = trips(client, place, song, FEW)
    Annotation.objects.all().delete()
    return few, trips(client, place, song, MANY)


@pytest.mark.parametrize(
    "place",
    [
        of_the_recording,
        of_the_collection,
        answers_to_a_note,
        that_point_to_the_recording,
    ],
)
def test_many_notes_cost_no_more_trips_than_few(client, song, place):
    few, many = few_and_many(client, place, song)
    assert many == few


def test_the_bin_asks_only_who_may_change_each_note(client, song):
    few, many = few_and_many(client, in_the_bin, song)
    assert many - few <= MANY - FEW


def test_the_lists_show_a_change_of_tags_at_once(client, song):
    address, [note] = of_the_recording(song, 1)
    [old], new = note.tags.all(), TagFactory()

    def names(answer):
        assert answer.status_code == 200
        return {t["name"] for t in answer.data["tags"]}

    def in_list():
        [(_, tags)] = listed(client.get(address)).values()
        return set(tags)

    assert in_list() == {old.name}
    add = f"/api/v1/annotate/add_tag/{note.uuid}/"
    added = client.put(add, {"tags": [new.name]}, "json")
    assert names(added) == in_list() == {old.name, new.name}
    remove = f"/api/v1/annotate/remove_tag/{note.uuid}/"
    removed = client.put(remove, {"tags": [old.pk]}, "json")
    assert names(removed) == in_list() == {new.name}
    changed = client.patch(f"/api/v1/annotate/{note.uuid}/", {"tags": "seeds"})
    assert names(changed) == in_list() == {"seeds"}


@pytest.mark.parametrize("how", [{}, {"update_fields": ["is_public"]}])
def test_notes_are_hidden_and_shown_with_their_recording(song, how):
    [made] = notes_on(song, 1)
    note = f"/api/v1/annotate/{made.uuid}/"
    visitor = APIClient()
    for is_public in (False, True):
        song.is_public = is_public
        song.save(**how)
        assert (visitor.get(note).status_code == 200) is is_public


def test_a_recording_that_stores_its_state_does_not_look_for_notes(song):
    notes_on(song, 1)
    song.media_processing_status = MediaStore.ProcessingStatus.STREAM_COMPLETED
    with CaptureQueriesContext(connection) as asked:
        song.save(update_fields=["media_processing_status"])
    table = Annotation._meta.db_table
    assert asked.captured_queries
    assert not [q for q in asked.captured_queries if table in q["sql"]]


def test_a_new_recording_does_not_look_for_notes(song):
    notes_on(song, 1)
    with CaptureQueriesContext(connection) as asked:
        MediaStoreFactory(group=song.group)
    table = Annotation._meta.db_table
    assert asked.captured_queries
    assert not [q for q in asked.captured_queries if table in q["sql"]]
