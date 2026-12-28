"""A phone that got no answer sends the same thing again. It must be made once."""

import time
import uuid
from threading import Barrier, Thread
from unittest.mock import AsyncMock, patch

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import connection
from rest_framework.test import APIClient

from papadapi.annotate.models import Annotation
from papadapi.archive.models import MediaStore
from papadapi.conftest import GroupFactory, MediaStoreFactory, UserFactory
from papadapi.tests.storage import InMemoryLinkedStorage

pytestmark = pytest.mark.django_db


@pytest.fixture(params=["recording", "note"])
def send(request):
    """Returns how to send one thing, and how to count what was made."""
    group = GroupFactory()
    media = MediaStoreFactory(group=group)

    def _send(person, chosen):
        if not group.users.contains(person):
            group.users.add(person)
        client = APIClient(raise_request_exception=False)
        client.force_authenticate(person)
        sound = SimpleUploadedFile("a.mp3", b"sound", "audio/mpeg")
        if request.param == "recording":
            url, form = "/api/v1/archive/", {"name": "A", "upload": sound}
            form["tags"] = "rain"
            form["group"] = group.pk
        else:
            url, form = "/api/v1/annotate/", {"annotation_audio": sound}
            form |= {
                "media_reference_id": str(media.uuid),
                "annotation_type": "audio",
                "media_target": "t=0,1",
                "tags": "rain",
            }
        return client.post(url, form | ({"uuid": chosen} if chosen else {}))

    _send.count = (
        (lambda: MediaStore.objects.exclude(pk=media.pk).count())
        if request.param == "recording"
        else Annotation.objects.count
    )
    return _send


def test_the_same_thing_sent_twice_is_made_once(send):
    person, chosen = UserFactory(), str(uuid.uuid4())
    first, second = send(person, chosen), send(person, chosen)
    assert first.data["uuid"] == second.data["uuid"] == chosen
    assert second.status_code < 300
    assert send.count() == 1


def test_nobody_gets_or_replaces_a_thing_of_another_person(send):
    chosen = str(uuid.uuid4())
    send(UserFactory(), chosen)
    refused = send(UserFactory(), chosen)
    assert refused.status_code == 400
    assert "uuid" in refused.data
    assert send.count() == 1


def test_a_broken_id_is_refused_and_no_id_is_fine(send):
    person = UserFactory()
    assert send(person, "../1").status_code == 400
    assert send(person, None).data["uuid"] != send(person, None).data["uuid"]


@pytest.fixture
def _no_queue():
    with patch("papadapi.queue.create_pool", AsyncMock(side_effect=ConnectionError)):
        yield


@pytest.mark.usefixtures("_no_queue")
def test_it_is_kept_and_answered_when_the_queue_is_away(send):
    answer = send(UserFactory(), str(uuid.uuid4()))
    assert answer.status_code < 300
    assert [tag["name"] for tag in answer.data["tags"]] == ["rain"]
    assert send.count() == 1


# These run without the one transaction of a test, which a failure would break
@pytest.mark.django_db(transaction=True)
def test_a_file_that_cannot_be_stored_leaves_nothing_and_can_come_again(send):
    person, chosen = UserFactory(), str(uuid.uuid4())
    with patch.object(InMemoryLinkedStorage, "save", side_effect=OSError("full")):
        assert send(person, chosen).status_code == 500
    assert send.count() == 0
    assert send(person, chosen).data["uuid"] == chosen
    assert send.count() == 1


@pytest.mark.django_db(transaction=True)
def test_a_failure_after_it_is_stored_does_not_cost_it(send):
    person, chosen = UserFactory(), str(uuid.uuid4())
    with patch(
        "papadapi.common.activity.Activity.objects.create", side_effect=RuntimeError
    ):
        assert send(person, chosen).status_code == 500
    assert send.count() == 1
    again = send(person, chosen)
    assert again.status_code < 300
    assert again.data["uuid"] == chosen
    assert [tag["name"] for tag in again.data["tags"]] == ["rain"]
    assert send.count() == 1


@pytest.mark.django_db(transaction=True)
def test_the_same_thing_sent_twice_at_the_same_moment_is_made_once(send):
    if connection.vendor != "postgresql":
        pytest.skip("SQLite in memory has one connection")
    person, chosen = UserFactory(), str(uuid.uuid4())
    send(person, None)  # now they are a member, so the threads need not add them
    start, answers = Barrier(2), []
    save = InMemoryLinkedStorage.save

    def slow_save(*args, **kwargs):
        time.sleep(0.5)
        return save(*args, **kwargs)

    def one():
        try:
            start.wait()
            answers.append(send(person, chosen))
        finally:
            connection.close()

    with patch.object(InMemoryLinkedStorage, "save", slow_save):
        phones = [Thread(target=one) for _ in range(2)]
        for phone in phones:
            phone.start()
        for phone in phones:
            phone.join()
    assert [a.data["uuid"] for a in answers] == [chosen] * 2
    assert all(a.status_code < 300 for a in answers)
    assert send.count() == 2
