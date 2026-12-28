"""What a request brings: fields, never a bare list; and a file where one is needed."""

import json

import pytest
from rest_framework.test import APIClient, APIRequestFactory, force_authenticate

from papadapi.archive.views import MediaStoreUploadFileView
from papadapi.conftest import GroupFactory, MediaStoreFactory, UserFactory

pytestmark = pytest.mark.django_db


@pytest.mark.parametrize("body", [[1], "word", 5, None, [{"name": "x"}]])
@pytest.mark.parametrize(
    "path",
    [f"/api/v1/{name}/" for name in ("card-login", "archive", "annotate", "group")],
)
def test_a_body_without_fields_is_refused_kindly(path, body):
    client = APIClient(raise_request_exception=False)
    client.force_authenticate(UserFactory())
    r = client.post(path, json.dumps(body), content_type="application/json")
    assert r.status_code == 400, r.content


def test_fields_still_arrive():
    client = APIClient()
    client.force_authenticate(UserFactory())
    r = client.post("/api/v1/group/", {"name": "River"}, format="json")
    assert (r.status_code, r.data["name"]) == (200, "River")


def test_a_collection_needs_a_name_and_nothing_else():
    client = APIClient(raise_request_exception=False)
    client.force_authenticate(UserFactory())
    assert client.post("/api/v1/group/", {}, format="json").status_code == 400


def test_a_new_file_for_a_recording_needs_a_file():
    keeper, group = UserFactory(), GroupFactory()
    group.users.add(keeper, through_defaults={"role": "keeper"})
    media = MediaStoreFactory(group=group, created_by=keeper)
    request = APIRequestFactory().put("/", {"group": group.id}, format="multipart")
    force_authenticate(request, keeper)
    view = MediaStoreUploadFileView.as_view({"put": "update"})
    assert view(request, uuid=media.uuid).status_code == 400
    media.refresh_from_db()
    assert media.orig_name
