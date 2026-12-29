"""What other people said to me since I last looked."""

import pytest
from django.utils import timezone
from rest_framework.test import APIClient

from papadapi.annotate.models import Annotation, NoteChange
from papadapi.annotate.news import SHOWN
from papadapi.common.models import JoinRequest
from papadapi.conftest import (
    AnnotationFactory,
    GroupFactory,
    MediaStoreFactory,
    UserFactory,
)

pytestmark = pytest.mark.django_db

URL = "/api/v1/news/"


@pytest.fixture
def me():
    return UserFactory()


@pytest.fixture
def friend():
    return UserFactory(username="friend")


@pytest.fixture
def group(me, friend):
    group = GroupFactory(is_public=True)
    group.users.add(me, friend)
    return group


@pytest.fixture
def client(me):
    client = APIClient()
    client.force_authenticate(me)
    return client


def note(media, person, **more):
    return AnnotationFactory(
        media_reference_id=str(media.uuid),
        group=media.group,
        created_by=person,
        **more,
    )


def test_a_note_on_my_recording_is_new_until_i_look(client, me, friend, group):
    mine = MediaStoreFactory(group=group, created_by=me, name="My song")
    said = note(mine, friend)
    news = client.get(URL).data
    assert news["new"] == 1
    [item] = news["items"]
    assert item["uuid"] == str(said.uuid)
    assert item["recording_name"] == "My song"
    assert (item["who"], item["is_new"], item["is_reply"]) == ("friend", True, False)

    assert client.post(URL, {"seen": news["at"]}, format="json").status_code == 204
    after = client.get(URL).data
    assert after["new"] == 0
    assert [i["is_new"] for i in after["items"]] == [False]


def test_an_answer_to_my_note_counts_on_any_recording(client, me, friend, group):
    media = MediaStoreFactory(group=group, created_by=friend)
    question = note(media, me)
    note(media, friend, reply_to=question)
    note(media, friend)  # not to me
    news = client.get(URL).data
    assert [i["is_reply"] for i in news["items"]] == [True]


def test_my_own_and_deleted_notes_are_no_news(client, me, friend, group):
    mine = MediaStoreFactory(group=group, created_by=me)
    note(mine, me)
    note(mine, friend).put_in_bin()
    assert client.get(URL).data["items"] == []


def test_every_new_note_counts_and_the_newest_are_listed(client, me, friend, group):
    mine = MediaStoreFactory(group=group, created_by=me)
    said = [note(mine, friend) for _ in range(SHOWN + 5)]
    news = client.get(URL).data
    assert news["new"] == len(said)
    newest = [str(n.uuid) for n in reversed(said)][:SHOWN]
    assert [i["uuid"] for i in news["items"]] == newest


def test_notes_of_the_same_moment_keep_one_order(client, me, friend, group):
    mine = MediaStoreFactory(group=group, created_by=me)
    said = [note(mine, friend) for _ in range(3)]
    Annotation.objects.update(created_at=timezone.now())
    items = client.get(URL).data["items"]
    assert [i["uuid"] for i in items] == [str(n.uuid) for n in reversed(said)]


def test_no_news_from_a_collection_that_i_left(client, me, friend, group):
    mine = MediaStoreFactory(group=group, created_by=me)
    note(mine, friend)
    group.users.remove(me)
    group.is_public = False
    group.save()
    assert client.get(URL).data["items"] == []


def test_a_note_that_came_after_the_list_stays_new(client, me, friend, group):
    mine = MediaStoreFactory(group=group, created_by=me)
    at = client.get(URL).data["at"]
    note(mine, friend)
    client.post(URL, {"seen": at}, format="json")
    assert client.get(URL).data["new"] == 1


@pytest.mark.parametrize("seen", ["", "yesterday", "2999-01-01T00:00:00Z", None])
def test_a_wrong_time_hides_nothing(client, me, friend, group, seen):
    mine = MediaStoreFactory(group=group, created_by=me)
    client.post(URL, {"seen": seen}, format="json")
    note(mine, friend)
    assert client.get(URL).data["new"] == 1


def test_a_keeper_sees_that_a_speaker_waits(client, me, group):
    group.memberships.filter(user=me).update(role="keeper")
    media = MediaStoreFactory(group=group, is_public=True)
    APIClient().post(f"/api/v1/archive/{media.uuid}/take-back/", {"who": "Asha"})
    assert client.get(URL).data["take_back"] == 1


def test_a_visitor_has_no_news():
    assert APIClient().get(URL).status_code in (401, 403)


def test_the_menu_gets_the_numbers_of_the_page_and_nothing_to_read(
    me, friend, group, monkeypatch
):
    """Asked with ``?count`` on every opened page, often on a slow network."""
    monkeypatch.setattr("papadapi.annotate.news.free_share", lambda: 0.1)
    admin = UserFactory(is_superuser=True)
    group.memberships.filter(user=me).update(role="keeper")
    outsider = UserFactory()
    mine = MediaStoreFactory(group=group, created_by=me)
    my_note = note(mine, me)
    note(mine, friend)
    seen_at = timezone.now()
    for person in (me, friend):
        person.news_seen_at = seen_at
        person.save()
    for _ in range(SHOWN + 5):
        note(mine, friend)
    # On my recording and an answer to me: one note
    answer = note(mine, friend, reply_to=my_note)
    note(mine, friend).put_in_bin()
    note(mine, me, reply_to=answer)
    note(mine, friend, is_question=True)
    # Out of the sight of a person who left
    closed = GroupFactory(is_public=False)
    note(MediaStoreFactory(group=closed, created_by=me), friend)
    APIClient().post(f"/api/v1/archive/{mine.uuid}/take-back/", {"who": "Asha"})
    NoteChange.objects.create(note=my_note, proposed_by=friend, text="Better")
    JoinRequest.objects.create(group=group, user=outsider)
    for home in (group, GroupFactory()):
        MediaStoreFactory(group=home, from_guest=True, is_public=False)

    answers = {}
    for person in (me, friend, admin, outsider):
        client = APIClient()
        client.force_authenticate(person)
        page = client.get(URL).json()
        for only_to_read in ("at", "questions", "items"):
            del page[only_to_read]
        answers[person] = client.get(f"{URL}?count").json()
        assert answers[person] == page
    # The case is real: each number is there for somebody
    assert answers[me]["new"] == SHOWN + 7
    assert answers[friend]["new"] == 1
    assert [answers[me][k] for k in ("take_back", "asks", "changes")] == [1, 1, 1]
    assert len(answers[me]["guests"]) == len(answers[admin]["guests"]) == 1
    assert answers[admin]["disk_free"] == 10
