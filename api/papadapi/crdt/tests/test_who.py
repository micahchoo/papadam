"""Who may read and write the live document of a recording."""

import base64

import pytest
from rest_framework.test import APIClient

from papadapi.common.throttling import ReadThrottle, WriteThrottle
from papadapi.conftest import GroupFactory, MediaStoreFactory, UserFactory
from papadapi.crdt.models import YDocState
from papadapi.crdt.views import YDocStateView

pytestmark = pytest.mark.django_db

SECRET = "shared-by-the-two-servers"
STATE = base64.b64encode(b"the rain song").decode()

EDITS = {
    "visitor": False,
    "outsider": False,
    "listener": False,
    "contributor": True,
    "keeper": True,
}


def recording(*, public=True, **fields):
    media = MediaStoreFactory(
        group=GroupFactory(is_public=public), is_public=public, **fields
    )
    YDocState.objects.create(media_uuid=media.uuid, state_vector=b"before")
    return media


def person(kind, media):
    client = APIClient()
    if kind == "visitor":
        return client
    user = UserFactory()
    if kind != "outsider":
        media.group.users.add(user, through_defaults={"role": kind})
    client.force_authenticate(user)
    return client


def address(media):
    return f"/api/v1/crdt/{media.uuid}/"


@pytest.fixture
def service(settings, monkeypatch):
    """The CRDT server, with the limits on requests that production has."""
    settings.CRDT_SERVER_TOKEN = SECRET
    monkeypatch.setattr(
        YDocStateView, "throttle_classes", [ReadThrottle, WriteThrottle]
    )
    client = APIClient()
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {SECRET}")
    return client


@pytest.mark.parametrize("public", [True, False])
@pytest.mark.parametrize(("kind", "edits"), EDITS.items())
def test_only_who_adds_to_the_collection_edits_the_document(kind, edits, public):
    media = recording(public=public)
    client = person(kind, media)

    asked = client.get(address(media) + "may-edit/")
    put = client.put(address(media), {"state_vector": STATE}, format="json")

    refused = 401 if kind == "visitor" else 403
    assert asked.status_code == (204 if edits else refused)
    assert put.status_code == (200 if edits else refused)
    kept = bytes(YDocState.objects.get(media_uuid=media.uuid).state_vector)
    assert kept == (b"the rain song" if edits else b"before")


def test_a_keeper_of_another_collection_does_not_edit():
    media = recording(public=False)
    client = person("keeper", recording())
    assert client.get(address(media) + "may-edit/").status_code == 403


def test_a_person_who_loses_the_role_no_longer_edits():
    media = recording()
    client = person("contributor", media)
    assert client.get(address(media) + "may-edit/").status_code == 204
    media.group.memberships.update(role="listener")
    assert client.get(address(media) + "may-edit/").status_code == 403


def test_nobody_opens_the_document_of_a_removed_recording():
    media = recording(is_delete=True)
    keeper = person("keeper", media)
    assert keeper.get(address(media) + "may-edit/").status_code == 404
    assert keeper.get(address(media)).status_code == 404


@pytest.mark.parametrize("removed", [True, False])
def test_the_service_saves_and_loads_the_document(service, removed):
    media = recording(public=False, is_delete=removed)
    put = service.put(address(media), {"state_vector": STATE}, format="json")
    assert put.status_code == 200
    assert service.get(address(media)).data["state_vector"] == STATE


def test_the_secret_of_the_service_is_not_a_person_who_edits(service):
    assert service.get(address(recording()) + "may-edit/").status_code == 401
