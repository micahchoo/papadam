"""A file that arrives in parts."""

from datetime import timedelta
from unittest.mock import patch

import pytest
from django.core.cache import cache
from django.core.files.base import ContentFile
from django.core.files.storage import default_storage
from django.db.backends.base.operations import BaseDatabaseOperations
from django.utils import timezone
from rest_framework.test import APIClient
from rest_framework.views import APIView

from papadapi.archive.models import MediaStore
from papadapi.common import uploads
from papadapi.common.models import PartialUpload
from papadapi.common.throttling import ReadThrottle, WriteThrottle
from papadapi.conftest import GroupFactory, UserFactory
from papadapi.tests.storage import InMemoryLinkedStorage

pytestmark = pytest.mark.django_db
SOUND = bytes(range(25))
URL = "/api/v1/uploads/"


@pytest.fixture(autouse=True)
def _small_parts():
    with (
        patch.object(uploads, "PART_SIZE", 10),
        patch("papadapi.archive.conversion.enqueue_after", return_value="j1"),
    ):
        yield


def client_for(user):
    client = APIClient()
    client.force_authenticate(user)
    return client


@pytest.fixture
def user():
    return UserFactory()


@pytest.fixture
def client(user):
    return client_for(user)


@pytest.fixture
def group(user):
    group = GroupFactory()
    group.users.add(user)
    return group


@pytest.fixture
def upload(client):
    about = {"name": "song.mp3", "content_type": "audio/mpeg", "size": len(SOUND)}
    return client.post(URL, about, format="json").data["id"]


def send(client, upload, number, data=None):
    data = SOUND[number * 10 : number * 10 + 10] if data is None else data
    url = f"{URL}{upload}/{number}/"
    return client.put(url, data, content_type="application/octet-stream").status_code


def create(client, group, upload):
    data = {"name": "Song", "group": group.id, "upload_id": upload}
    return client.post("/api/v1/archive/", data)


def test_the_parts_become_the_same_file(client, group, upload):
    for number in (2, 0, 1):  # in any order
        assert send(client, upload, number) == 204
    answer = create(client, group, upload)
    assert answer.status_code == 200, answer.data
    media = MediaStore.objects.get(uuid=answer.data["uuid"])
    with media.upload.open() as stored:
        assert stored.read() == SOUND
    assert (media.orig_size, media.file_extension) == (len(SOUND), "audio/mpeg")
    assert answer.data["job_id"] == "j1"
    assert not default_storage.exists(f"uploads/{upload}/0")


@pytest.mark.parametrize("damaged", [SOUND[10:15], SOUND[10:] + b"x", b""])
def test_a_damaged_part_never_becomes_a_recording(client, group, upload, damaged):
    for number in range(3):
        send(client, upload, number)
    default_storage.delete(f"uploads/{upload}/1")
    default_storage.save(f"uploads/{upload}/1", ContentFile(damaged))
    client.raise_request_exception = False
    assert create(client, group, upload).status_code == 500
    assert not MediaStore.objects.exists()


def test_after_a_break_the_server_knows_what_is_missing(client, group, upload):
    send(client, upload, 1)
    assert client.get(f"{URL}{upload}/").data["received"] == [1]
    assert create(client, group, upload).status_code == 400
    assert not MediaStore.objects.exists()


@pytest.mark.parametrize(
    ("number", "data"),
    [(0, b"cut"), (0, b"x" * 11), (2, b"x" * 10), (3, b"x"), (3, b""), (99, b"")],
)
def test_a_part_of_the_wrong_length_does_not_count(client, upload, number, data):
    assert send(client, upload, number, data) == 400
    assert client.get(f"{URL}{upload}/").data["received"] == []


def test_a_part_that_comes_twice_does_no_harm(client, group, upload):
    for number in (0, 0, 1, 2):
        assert send(client, upload, number) == 204
    assert create(client, group, upload).status_code == 200


@pytest.fixture
def doubled(client, upload):
    """Part 0 came two times at one moment: neither saw the other in the storage."""
    send(client, upload, 0)
    seen = default_storage.exists
    not_yet = iter([False])
    with patch.object(
        default_storage, "exists", side_effect=lambda name: next(not_yet, seen(name))
    ):
        assert send(client, upload, 0) == 204
    assert len(default_storage.listdir(f"uploads/{upload}/")[1]) == 2
    return upload


def test_a_part_that_comes_two_times_at_once_does_no_harm(client, group, doubled):
    assert client.get(f"{URL}{doubled}/").data["received"] == [0]
    send(client, doubled, 1)
    send(client, doubled, 2)
    made = create(client, group, doubled)
    assert made.status_code == 200
    with MediaStore.objects.get(uuid=made.data["uuid"]).upload.open() as stored:
        assert stored.read() == SOUND
    assert not default_storage.listdir(f"uploads/{doubled}/")[1]


def test_a_double_part_does_not_stop_the_cleaning(doubled):
    assert uploads.forget_old_uploads(timezone.now() + timedelta(days=8)) == 1
    assert not default_storage.listdir(f"uploads/{doubled}/")[1]


def test_when_the_answer_was_lost_a_second_try_makes_no_second_recording(
    client, group, upload
):
    for number in range(3):
        send(client, upload, number)
    first = create(client, group, upload).data["uuid"]
    assert create(client, group, upload).data["uuid"] == first
    assert MediaStore.objects.count() == 1


# Without the one transaction of a test, which the failure would break
@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("fails", ["note of the end", "deleting the parts"])
def test_a_failure_at_the_end_makes_no_second_recording(client, group, upload, fails):
    for number in range(3):
        send(client, upload, number)
    client.raise_request_exception = False
    with (
        patch.object(PartialUpload, "save", side_effect=RuntimeError)
        if fails == "note of the end"
        else patch.object(InMemoryLinkedStorage, "delete", side_effect=OSError)
    ):
        assert create(client, group, upload).status_code == 500
    # The page was opened again: it knows the upload, but not the id of before
    assert create(client, group, upload).status_code == 200
    media = MediaStore.objects.get()
    with media.upload.open() as stored:
        assert stored.read() == SOUND


def test_the_largest_file_that_may_come_can_also_be_stored():
    # Asked of the field: SQLite takes any number, and Postgres refuses it only after
    # the whole film has arrived
    kind = MediaStore._meta.get_field("orig_size").get_internal_type()
    assert BaseDatabaseOperations.integer_field_ranges[kind][1] >= uploads.MAX_SIZE


def test_nobody_else_can_see_fill_or_use_it(client, group, upload):
    for number in range(3):
        send(client, upload, number)
    stranger = UserFactory()
    group.users.add(stranger)
    other = client_for(stranger)
    assert other.get(f"{URL}{upload}/").status_code == 404
    assert send(other, upload, 0) == 404
    assert create(other, group, upload).status_code == 404


def test_an_id_that_is_no_id_is_refused(client, group):
    assert create(client, group, "../x").status_code == 400


@pytest.mark.parametrize("size", [0, -1, uploads.MAX_SIZE + 1])
def test_refuses_an_impossible_size(client, size):
    about = {"name": "a", "content_type": "", "size": size}
    assert client.post(URL, about, format="json").status_code == 400


def test_what_nobody_came_back_for_is_deleted_after_a_week(client, upload):
    send(client, upload, 0)
    uploads.forget_old_uploads(timezone.now() + timedelta(days=6))
    assert default_storage.exists(f"uploads/{upload}/0")
    uploads.forget_old_uploads(timezone.now() + timedelta(days=8))
    assert not default_storage.exists(f"uploads/{upload}/0")
    assert not PartialUpload.objects.exists()


@pytest.fixture
def _few_writes(monkeypatch, settings):
    # The usual test cache forgets everything, so nothing would be counted
    settings.CACHES = {
        "default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}
    }
    cache.clear()
    monkeypatch.setattr(APIView, "throttle_classes", [ReadThrottle, WriteThrottle])
    monkeypatch.setattr(WriteThrottle, "user_rate", "3/hour")
    yield
    cache.clear()


@pytest.mark.usefixtures("_few_writes")
def test_a_long_film_does_not_use_up_the_other_writes(client, group, upload):
    for number in (0, 1, 0, 1, 0, 1, 2):
        assert send(client, upload, number) == 204
    assert create(client, group, upload).status_code == 200


@pytest.mark.usefixtures("_few_writes")
def test_nobody_can_send_parts_without_end(client, group, upload, monkeypatch):
    monkeypatch.setattr(uploads.PartThrottle, "user_rate", "4/hour")
    assert [send(client, upload, n) for n in (0, 1, 2, 0, 1)] == [*[204] * 4, 429]
    # What is there can still become a recording
    assert create(client, group, upload).status_code == 200
