"""A tag goes on a recording or a note. A problem with a tag never costs a recording."""

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import connection
from django.db.models.signals import m2m_changed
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

A = "/api/v1"
TOO_LONG = "a" * 300


@pytest.fixture
def keeper():
    return UserFactory()


@pytest.fixture
def client(keeper):
    client = APIClient(raise_request_exception=False)
    client.force_authenticate(keeper)
    return client


@pytest.fixture
def song(keeper):
    group = GroupFactory()
    group.users.add(keeper, through_defaults={"role": "keeper"})
    return MediaStoreFactory(group=group)


@pytest.fixture
def note(song):
    return AnnotationFactory(media_reference_id=str(song.uuid), group=song.group)


# ── Each way to put a tag on something ────────────────────────────────────────


def upload(client, song, note, tags):
    sent = {
        "name": "New",
        "group": song.group.pk,
        "tags": tags,
        "upload": SimpleUploadedFile("a.mp3", b"sound", content_type="audio/mpeg"),
    }
    return client.post(f"{A}/archive/", sent, format="multipart")


def new_note(client, song, note, tags):
    sent = {"media_reference_id": str(song.uuid), "annotation_text": "x", "tags": tags}
    return client.post(f"{A}/annotate/", sent, format="multipart")


def changed_note(client, song, note, tags):
    return client.put(
        f"{A}/annotate/{note.uuid}/", {"tags": tags}, format="multipart"
    )


def answer(client, song, note, tags):
    sent = {"annotation_text": "x", "tags": tags}
    return client.post(
        f"{A}/media-relation/replies/{note.uuid}/", sent, format="multipart"
    )


def added_to_recording(client, song, note, tags):
    sent = {"tags": tags.split(",")}
    return client.put(f"{A}/archive/add_tag/{song.uuid}/", sent, format="json")


def added_to_note(client, song, note, tags):
    sent = {"tags": tags.split(",")}
    return client.put(f"{A}/annotate/add_tag/{note.uuid}/", sent, format="json")


every_way = pytest.mark.parametrize(
    "put",
    [upload, new_note, changed_note, answer, added_to_recording, added_to_note],
)


def ids(response):
    assert response.status_code in (200, 201), response.data
    return [tag["id"] for tag in response.data["tags"]]


def names(response):
    assert response.status_code in (200, 201), response.data
    return sorted(tag["name"] for tag in response.data["tags"])


def count_of(client, name):
    [count] = [t["count"] for t in client.get(f"{A}/tags/").data if t["name"] == name]
    return count


def made_alone(client, song, note, tags):
    return client.post(f"{A}/tags/", {"name": tags}, format="json")


@every_way
def test_a_tag_that_is_there_is_used_again(client, song, note, put):
    rain = TagFactory(name="rain")
    assert ids(put(client, song, note, " Rain")) == [rain.pk]


def test_a_tag_made_alone_is_the_same_tag(client, song, note):
    made = made_alone(client, song, note, " Rain ")
    assert (made.status_code, made.data["name"]) == (201, "rain")
    again = made_alone(client, song, note, "RAIN")
    assert (again.status_code, again.data) == (201, made.data)
    assert ids(added_to_note(client, song, note, "rain")) == [made.data["id"]]


@pytest.mark.parametrize("name", ["", "  ", TOO_LONG])
def test_a_tag_made_alone_needs_a_good_name(client, song, note, name):
    assert made_alone(client, song, note, name).status_code == 400


def test_the_admin_pages_make_no_second_tag(admin_client):
    TagFactory(name="rain")
    sent = {"name": "Rain", "count": 1}
    refused = admin_client.post("/nimda/common/tags/add/", sent)
    assert refused.status_code == 200  # the form again, with what is wrong
    assert refused.context["errors"]


def test_a_tag_that_somebody_else_makes_at_this_moment_is_used(client, song, note):
    """Theirs arrives after we looked for it and before we store ours."""
    theirs = []

    def first(execute, sql, params, many, context):
        if not theirs and sql.startswith("INSERT") and "common_tags" in sql:
            theirs.append(None)
            theirs[0] = TagFactory(name="rain").pk
        return execute(sql, params, many, context)

    with connection.execute_wrapper(first):
        assert ids(added_to_note(client, song, note, "rain")) == theirs


@every_way
def test_one_tag_for_doubles_capitals_and_spaces_and_none_for_nothing(
    client, song, note, put
):
    TagFactory(name="song")
    sent = put(client, song, note, "Rain, rain ,, RAIN,rain, Song")
    assert names(sent) == ["rain", "song"]


@every_way
def test_a_tag_that_is_too_long_is_refused_and_nothing_is_stored(
    client, song, note, put
):
    before = MediaStore.objects.count(), Annotation.objects.count()
    refused = put(client, song, note, f"rain,{TOO_LONG}")
    assert refused.status_code == 400
    assert "100" in str(refused.data["tags"])
    assert (MediaStore.objects.count(), Annotation.objects.count()) == before
    assert "rain" not in [t["name"] for t in client.get(f"{A}/tags/").data]


@every_way
def test_five_tags_take_as_many_trips_as_one(client, song, note, put):
    # The first request also fills what the server keeps in memory
    put(client, song, note, "warm")
    with CaptureQueriesContext(connection) as one:
        assert put(client, song, note, "a").status_code < 300
    with CaptureQueriesContext(connection) as five:
        assert put(client, song, note, "b,c,d,e,f").status_code < 300
    assert len(five) <= len(one)


# ── The count ─────────────────────────────────────────────────────────────────


def test_the_count_is_right_after_each_step(client, song, note):
    upload(client, song, note, "rain")
    assert count_of(client, "rain") == 1
    new_note(client, song, note, "rain")
    assert count_of(client, "rain") == 2
    added_to_recording(client, song, note, "rain")
    assert count_of(client, "rain") == 3
    changed_note(client, song, note, "rain,song")
    assert (count_of(client, "rain"), count_of(client, "song")) == (4, 1)
    changed_note(client, song, note, "song")
    assert count_of(client, "rain") == 3
    [rain] = ids(added_to_recording(client, song, note, "rain"))
    client.put(f"{A}/archive/remove_tag/{song.uuid}/", {"tags": [rain]}, format="json")
    assert count_of(client, "rain") == 2


def test_the_count_includes_what_is_in_the_bin(client, song, note):
    added_to_note(client, song, note, "rain")
    note.refresh_from_db()
    note.put_in_bin()
    upload(client, song, note, "rain")
    assert count_of(client, "rain") == 2


def test_the_count_is_right_after_a_change_of_many(client, song):
    songs = [song, *MediaStoreFactory.create_batch(2, group=song.group)]
    sent = {"recordings": [str(s.uuid) for s in songs], "tag": "Rain"}
    changed = client.post(
        f"{A}/group/{song.group.pk}/change-many/", sent, format="json"
    )
    assert changed.status_code == 200
    assert count_of(client, "rain") == len(songs)


def test_a_collection_of_hundreds_can_be_changed_at_once(client, song):
    many = [MediaStore(name="Tape", group=song.group) for _ in range(501)]
    MediaStore.objects.bulk_create(many)
    chosen = {"recordings": [tape.uuid for tape in many], "tag": "tape"}
    sent = client.post(f"{A}/group/{song.group.pk}/change-many/", chosen, format="json")
    assert sent.json() == {"changed": len(many)}
    assert count_of(client, "tape") == len(many)


def test_a_copy_counts_too(client, song, note):
    added_to_recording(client, song, note, "rain")
    sent = {"from_group": song.group.pk, "to_group": song.group.pk, "copy_tags": True}
    copy = client.put(f"{A}/archive/copy/{song.uuid}/", sent, format="json")
    assert names(copy) == ["rain"]
    assert count_of(client, "rain") == 2


@pytest.mark.parametrize("with_tags", [True, False])
def test_the_notes_of_a_copy_have_tags_if_the_copy_has(client, song, note, with_tags):
    added_to_note(client, song, note, "rain,song")
    sent = {
        "from_group": song.group.pk,
        "to_group": song.group.pk,
        "copy_tags": with_tags,
        "copy_annotations": True,
    }
    made = client.put(f"{A}/archive/copy/{song.uuid}/", sent, format="json")
    [copy] = client.get(f"{A}/annotate/search/{made.data['uuid']}/").data
    assert sorted(t["name"] for t in copy["tags"]) == ["rain", "song"] * with_tags
    assert count_of(client, "rain") == 1 + with_tags


# ── Taking tags away ──────────────────────────────────────────────────────────


def test_a_tag_that_is_not_there_takes_nothing_away(client, song, note):
    [rain] = ids(added_to_recording(client, song, note, "rain"))
    address = f"{A}/archive/remove_tag/{song.uuid}/"
    other = TagFactory().pk
    refused = client.put(address, {"tags": [rain, other]}, format="json")
    assert refused.status_code == 404
    assert names(client.get(f"{A}/archive/{song.uuid}/")) == ["rain"]


# ── The recording comes first ─────────────────────────────────────────────────


# Without the one transaction of a test, which the failure would break
@pytest.mark.django_db(transaction=True)
def test_a_failure_while_tagging_keeps_the_recording(client, song, note):
    def fail(**_):
        raise RuntimeError("the database went away")

    links = MediaStore.tags.through
    m2m_changed.connect(fail, sender=links)
    try:
        failed = upload(client, song, note, "rain")
    finally:
        m2m_changed.disconnect(fail, sender=links)
    assert failed.status_code == 500
    kept = MediaStore.objects.get(name="New")
    assert kept.upload.storage.exists(kept.upload.name)
