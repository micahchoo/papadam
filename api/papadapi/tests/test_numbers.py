"""The numbers for an organisation that helps: how many, and never what."""

import json
from unittest.mock import patch

import pytest
from rest_framework.test import APIClient

from papadapi.archive.models import MediaStore
from papadapi.conftest import GroupFactory, MediaStoreFactory, UserFactory

pytestmark = pytest.mark.django_db
LINK = "https://river.example.org/numbers/abc"


def client_for(person=None):
    client = APIClient()
    if person:
        client.force_authenticate(person)
    return client


@pytest.fixture
def boss():
    return client_for(UserFactory(is_superuser=True))


@pytest.fixture
def token(boss):
    return boss.post("/api/v1/numbers-link/").data["token"]


def numbers(token):
    with patch("papadapi.numbers.bad_parts", return_value=["backup"]):
        return client_for().get(f"/api/v1/numbers/{token}/")


def test_the_numbers_count_everything_and_name_nothing(token):
    person = UserFactory(username="secretperson", first_name="Secretfirst")
    group = GroupFactory(name="Secretgroup", is_public=False)
    for name in ("Secretsong", "Secretstory"):
        MediaStoreFactory(name=name, group=group, created_by=person, is_public=False)
    MediaStoreFactory(group=group, created_by=person, is_delete=True)
    seen = numbers(token)
    assert seen.data["recordings"] == seen.data["new_recordings"] == 2
    assert (seen.data["people"], seen.data["bad"]) == (1, ["backup"])
    assert seen.data["newest"]
    assert "secret" not in json.dumps(seen.data).lower()
    # The page of a helper is on another site
    assert seen.headers["Access-Control-Allow-Origin"] == "*"


def test_an_old_recording_counts_but_is_not_new(token):
    MediaStoreFactory()
    MediaStore.objects.update(created_at="2020-01-02T00:00:00Z")
    data = numbers(token).data
    assert (data["recordings"], data["new_recordings"], data["people"]) == (1, 0, 0)
    assert data["newest"] == "2020-01-02"


def test_an_empty_archive_has_numbers_too(token):
    data = numbers(token).data
    assert (data["recordings"], data["newest"]) == (0, None)


def test_a_new_link_or_none_ends_the_old_one(boss, token):
    assert numbers("wrong").status_code == 404
    new = boss.post("/api/v1/numbers-link/").data["token"]
    assert numbers(token).status_code == 404
    assert numbers(new).status_code == 200
    boss.delete("/api/v1/numbers-link/")
    assert numbers(new).status_code == 404


def test_only_an_administrator_gives_the_link(token):
    for client, code in ((client_for(), 401), (client_for(UserFactory()), 403)):
        for ask in (client.get, client.post, client.delete):
            assert ask("/api/v1/numbers-link/").status_code == code


def test_each_person_has_an_own_list_of_archives():
    one, other = client_for(UserFactory()), client_for(UserFactory())
    first = one.post("/api/v1/helped-archives/", {"link": LINK})
    assert first.status_code == 201
    one.post("/api/v1/helped-archives/", {"link": LINK})
    assert len(one.get("/api/v1/helped-archives/").data) == 1
    assert other.get("/api/v1/helped-archives/").data == []
    url = f"/api/v1/helped-archives/{first.data['id']}/"
    assert other.delete(url).status_code == 404
    assert one.delete(url).status_code == 204
    assert client_for().get("/api/v1/helped-archives/").status_code == 401


@pytest.mark.parametrize(
    "link", ["", "river", "javascript:alert(1)//numbers/x", "https://river.example.org/"]
)
def test_what_is_no_link_with_numbers_is_refused(link):
    person = client_for(UserFactory())
    answer = person.post("/api/v1/helped-archives/", {"link": link})
    assert answer.status_code == 400
