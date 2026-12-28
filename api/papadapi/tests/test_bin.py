"""Delete, change your mind, or let the waiting time end."""

from datetime import timedelta

import pytest
from django.core.files.base import ContentFile
from django.core.files.storage import default_storage
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.utils import timezone
from rest_framework.test import APIClient

from papadapi.annotate.models import Annotation
from papadapi.archive.models import MediaStore
from papadapi.common.bin import erase_due
from papadapi.common.tasks import erase_closed_collections
from papadapi.conftest import (
    AnnotationFactory,
    GroupFactory,
    MediaStoreFactory,
    UserFactory,
)
from papadapi.things.models import Thing, ToDo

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


# ── Files ────────────────────────────────────────────────────────────────────


@pytest.fixture
def later(django_capture_on_commit_callbacks):
    """Let the waiting time of everything in the bin end"""

    def _later(days=8):
        with django_capture_on_commit_callbacks(execute=True):
            erase_due(timezone.now() + timedelta(days=days))

    return _later


def store(name):
    return default_storage.save(name, ContentFile(b"x"))


@pytest.fixture
def files(media, note):
    """A recording and a note with every kind of file"""
    names = {
        "upload": store(f"archive/{media.uuid}.mp3"),
        "transcript": store(f"transcripts/{media.uuid}.vtt"),
        "main": store(f"stream/{media.uuid}/main.m3u8"),
        "part": store(f"stream/{media.uuid}/stream_64k0.ts"),
        "sound": store(f"annotate/audio/{note.pk}/a_.m3u8"),
        "sound part": store(f"annotate/audio/{note.pk}/a_0.ts"),
    }
    MediaStore.objects.filter(pk=media.pk).update(
        upload=names["upload"],
        transcript_name=names["transcript"],
        stream_name=names["main"],
    )
    Annotation.objects.filter(pk=note.pk).update(annotation_audio=names["sound"])
    return names


def left(files):
    return {kind for kind, name in files.items() if default_storage.exists(name)}


def test_the_files_stay_while_it_is_in_the_bin(author, media, files, later):
    author.delete(url(media))
    later(days=6)
    assert left(files) == set(files)


def test_all_files_go_when_it_is_erased(author, media, files, later):
    neighbour = store("archive/neighbour.mp3")
    author.delete(url(media))
    later()
    assert left(files) == set()
    assert default_storage.exists(neighbour)


def test_a_copy_keeps_the_files_until_it_is_erased_too(
    author, group, media, note, files, later
):
    data = {"from_group": group.id, "to_group": group.id, "copy_annotations": True}
    copy = author.put(f"/api/v1/archive/copy/{media.uuid}/", data, format="json").data
    author.delete(url(media))
    later()
    assert left(files) == set(files)
    author.delete(f"/api/v1/archive/{copy['uuid']}/")
    later()
    assert left(files) == set()


def test_a_file_of_today_stays(
    author, media, files, django_capture_on_commit_callbacks
):
    author.delete(url(media))
    MediaStore.objects.filter(pk=media.pk).update(delete_at=timezone.now())
    with django_capture_on_commit_callbacks(execute=True):
        erase_due()
    assert not MediaStore.objects.filter(pk=media.pk).exists()
    assert "upload" in left(files)


def test_an_uploaded_playlist_never_takes_its_folder_along(author, media, later):
    neighbour = store("archive/other-person.mp3")
    own = store("archive/x.m3u8")
    MediaStore.objects.filter(pk=media.pk).update(upload=own)
    author.delete(url(media))
    later()
    assert default_storage.exists(neighbour)
    assert not default_storage.exists(own)


def test_a_missing_file_does_not_keep_the_others(author, media, files, later):
    default_storage.delete(files["upload"])
    author.delete(url(media))
    later()
    assert left(files) == set()


def test_an_erased_collection_takes_its_files(
    group, media, files, django_capture_on_commit_callbacks
):
    type(group).objects.filter(pk=group.pk).update(
        is_active=False, delete_at=timezone.now()
    )
    with django_capture_on_commit_callbacks(execute=True):
        erase_closed_collections(timezone.now() + timedelta(days=8))
    assert not MediaStore.objects.filter(pk=media.pk).exists()
    assert left(files) == set()


def fill_bin(group, author, count):
    """Something of each kind from each of two people. Returns what *author* made."""
    mine = set()
    for maker in (author.user, UserFactory()):
        gone = {"group": group, "created_by": maker, "is_delete": True}
        gone["delete_at"] = timezone.now()
        for _ in range(count):
            there = MediaStoreFactory(group=group)
            made = [
                MediaStoreFactory(**gone),
                AnnotationFactory(media_reference_id=str(there.uuid), **gone),
                Thing.objects.create(name="Pot", **gone),
                ToDo.objects.create(text="Call them", **gone),
            ]
            if maker == author.user:
                mine |= {str(item.uuid) for item in made}
    return mine


def all_in_bin(client, group):
    data = client.get(f"/api/v1/media-relation/bin/{group.id}/").data
    return {str(item["uuid"]) for kind in data.values() for item in kind}


def test_each_role_sees_its_own_part_of_the_bin(author, group):
    mine = fill_bin(group, author, 2)
    everything = all_in_bin(person(group, "keeper"), group)
    assert mine < everything
    assert len(everything) == 2 * len(mine)
    assert all_in_bin(author, group) == mine
    for role in ("contributor", "listener"):
        assert all_in_bin(person(group, role), group) == set()
    stranger = APIClient()
    stranger.force_authenticate(UserFactory())
    assert all_in_bin(stranger, group) == set()


def test_a_full_bin_does_not_take_more_trips(author):
    def trips(count):
        group = GroupFactory()
        group.users.add(author.user, through_defaults={"role": "contributor"})
        mine = fill_bin(group, author, count)
        with CaptureQueriesContext(connection) as asked:
            assert all_in_bin(author, group) == mine
        return len(asked)

    assert trips(2) == trips(20)
