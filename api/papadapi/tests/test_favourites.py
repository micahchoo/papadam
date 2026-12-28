"""A private list of recordings to return to."""

import pytest
from rest_framework.test import APIClient

from papadapi.conftest import GroupFactory, MediaStoreFactory, UserFactory

pytestmark = pytest.mark.django_db

LIST = "/api/v1/archive/?favourite=1"


def client_for(person=None):
    client = APIClient()
    if person:
        client.force_authenticate(person)
    return client


def url(media):
    return f"/api/v1/archive/{media.uuid}/favourite/"


def names(client):
    return [r["name"] for r in client.get(LIST).data["results"]]


@pytest.fixture
def song():
    return MediaStoreFactory(group=GroupFactory(is_public=True), name="Song")


def test_only_i_see_what_i_chose(song):
    me, other = client_for(UserFactory()), client_for(UserFactory())
    MediaStoreFactory(group=song.group, name="Not chosen")
    assert me.put(url(song)).status_code == 204
    assert me.put(url(song)).status_code == 204  # twice is no error
    assert (names(me), names(other), names(client_for())) == (["Song"], [], [])
    assert me.get(url(song)).data == {"chosen": True}
    assert other.get(url(song)).data == {"chosen": False}
    assert me.delete(url(song)).status_code == 204
    assert names(me) == []


def test_a_favourite_does_not_open_a_closed_recording(song):
    me = client_for(UserFactory())
    me.put(url(song))
    song.is_public = False
    song.save()
    assert names(me) == []
    assert me.get(url(song)).status_code == 404
    assert me.delete(url(song)).status_code == 204


def test_a_visitor_has_no_list(song):
    assert client_for().put(url(song)).status_code in (401, 403)
