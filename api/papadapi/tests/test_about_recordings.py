"""What is known about a recording: its language, many at once, and the receipt."""

import uuid

import pytest
from rest_framework.test import APIClient

from papadapi.archive.models import MediaStore, TakeBack
from papadapi.common.models import Membership
from papadapi.conftest import GroupFactory, MediaStoreFactory, UserFactory

pytestmark = pytest.mark.django_db


def client_for(person=None):
    client = APIClient()
    if person:
        client.force_authenticate(person)
    return client


@pytest.fixture
def group():
    return GroupFactory(is_public=True)


def member(group, role):
    person = UserFactory()
    group.users.add(person, through_defaults={"role": role})
    return person


@pytest.fixture
def keeper(group):
    return member(group, Membership.Role.KEEPER)


# ── The language ──────────────────────────────────────────────────────────────


def test_a_recording_is_found_by_its_language(group, keeper):
    tulu = MediaStoreFactory(group=group)
    MediaStoreFactory(group=group, language="Kannada")
    address = f"/api/v1/archive/{tulu.uuid}/"
    changed = client_for(keeper).patch(address, {"language": " Tulu "}, format="json")
    assert changed.data["language"] == "Tulu"
    found = client_for().get("/api/v1/archive/?language=tulu").data["results"]
    assert [r["uuid"] for r in found] == [str(tulu.uuid)]


def test_the_list_of_languages_does_not_tell_about_closed_recordings(group, keeper):
    for language in ("Tulu", "tulu", "Kannada", ""):
        MediaStoreFactory(group=group, language=language)
    MediaStoreFactory(group=group, language="Secret", is_public=False)
    closed = GroupFactory(is_public=False)
    MediaStoreFactory(group=closed, language="Hidden")

    def names(person=None, more=""):
        rows = client_for(person).get(f"/api/v1/languages/{more}").data
        return {(r["name"].lower(), r["count"]) for r in rows}

    assert names() == {("kannada", 1), ("tulu", 2)}
    assert ("secret", 1) in names(keeper)
    assert names(None, f"?group={closed.pk}") == set()
    assert names(None, "?group=nonsense") == set()


# ── Many at once ──────────────────────────────────────────────────────────────


def change_many(person, group, recordings, **changes):
    return client_for(person).post(
        f"/api/v1/group/{group.pk}/change-many/",
        {"recordings": [str(r.uuid) for r in recordings], **changes},
        format="json",
    )


def test_many_recordings_change_in_one_step_and_only_what_was_sent(group, keeper):
    chosen = MediaStoreFactory.create_batch(3, group=group, place="Udupi")
    other = MediaStoreFactory(group=group)
    done = change_many(
        keeper, group, chosen, speaker="Asha", language="Tulu", tag="Song"
    )
    assert done.data == {"changed": 3}
    for media in chosen:
        media.refresh_from_db()
        assert (media.speaker, media.language, media.place) == ("Asha", "Tulu", "Udupi")
        assert [t.name for t in media.tags.all()] == ["song"]
    other.refresh_from_db()
    assert other.speaker == ""


def test_nothing_changes_when_one_of_them_may_not_be_changed(group):
    person = member(group, Membership.Role.CONTRIBUTOR)
    mine = MediaStoreFactory(group=group, created_by=person)
    not_mine = MediaStoreFactory(group=group)
    assert change_many(person, group, [mine, not_mine], speaker="X").status_code == 403
    mine.refresh_from_db()
    assert mine.speaker == ""
    assert change_many(person, group, [mine], speaker="X").status_code == 200


def test_a_recording_of_another_collection_is_not_changed_from_here(group, keeper):
    elsewhere = MediaStoreFactory()
    assert change_many(keeper, group, [elsewhere], speaker="X").status_code == 404
    elsewhere.refresh_from_db()
    assert elsewhere.speaker == ""


@pytest.mark.parametrize(
    "changes",
    [{}, {"happened": "tomorrow"}, {"licence": "mine"}, {"speaker": "x" * 201}],
)
def test_a_change_that_says_nothing_or_nonsense_is_refused(group, keeper, changes):
    chosen = [MediaStoreFactory(group=group)]
    assert change_many(keeper, group, chosen, **changes).status_code == 400


def test_no_recordings_is_refused(group, keeper):
    assert change_many(keeper, group, [], speaker="X").status_code == 400


# ── The receipt ───────────────────────────────────────────────────────────────


@pytest.fixture
def private(group, keeper):
    return MediaStoreFactory(
        group=group, is_public=False, upload="archive/a.mp3", created_by=keeper
    )


def make_receipt(person, media):
    return client_for(person).post(f"/api/v1/archive/{media.uuid}/receipt/")


def test_the_paper_opens_a_closed_story_for_its_speaker_without_account(
    keeper, private
):
    key = make_receipt(keeper, private).data["key"]
    assert make_receipt(keeper, private).data["key"] == key
    opened = client_for().get(f"/api/v1/receipt/{key}/")
    assert opened.data["name"] == private.name
    assert "a.mp3" in opened.data["upload"]
    asked = client_for().post(
        f"/api/v1/receipt/{key}/", {"kind": "take_back", "who": "Asha"}, format="json"
    )
    assert asked.status_code == 201
    assert TakeBack.objects.get(uuid=asked.data["uuid"]).recording == private


def test_only_who_may_change_the_recording_makes_or_withdraws_a_receipt(
    group, keeper, private
):
    listener = member(group, Membership.Role.LISTENER)
    for person in (None, listener):
        assert make_receipt(person, private).status_code in (401, 403)
    key = make_receipt(keeper, private).data["key"]
    address = f"/api/v1/archive/{private.uuid}/receipt/"
    assert client_for(listener).delete(address).status_code == 403
    assert client_for(keeper).delete(address).status_code == 204
    assert client_for().get(f"/api/v1/receipt/{key}/").status_code == 404
    assert make_receipt(keeper, private).data["key"] != key


def test_a_receipt_dies_with_the_recording_and_does_not_go_to_a_copy(
    group, keeper, private
):
    key = make_receipt(keeper, private).data["key"]
    client_for(keeper).put(
        f"/api/v1/archive/copy/{private.uuid}/", {"to_group": group.pk}, format="json"
    )
    assert MediaStore.objects.filter(receipt_key=key).count() == 1
    private.put_in_bin()
    assert client_for().get(f"/api/v1/receipt/{key}/").status_code == 404
    for guess in ("", "x", uuid.uuid4().hex):
        assert client_for().get(f"/api/v1/receipt/{guess}/").status_code == 404
