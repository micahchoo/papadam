"""Who speaks when, and the same words said again: slowly, or in another language."""

import io

import pytest
from django.core.files.base import ContentFile
from django.core.files.uploadedfile import SimpleUploadedFile
from rest_framework.test import APIClient

from papadapi.annotate.models import Annotation
from papadapi.common.models import Membership
from papadapi.conftest import GroupFactory, MediaStoreFactory, UserFactory
from papadapi.importexport.bundle import BundleWriter, describe_recording

pytestmark = pytest.mark.django_db


def person(group, role):
    user = UserFactory()
    group.users.add(user, through_defaults={"role": role})
    client = APIClient()
    client.force_authenticate(user)
    return client


@pytest.fixture
def circle():
    return MediaStoreFactory(group=GroupFactory(is_public=True))


@pytest.fixture
def adder(circle):
    return person(circle.group, Membership.Role.CONTRIBUTOR)


@pytest.fixture
def keeper(circle):
    return person(circle.group, Membership.Role.KEEPER)


def turns(circle):
    return f"/api/v1/archive/{circle.uuid}/turns/"


def test_one_person_can_speak_many_times(keeper, circle):
    sent = [
        {"start": 20, "name": "Asha", "picture": "👵"},
        {"start": 0, "name": "Asha", "picture": "👵"},
        {"start": 9.5, "name": "Ravi", "picture": "👨"},
    ]
    answer = keeper.put(turns(circle), {"turns": sent}, "json")
    assert [(t["start"], t["name"]) for t in answer.data["turns"]] == [
        (0, "Asha"), (9.5, "Ravi"), (20, "Asha"),
    ]  # fmt: skip
    seen = APIClient().get(f"/api/v1/archive/{circle.uuid}/").data
    assert seen["turns"] == answer.data["turns"]


def test_a_long_circle_fits_but_nonsense_does_not(keeper, circle):
    many = [{"start": n, "name": "Asha"} for n in range(500)]
    assert keeper.put(turns(circle), {"turns": many}, "json").status_code == 200
    for bad in (None, [{"start": -1, "name": "x"}], [{"start": 1, "name": ""}], [3]):
        assert keeper.put(turns(circle), {"turns": bad}, "json").status_code == 400
    circle.refresh_from_db()
    assert len(circle.turns) == len(many)


def test_who_may_not_change_the_recording_does_not_name_its_people(circle):
    listener = person(circle.group, Membership.Role.LISTENER)
    row = {"turns": [{"start": 1, "name": "x"}]}
    assert listener.put(turns(circle), row, "json").status_code == 403


def say(client, circle, **more):
    voice = SimpleUploadedFile("v.mp3", b"sound", "audio/mpeg")
    return client.post(
        "/api/v1/annotate/",
        {
            "media_reference_id": str(circle.uuid),
            "media_target": "t=0.0,4.5",
            "annotation_type": "audio",
            "annotation_audio": voice,
            **more,
        },
    )


def test_a_translation_says_its_language(adder, circle):
    said = say(adder, circle, said_again="translation", said_in=" Hindi ")
    assert said.status_code == 201, said.data
    assert (said.data["said_again"], said.data["said_in"]) == ("translation", "Hindi")
    assert say(adder, circle, said_again="translation").status_code == 400
    assert say(adder, circle, said_again="loud").status_code == 400


def test_saying_it_again_needs_a_voice_and_a_part(adder, circle):
    assert say(adder, circle, said_again="slow").status_code == 201
    assert say(adder, circle, said_again="slow", media_target="").status_code == 400
    words = {"annotation_type": "text", "annotation_text": "x"}
    assert say(adder, circle, said_again="slow", **words).status_code == 400


def test_a_plain_note_stays_plain_when_it_changes(adder, circle):
    note = say(adder, circle).data
    assert note["said_again"] == ""
    again = say(adder, circle, said_again="slow").data
    changed = adder.patch(
        f"/api/v1/annotate/{again['uuid']}/", {"annotation_text": "clear"}
    )
    assert changed.status_code == 200, changed.data
    assert Annotation.objects.get(uuid=again["uuid"]).said_again == "slow"


def test_both_travel_with_the_collection_in_a_bundle(circle):
    circle.turns = [{"start": 0, "name": "Asha", "picture": ""}]
    circle.upload = ContentFile(b"sound", "circle.mp3")
    circle.save()
    Annotation.objects.create(
        media_reference_id=str(circle.uuid), media_target="t=0,4", group=circle.group,
        annotation_type="audio", said_again="translation", said_in="Hindi",
    )  # fmt: skip
    row = describe_recording(circle, BundleWriter(io.BytesIO()), UserFactory())
    note = next(iter(row["annotations"].values()))
    assert row["turns"] == circle.turns
    assert (note["said_again"], note["said_in"]) == ("translation", "Hindi")
