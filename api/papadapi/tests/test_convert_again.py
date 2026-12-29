"""A conversion that failed or got stuck can be tried again."""

from datetime import timedelta
from unittest.mock import patch

import pytest
from django.core.management import call_command
from django.utils import timezone
from rest_framework.test import APIClient

from papadapi.archive.conversion import failed_conversions
from papadapi.archive.models import MediaStore
from papadapi.conftest import GroupFactory, MediaStoreFactory, UserFactory

pytestmark = pytest.mark.django_db
S = MediaStore.ProcessingStatus


@pytest.fixture
def owner():
    return UserFactory()


@pytest.fixture
def make(owner):
    group = GroupFactory(is_public=True)
    group.users.add(owner, through_defaults={"role": "contributor"})

    def _make(status, hours_ago=0, **fields):
        fields = {"file_extension": "audio/mpeg", **fields}
        media = MediaStoreFactory(group=group, created_by=owner, **fields)
        MediaStore.objects.filter(pk=media.pk).update(
            media_processing_status=status,
            updated_at=timezone.now() - timedelta(hours=hours_ago),
        )
        return media

    return _make


@pytest.fixture
def queue():
    with patch("papadapi.archive.conversion.enqueue_after", return_value="j1") as q:
        yield q


def client_for(user):
    client = APIClient()
    if user:
        client.force_authenticate(user)
    return client


@pytest.mark.parametrize(
    ("status", "hours_ago", "fields", "failed"),
    [
        (S.PROCESSING_ERROR, 0, {}, True),
        (S.STREAM_UPLOAD_ERROR, 0, {}, True),
        (S.PROCESSING_STARTED, 0, {}, False),
        (S.PROCESSING_STARTED, 5, {}, False),  # a long film
        (S.PROCESSING_STARTED, 8, {}, True),  # the worker was stopped
        (S.YET_TO_PROCESS, 20, {}, False),  # behind other films
        (S.YET_TO_PROCESS, 26, {}, True),  # the queue has dropped it
        (S.STREAM_COMPLETED, 99, {}, False),
        (S.PROCESSING_ERROR, 0, {"file_extension": "image/png"}, False),
    ],
)
def test_when_it_may_be_tried_again(
    make, owner, queue, status, hours_ago, fields, failed
):
    media = make(status, hours_ago, **fields)
    url = f"/api/v1/archive/{media.uuid}/"
    client = client_for(owner)
    assert client.get(url).data["conversion_failed"] is failed
    assert failed_conversions().filter(pk=media.pk).exists() is failed
    assert client.post(url + "convert/").status_code == (200 if failed else 409)
    assert queue.called is failed


def test_a_second_press_queues_nothing(make, owner, queue):
    url = f"/api/v1/archive/{make(S.PROCESSING_STARTED, 8).uuid}/convert/"
    client = client_for(owner)
    assert client.post(url).data["job_id"] == "j1"
    assert client.post(url).status_code == 409
    assert queue.call_count == 1


def test_with_the_queue_away_it_can_be_tried_again_at_once(make, owner, queue):
    url = f"/api/v1/archive/{make(S.PROCESSING_ERROR).uuid}/convert/"
    client = client_for(owner)
    queue.side_effect = ConnectionError
    refused = client.post(url)
    assert refused.data["job_id"] is None
    assert refused.data["conversion_failed"] is True
    queue.side_effect = None
    assert client.post(url).data["job_id"] == "j1"


def test_others_cannot_start_work_on_the_server(make, queue):
    url = f"/api/v1/archive/{make(S.PROCESSING_ERROR).uuid}/convert/"
    for user in (None, UserFactory()):
        assert client_for(user).post(url).status_code in (401, 403)
    assert not queue.called


def test_the_command_takes_all_old_recordings_and_nothing_else(make, queue):
    old = make(S.STREAM_COMPLETED)
    make(S.STREAM_COMPLETED, stream_name="stream/x/main.m3u8")
    make(S.STREAM_COMPLETED, is_delete=True)
    make(S.MEDIA_UNKNOWN, file_extension="image/png")
    call_command("convert_missing")
    assert [call.args[1] for call in queue.call_args_list] == [old.pk]


def test_an_edit_during_the_start_of_a_conversion_stays(make, owner, queue):
    recordings = [make(S.PROCESSING_ERROR, name="Rain") for _ in range(2)]
    addresses = [f"/api/v1/archive/{media.uuid}/" for media in recordings]
    client = client_for(owner)

    def edit_all(*args, **kwargs):
        """The command has read both, and stored only the first."""
        for address in addresses:
            assert client.patch(address, {"name": "The flood"}).status_code == 200
        queue.side_effect = None
        return "j1"

    queue.side_effect = edit_all
    call_command("convert_missing")
    assert queue.call_count == len(recordings)
    for address in addresses:
        seen = client.get(address).data
        assert seen["name"] == "The flood"
        assert seen["media_processing_status"] == S.YET_TO_PROCESS
