"""A copy that was made before the conversion ends as the original does."""

import contextlib
from datetime import timedelta
from unittest.mock import AsyncMock, patch

import pytest
from asgiref.sync import async_to_sync, sync_to_async
from django.core.files.base import ContentFile
from django.core.files.storage import default_storage
from django.utils import timezone
from rest_framework.test import APIClient

from papadapi.archive.models import MediaStore
from papadapi.archive.tasks import convert_to_hls_audio
from papadapi.common.bin import erase_due
from papadapi.common.ffmpeg import ConversionError
from papadapi.conftest import GroupFactory, MediaStoreFactory, UserFactory

pytestmark = pytest.mark.django_db(transaction=True)


@pytest.fixture
def keeper():
    client = APIClient()
    client.user = UserFactory()
    client.force_authenticate(client.user)
    return client


def collection(keeper):
    group = GroupFactory(delete_wait_for=0)
    group.users.add(keeper.user, through_defaults={"role": "keeper"})
    return group


@pytest.fixture
def song(keeper):
    return MediaStoreFactory(
        group=collection(keeper),
        created_by=keeper.user,
        file_extension="audio/mpeg",
        upload=ContentFile(b"what the phone sent", "song.mp3"),
    )


def address(uuid):
    return f"/api/v1/archive/{uuid}/"


def copy(keeper, song, group):
    data = {"from_group": song.group_id, "to_group": group.pk}
    answer = keeper.put(f"/api/v1/archive/copy/{song.uuid}/", data)
    return str(answer.data["uuid"])


def convert(song, folder, meanwhile=lambda: None, fails=None):
    """The job of the queue. Returns whether it had to work."""
    work = AsyncMock(side_effect=fails)

    async def upload(_, prefix):
        default_storage.save(f"{prefix}main.m3u8", ContentFile(b"#EXTM3U"))
        await sync_to_async(meanwhile)()

    with (
        patch("papadapi.archive.tasks.audio_streams", work),
        patch("papadapi.archive.tasks.upload_hls_folder", upload),
        patch("papadapi.archive.tasks.sound_shape", AsyncMock(return_value=[7])),
        contextlib.suppress(ConversionError),
    ):
        async_to_sync(convert_to_hls_audio)({}, song.pk, str(folder))
    return work.called


def stream(uuid):
    return MediaStore.objects.get(uuid=uuid).stream_name


def erase_now(keeper, uuid):
    keeper.delete(address(uuid))
    MediaStore.objects.filter(uuid=uuid).update(delete_at=timezone.now())
    erase_due(timezone.now() + timedelta(days=2))


def test_the_copy_plays_too_also_in_another_collection(keeper, song, tmp_path):
    copies = [copy(keeper, song, g) for g in (song.group, collection(keeper))]
    other = MediaStoreFactory(
        file_extension="audio/mpeg", upload=ContentFile(b"another", "song.mp3")
    )
    convert(song, tmp_path)
    for uuid in (song.uuid, *copies):
        seen = keeper.get(address(uuid)).data
        assert seen["stream_url"]
        assert seen["sound_shape"] == [7]
        assert seen["media_processing_status"] == "Stream completed"
    assert not stream(other.uuid)


def test_the_stream_stays_until_the_last_of_them_is_erased(keeper, song, tmp_path):
    copied = copy(keeper, song, song.group)
    convert(song, tmp_path)
    name = stream(song.uuid)
    erase_now(keeper, song.uuid)
    assert default_storage.exists(name)
    assert stream(copied) == name
    erase_now(keeper, copied)
    assert not default_storage.exists(name)


def test_a_copy_that_is_erased_meanwhile_changes_nothing(keeper, song, tmp_path):
    copied = copy(keeper, song, song.group)
    convert(song, tmp_path, meanwhile=lambda: erase_now(keeper, copied))
    assert default_storage.exists(stream(song.uuid))


def test_both_can_be_tried_again_and_one_try_is_enough(keeper, song, tmp_path):
    copied = copy(keeper, song, song.group)
    convert(song, tmp_path, fails=ConversionError("no sound"))
    for uuid in (song.uuid, copied):
        assert keeper.get(address(uuid)).data["conversion_failed"]
        assert keeper.post(f"{address(uuid)}convert/").status_code == 200
    assert convert(MediaStore.objects.get(uuid=copied), tmp_path)
    assert stream(song.uuid)
    assert not convert(song, tmp_path)


def test_a_stream_that_nobody_needs_does_not_stay(keeper, song, tmp_path):
    convert(song, tmp_path, meanwhile=lambda: erase_now(keeper, song.uuid))
    assert not default_storage.exists(f"stream/{song.uuid}/main.m3u8")
