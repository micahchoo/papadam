"""Delete, change your mind, or let the waiting time end."""

from datetime import timedelta

import pytest
from django.utils import timezone
from rest_framework.test import APIClient

from papadapi.annotate.models import Annotation
from papadapi.archive.models import MediaStore
from papadapi.common.bin import erase_due
from papadapi.conftest import (
    AnnotationFactory,
    GroupFactory,
    MediaStoreFactory,
    UserFactory,
)

pytestmark = pytest.mark.django_db


@pytest.fixture
def group():
    return GroupFactory(is_public=True, delete_wait_for=0)


def person(group, role="contributor"):
    user = UserFactory()
    group.users.add(user, through_defaults={"role": role})
    client = APIClient()
    client.force_authenticate(user)
    client.user = user
    return client


@pytest.fixture
def author(group):
    return person(group)


@pytest.fixture
def media(group, author):
    return MediaStoreFactory(group=group, created_by=author.user)


@pytest.fixture
def note(group, author, media):
    return AnnotationFactory(
        group=group, media_reference_id=str(media.uuid), created_by=author.user
    )


def url(item):
    kind = "archive" if isinstance(item, MediaStore) else "annotate"
    return f"/api/v1/{kind}/{item.uuid}/"


def bin_of(client, group):
    data = client.get(f"/api/v1/media-relation/bin/{group.id}/").data
    return (
        [m["uuid"] for m in data.get("recordings", [])],
        [n["uuid"] for n in data.get("notes", [])],
    )


def test_a_note_goes_to_the_bin_and_comes_back(author, group, note):
    assert author.delete(url(note)).status_code == 204
    assert author.get(url(note)).status_code == 404
    assert bin_of(author, group) == ([], [str(note.uuid)])
    assert author.post(url(note) + "restore/").data["uuid"] == str(note.uuid)
    assert author.get(url(note)).status_code == 200
    assert bin_of(author, group) == ([], [])


def test_nobody_opens_a_deleted_recording_or_its_notes(author, media, note):
    author.delete(url(media))
    for client in (author, APIClient()):
        assert client.get(url(media)).status_code == 404
        assert client.get(url(note)).status_code == 404


def test_a_recording_comes_back_with_its_notes_but_not_with_older_ones(
    author, group, media, note
):
    old = AnnotationFactory(
        group=group, media_reference_id=str(media.uuid), created_by=author.user
    )
    author.delete(url(old))
    author.delete(url(media))
    # The notes are not offered alone: their recording is not there
    assert bin_of(author, group) == ([str(media.uuid)], [])
    author.post(url(media) + "restore/")
    assert author.get(url(note)).status_code == 200
    assert bin_of(author, group) == ([], [str(old.uuid)])


def test_only_the_author_or_a_keeper_takes_something_back(author, group, media):
    author.delete(url(media))
    for client in (person(group), person(group, "listener"), APIClient()):
        assert client.post(url(media) + "restore/").status_code in (401, 403)
        assert bin_of(client, group) == ([], [])
    keeper = person(group, "keeper")
    assert bin_of(keeper, group) == ([str(media.uuid)], [])
    assert keeper.post(url(media) + "restore/").status_code == 200


def test_what_an_administrator_removed_stays_removed(author, group, media):
    MediaStore.objects.filter(pk=media.pk).update(is_delete=True)
    assert author.post(url(media) + "restore/").status_code == 404
    assert bin_of(author, group) == ([], [])
    erase_due(timezone.now() + timedelta(days=999))
    assert MediaStore.objects.filter(pk=media.pk).exists()


def test_erases_after_the_waiting_time_and_leaves_no_notes(author, media, note):
    author.delete(url(media))
    now = timezone.now()
    erase_due(now + timedelta(days=6))
    assert MediaStore.objects.filter(pk=media.pk).exists()
    erase_due(now + timedelta(days=8))
    assert not MediaStore.objects.filter(pk=media.pk).exists()
    assert not Annotation.objects.filter(pk=note.pk).exists()


def test_a_restored_recording_is_never_erased(author, media, note):
    author.delete(url(media))
    author.post(url(media) + "restore/")
    erase_due(timezone.now() + timedelta(days=999))
    assert MediaStore.objects.filter(pk=media.pk).exists()
    assert Annotation.objects.filter(pk=note.pk).exists()


def test_a_longer_waiting_time_of_the_collection_counts(author, group, media):
    group.delete_wait_for = 30
    group.save()
    author.delete(url(media))
    erase_due(timezone.now() + timedelta(days=29))
    assert MediaStore.objects.filter(pk=media.pk).exists()


def test_nobody_adds_a_note_to_a_deleted_recording(author, media):
    author.delete(url(media))
    data = {
        "media_reference_id": str(media.uuid),
        "annotation_text": "late",
        "media_target": "t=0,1",
    }
    assert author.post("/api/v1/annotate/", data).status_code == 403
