"""A speaker asks for their recording back, and a keeper must answer."""

import pytest
from rest_framework.test import APIClient

from papadapi.archive.models import MediaStore
from papadapi.conftest import GroupFactory, MediaStoreFactory, UserFactory

pytestmark = pytest.mark.django_db

INBOX = "/api/v1/take-back/"


def client_for(person=None):
    client = APIClient()
    if person:
        client.force_authenticate(person)
    return client


@pytest.fixture
def keeper():
    return UserFactory()


@pytest.fixture
def media(keeper):
    group = GroupFactory(is_public=True)
    group.users.add(keeper, through_defaults={"role": "keeper"})
    return MediaStoreFactory(group=group, is_public=True, name="My song")


def ask(media, client=None, **form):
    form = {"who": "Asha, the blue house", "reason": "It is private", **form}
    url = f"/api/v1/archive/{media.uuid}/take-back/"
    return (client or client_for()).post(url, form)


def test_a_speaker_without_an_account_asks_and_reads_the_answer(keeper, media):
    r = ask(media)
    assert r.status_code == 201, r.data
    link = f"{INBOX}{r.data['uuid']}/"
    assert client_for().get(link).data["decision"] == ""

    waiting = client_for(keeper).get(INBOX).data
    assert [(w["who"], w["reason"]) for w in waiting] == [
        ("Asha, the blue house", "It is private")
    ]
    r = client_for(keeper).post(link, {"decision": "removed", "answer": "Sorry."})
    assert r.status_code == 200, r.data

    told = client_for().get(link).data
    assert (told["decision"], told["answer"]) == ("removed", "Sorry.")
    assert told["recording_name"] == "My song"
    assert client_for().get(f"/api/v1/archive/{media.uuid}/").status_code == 404


def test_to_keep_it_a_keeper_must_say_why(keeper, media):
    link = f"{INBOX}{ask(media).data['uuid']}/"
    r = client_for(keeper).post(link, {"decision": "kept", "answer": "  "})
    assert r.status_code == 400
    r = client_for(keeper).post(link, {"decision": "kept", "answer": "It is not you"})
    assert r.status_code == 200
    assert client_for().get(f"/api/v1/archive/{media.uuid}/").status_code == 200


def test_an_answer_is_given_once(keeper, media):
    link = f"{INBOX}{ask(media).data['uuid']}/"
    answer = {"decision": "kept", "answer": "No"}
    assert client_for(keeper).post(link, answer).status_code == 200
    again = client_for(keeper).post(link, {"decision": "removed"})
    assert again.status_code == 409
    assert not MediaStore.objects.get(pk=media.pk).is_delete


def test_only_a_keeper_reads_who_asked_and_answers(media):
    link = f"{INBOX}{ask(media).data['uuid']}/"
    contributor = UserFactory()
    media.group.users.add(contributor)
    for person in (contributor, UserFactory()):
        assert client_for(person).get(INBOX).data == []
        r = client_for(person).post(link, {"decision": "removed"})
        assert r.status_code == 403
    assert client_for().post(link, {"decision": "removed"}).status_code in (401, 403)
    assert client_for().get(INBOX).status_code in (401, 403)
    assert "who" not in client_for().get(link).data
    assert "reason" not in client_for().get(link).data


def test_a_hidden_recording_is_not_confirmed_to_a_stranger(media):
    MediaStore.objects.filter(pk=media.pk).update(is_public=False)
    assert ask(media).status_code == 404


@pytest.mark.parametrize(
    "form", [{"who": " "}, {"who": "x" * 201}, {"reason": "x" * 2001}]
)
def test_the_keeper_must_know_whom_to_answer(media, form):
    assert ask(media, **form).status_code == 400


def test_the_link_still_answers_after_the_recording_is_erased(keeper, media):
    link = f"{INBOX}{ask(media).data['uuid']}/"
    client_for(keeper).post(link, {"decision": "removed"})
    MediaStore.objects.get(pk=media.pk).delete()
    assert client_for().get(link).data["recording_name"] == "My song"
