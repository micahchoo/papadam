"""Where a recording was made, on the community's own map."""

import io

import pytest
from django.core.files.base import ContentFile
from django.core.files.storage import default_storage
from django.core.files.uploadedfile import SimpleUploadedFile
from PIL import Image
from rest_framework.test import APIClient

from papadapi.common.models import Group
from papadapi.conftest import GroupFactory, MediaStoreFactory, UserFactory
from papadapi.importexport.models import IERequest
from papadapi.importexport.tasks import _export_sync, _import_sync

pytestmark = pytest.mark.django_db


def picture(size=(4000, 2000)):
    out = io.BytesIO()
    Image.new("RGB", size, "green").save(out, "PNG")
    return SimpleUploadedFile("village.png", out.getvalue(), "image/png")


def person_in(group, role):
    person = UserFactory()
    if role:
        group.users.add(person, through_defaults={"role": role})
    client = APIClient()
    client.force_authenticate(person)
    client.person = person
    return client


@pytest.fixture
def village():
    return GroupFactory(is_public=True, name="Village")


@pytest.fixture
def keeper(village):
    return person_in(village, "keeper")


def test_a_recording_gets_its_place_on_the_drawing(client, village, keeper):
    song = MediaStoreFactory(group=village, name="song")
    MediaStoreFactory(group=village, name="nowhere")
    closed = MediaStoreFactory(group=village, name="closed", is_public=False)
    url = f"/api/v1/group/{village.pk}/map/"
    assert keeper.put(url, {"picture": picture()}).status_code == 200
    for media, form in (
        (song, {"place": "The well", "map_x": 25.5, "map_y": 100}),
        (closed, {"place": "Our house"}),
    ):
        r = keeper.put(f"/api/v1/archive/{media.uuid}/place/", form, format="json")
        assert r.status_code == 200
    seen = client.get(url).json()
    assert seen["picture"]
    [one] = seen["recordings"]
    assert (one["place"], one["map_x"], one["map_y"]) == ("The well", 25.5, 100)
    # A visitor does not hear of it, and a member does
    assert len(keeper.get(url).data["recordings"]) == 2


@pytest.mark.parametrize(
    "form",
    [{"map_x": 5}, {"map_x": 101, "map_y": 5}, {"map_x": "nan", "map_y": 5},
     {"map_x": -1, "map_y": 5}, {"place": "x" * 121}],
)  # fmt: skip
def test_a_place_beside_the_map_is_refused(village, keeper, form):
    song = MediaStoreFactory(group=village)
    r = keeper.put(f"/api/v1/archive/{song.uuid}/place/", form, format="json")
    assert r.status_code == 400


def test_only_a_keeper_changes_the_map_and_others_place_nothing(village):
    song = MediaStoreFactory(group=village)
    url = f"/api/v1/group/{village.pk}/map/"
    for role in (None, "listener", "contributor"):
        client = person_in(village, role)
        assert client.put(url, {"picture": picture((9, 9))}).status_code == 403
        r = client.put(f"/api/v1/archive/{song.uuid}/place/", {"place": "x"})
        assert r.status_code == 403


def test_the_map_of_a_private_collection_stays_inside(village):
    Group.objects.filter(pk=village.pk).update(is_public=False)
    r = person_in(village, None).get(f"/api/v1/group/{village.pk}/map/")
    assert r.status_code in (403, 404)


def test_what_is_no_picture_changes_nothing(village, keeper):
    url = f"/api/v1/group/{village.pk}/map/"
    words = SimpleUploadedFile("a.png", b"words", "image/png")
    assert keeper.put(url, {"picture": words}).status_code == 400
    assert keeper.put(url).status_code == 400


def test_the_old_drawing_is_erased(
    village, keeper, django_capture_on_commit_callbacks
):
    url = f"/api/v1/group/{village.pk}/map/"
    keeper.put(url, {"picture": picture((9, 9))})
    village.refresh_from_db()
    first = village.map_picture.name
    assert first in village.stored(), "the backup must know the file"
    with django_capture_on_commit_callbacks(execute=True):
        keeper.put(url, {"picture": picture((9, 9))})
    village.refresh_from_db()
    assert not default_storage.exists(first)
    second = village.map_picture.name
    with django_capture_on_commit_callbacks(execute=True):
        village.delete()
    assert not default_storage.exists(second)


def test_the_map_travels_with_the_collection(village, keeper, monkeypatch):
    monkeypatch.setattr("papadapi.importexport.tasks.start_conversion", lambda m: None)
    keeper.put(f"/api/v1/group/{village.pk}/map/", {"picture": picture((90, 90))})
    MediaStoreFactory(
        group=village, name="song", place="The well", map_x=10, map_y=20,
        file_extension="audio/mpeg", upload=ContentFile(b"song", "s.mp3"),
    )  # fmt: skip
    out = IERequest.objects.create(
        requested_by=keeper.person, request_type="export",
        ie_metadata={"type": "group", "id": village.pk},
    )  # fmt: skip
    assert _export_sync(out.pk)
    out.refresh_from_db()
    back = IERequest.objects.create(
        requested_by=UserFactory(), request_type="import", ie_metadata={"type": "auto"}
    )
    back.requested_file.save("x.tar", ContentFile(out.requested_file.read()))
    assert _import_sync(back.pk)
    made = Group.objects.exclude(pk=village.pk).get()
    assert made.map_picture
    assert made.map_picture.name != village.map_picture.name
    song = made.mediastore_set.get()
    assert (song.place, song.map_x, song.map_y) == ("The well", 10, 20)
