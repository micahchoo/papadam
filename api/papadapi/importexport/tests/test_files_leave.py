"""The file of an export or an import leaves the storage with its account."""

from unittest.mock import patch

import pytest
from django.core.files.base import ContentFile
from django.core.files.storage import default_storage
from django.db import transaction
from rest_framework.test import APIClient

from papadapi.conftest import GroupFactory, MediaStoreFactory, UserFactory
from papadapi.importexport import tasks
from papadapi.importexport.models import IERequest

pytestmark = pytest.mark.django_db

PASSWORD = "testpass123"


@pytest.fixture
def keeper():
    return UserFactory()


@pytest.fixture
def songs(keeper):
    """A second member, so that the first one may delete their account."""
    group = GroupFactory()
    group.users.add(keeper, UserFactory())
    MediaStoreFactory(group=group, upload=ContentFile(b"rain", "rain.mp3"))
    return group


def client_for(person):
    client = APIClient()
    client.force_authenticate(person)
    return client


def ask(person, group, kind="group"):
    with patch("papadapi.importexport.views.enqueue_after") as enqueue:
        r = client_for(person).post("/api/v1/export/", {"type": kind, "id": group.id})
    assert r.status_code == 200, r.data
    return enqueue.call_args.args[1]


def take_out(person, group, kind="group"):
    number = ask(person, group, kind)
    assert tasks._export_sync(number)
    return IERequest.objects.get(pk=number).requested_file.name


def bring_in(person, group):
    with default_storage.open(take_out(person, group)) as bundle:
        upload = ContentFile(bundle.read(), "songs.tar")
    with patch("papadapi.importexport.views.enqueue_after") as enqueue:
        r = client_for(person).post(
            "/api/v1/import/",
            {"upload": upload, "ie_metadata": '{"type": "group"}'},
            format="multipart",
        )
    assert r.status_code == 200, r.data
    return IERequest.objects.get(pk=enqueue.call_args.args[1]).requested_file.name


def delete_account(person):
    r = client_for(person).delete("/auth/users/me/", {"current_password": PASSWORD})
    assert r.status_code == 204, r.data


def stored():
    """The files of every export and import that are in the storage now."""
    try:
        return {f"export/{name}" for name in default_storage.listdir("export")[1]}
    except FileNotFoundError:
        return set()


def test_the_files_of_an_account_leave_with_it_and_no_others(
    keeper, songs, django_capture_on_commit_callbacks
):
    before = stored()
    mine = {
        take_out(keeper, songs),
        take_out(keeper, songs, "folders"),
        bring_in(keeper, songs),
    }
    other = take_out(songs.users.exclude(pk=keeper.pk).get(), songs)
    recording = songs.mediastore_set.get().upload.name
    assert mine <= stored()
    with django_capture_on_commit_callbacks(execute=True):
        delete_account(keeper)
    assert not mine & stored()
    assert other in stored()
    assert default_storage.exists(recording)
    # The bundle that bring_in() read was an export of the same account
    assert stored() - before == {other}


def test_a_deletion_that_is_undone_keeps_the_file(
    keeper, songs, django_capture_on_commit_callbacks
):
    name = take_out(keeper, songs)
    with django_capture_on_commit_callbacks(execute=True), transaction.atomic():
        delete_account(keeper)
        assert not IERequest.objects.filter(requested_file=name).exists()
        transaction.set_rollback(True)
    assert name in stored()
    assert IERequest.objects.filter(requested_file=name).exists()


def test_a_file_that_a_recording_uses_too_stays(
    keeper, songs, django_capture_on_commit_callbacks
):
    name = take_out(keeper, songs)
    MediaStoreFactory(group=songs, upload=name)
    with django_capture_on_commit_callbacks(execute=True):
        delete_account(keeper)
    assert name in stored()


@pytest.mark.parametrize("kind", ["group", "folders"])
def test_an_account_that_goes_during_its_export_leaves_no_file(
    keeper, songs, kind, django_capture_on_commit_callbacks
):
    before = stored()
    number = ask(keeper, songs, kind)
    save = default_storage.save

    def save_and_go(name, content, **more):
        kept = save(name, content, **more)
        assert kept in stored()
        delete_account(keeper)
        return kept

    with (
        django_capture_on_commit_callbacks(execute=True),
        patch.object(default_storage, "save", save_and_go),
    ):
        assert not tasks._export_sync(number)
    assert stored() == before


def test_removing_a_request_erases_its_file_once(
    keeper, songs, django_capture_on_commit_callbacks
):
    name = take_out(keeper, songs)
    number = IERequest.objects.get(requested_by=keeper).request_id
    with (
        patch("papadapi.common.bin.log") as log,
        django_capture_on_commit_callbacks(execute=True),
    ):
        r = client_for(keeper).delete(f"/api/v1/myierequests/{number}/")
    assert r.status_code == 204
    assert name not in stored()
    log.warning.assert_not_called()
