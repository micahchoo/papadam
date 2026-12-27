"""A collection asks its own questions; recordings hold the answers."""

import json

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from rest_framework.test import APIClient

from papadapi.archive.models import MediaStore
from papadapi.conftest import GroupFactory, MediaStoreFactory, UserFactory

pytestmark = pytest.mark.django_db


@pytest.fixture
def keeper():
    return UserFactory()


@pytest.fixture
def group(keeper):
    group = GroupFactory()
    group.users.add(keeper, through_defaults={"role": "keeper"})
    return group


@pytest.fixture
def client(keeper):
    client = APIClient()
    client.force_authenticate(keeper)
    return client


@pytest.fixture
def ask(client, group):
    def _ask(text, kind="text", mandatory=False, **extra):
        body = {"question": text, "type": kind, "mandatory": mandatory, **extra}
        r = client.put(f"/api/v1/group/add_question/{group.id}/", body, format="json")
        assert r.status_code == 200, r.data
        return next(
            q["id"] for q in r.data["extra_group_questions"] if q["question"] == text
        )

    return _ask


def answers(*pairs):
    sent = [{"question_id": q, "response": r} for q, r in pairs]
    return json.dumps({"answers": sent})


def shown(client, media):
    data = client.get(f"/api/v1/archive/{media.uuid}/").data
    return {a["question"]: a["response"] for a in data["extra_group_response"]}


def save(client, media, *pairs):
    return client.patch(
        f"/api/v1/archive/{media.uuid}/", {"extra_group_response": answers(*pairs)}
    )


def upload(client, group, **extra):
    file = SimpleUploadedFile("a.txt", b"x", content_type="text/plain")
    body = {"name": "n", "description": "d", "group": group.id, "upload": file}
    return client.post("/api/v1/archive/", {**body, **extra}, format="multipart")


class TestAnswers:
    def test_answers_of_an_edit_can_be_read_back_and_renamed(self, client, group, ask):
        village = ask("Village")
        media = MediaStoreFactory(group=group)
        assert save(client, media, (village, "Hampi")).status_code == 200
        assert shown(client, media) == {"Village": "Hampi"}
        r = client.put(
            f"/api/v1/group/update_question/{group.id}/",
            {"question_id": village, "question": "Town"},
            format="json",
        )
        assert r.status_code == 200
        assert shown(client, media) == {"Town": "Hampi"}

    def test_an_edit_without_answers_keeps_them(self, client, group, ask):
        village = ask("Village")
        media = MediaStoreFactory(group=group)
        save(client, media, (village, "Hampi"))
        client.patch(f"/api/v1/archive/{media.uuid}/", {"name": "new"})
        assert shown(client, media) == {"Village": "Hampi"}

    def test_the_answer_to_a_removed_question_survives_an_edit(
        self, client, group, ask
    ):
        village, year = ask("Village"), ask("Year", "number")
        media = MediaStoreFactory(group=group)
        save(client, media, (village, "Hampi"), (year, "1990"))
        client.put(
            f"/api/v1/group/remove_question/{group.id}/",
            {"question_id": village},
            format="json",
        )
        save(client, media, (year, "1991"))
        assert shown(client, media) == {"Village": "Hampi", "Year": "1991"}

    def test_upload_stores_the_answers(self, client, group, ask):
        village = ask("Village", mandatory=True)
        r = upload(client, group, extra_group_response=answers((village, "Hampi")))
        assert r.status_code == 200, r.data
        assert r.data["extra_group_response"][0]["response"] == "Hampi"

    @pytest.mark.parametrize("value", ["", "   "])
    def test_a_required_answer_cannot_be_empty(self, client, group, ask, value):
        village = ask("Village", mandatory=True)
        r = upload(client, group, extra_group_response=answers((village, value)))
        assert r.status_code == 400
        assert not MediaStore.objects.exists()

    def test_a_queued_recording_that_never_saw_the_question_is_not_refused(
        self, client, group, ask
    ):
        ask("Village", mandatory=True)
        assert upload(client, group).status_code == 200

    @pytest.mark.parametrize("value", ["many", "1,5", "nan"])
    def test_a_number_question_wants_a_number(self, client, group, ask, value):
        year = ask("Year", "number")
        media = MediaStoreFactory(group=group)
        assert save(client, media, (year, value)).status_code == 400

    def test_a_number_can_be_left_empty_when_it_is_not_required(
        self, client, group, ask
    ):
        year = ask("Year", "number")
        media = MediaStoreFactory(group=group)
        assert save(client, media, (year, "")).status_code == 200

    @pytest.mark.parametrize(
        "raw", ["{", '{"answers": [{}]}', '{"answers": 3}', '{"answers": ["x"]}']
    )
    def test_malformed_answers_are_refused(self, client, group, raw):
        media = MediaStoreFactory(group=group)
        r = client.patch(
            f"/api/v1/archive/{media.uuid}/", {"extra_group_response": raw}
        )
        assert r.status_code == 400

    def test_a_question_of_another_collection_is_refused(self, client, group, ask):
        village = ask("Village")
        other = GroupFactory()
        other.users.add(UserFactory())
        media = MediaStoreFactory(group=group)
        client.put(
            f"/api/v1/group/remove_question/{group.id}/",
            {"question_id": village},
            format="json",
        )
        assert save(client, media, (village, "x")).status_code == 400

    def test_a_copy_keeps_the_answers(self, client, group, ask):
        village = ask("Village")
        media = MediaStoreFactory(group=group)
        save(client, media, (village, "Hampi"))
        r = client.put(
            f"/api/v1/archive/copy/{media.uuid}/",
            {"from_group": group.id, "to_group": group.id},
        )
        assert r.data["extra_group_response"][0]["response"] == "Hampi"


class TestQuestions:
    def test_removing_the_data_removes_only_that_answer(self, client, group, ask):
        village, year = ask("Village"), ask("Year", "number")
        media = MediaStoreFactory(group=group)
        save(client, media, (village, "Hampi"), (year, "1990"))
        client.put(
            f"/api/v1/group/remove_question/{group.id}/",
            {"question_id": village, "remove_existing_data": True},
            format="json",
        )
        assert shown(client, media) == {"Year": "1990"}

    def test_a_default_fills_the_recordings_that_exist(self, client, group, ask):
        media = MediaStoreFactory(group=group)
        ask("Village", add_default_value=True, default_value="unknown")
        assert shown(client, media) == {"Village": "unknown"}

    @pytest.mark.parametrize(
        "body",
        [
            {},
            {"question": "", "type": "text", "mandatory": False},
            {"question": "Q", "type": "colour", "mandatory": False},
        ],
    )
    def test_a_senseless_question_is_refused(self, client, group, body):
        r = client.put(f"/api/v1/group/add_question/{group.id}/", body, format="json")
        assert r.status_code == 400
        assert not group.extra_group_questions.exists()
