"""A phone that got no answer sends the same thing again. It must be made once."""

import uuid

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from rest_framework.test import APIClient

from papadapi.annotate.models import Annotation
from papadapi.archive.models import MediaStore
from papadapi.conftest import GroupFactory, MediaStoreFactory, UserFactory

pytestmark = pytest.mark.django_db


@pytest.fixture(params=["recording", "note"])
def send(request):
    """Returns how to send one thing, and how to count what was made."""
    group = GroupFactory()
    media = MediaStoreFactory(group=group)

    def _send(person, chosen):
        group.users.add(person)
        client = APIClient()
        client.force_authenticate(person)
        sound = SimpleUploadedFile("a.mp3", b"sound", "audio/mpeg")
        if request.param == "recording":
            url, form = "/api/v1/archive/", {"name": "A", "upload": sound}
            form["group"] = group.pk
        else:
            url, form = "/api/v1/annotate/", {"annotation_audio": sound}
            form |= {
                "media_reference_id": str(media.uuid),
                "annotation_type": "audio",
                "media_target": "t=0,1",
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
