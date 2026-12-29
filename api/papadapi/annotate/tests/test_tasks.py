"""Tests for annotate async ARQ task functions."""

import subprocess
from unittest.mock import patch

import pytest
from asgiref.sync import sync_to_async
from django.core.files.base import ContentFile
from django.core.files.storage import default_storage
from rest_framework.test import APIClient

from papadapi.annotate.models import Annotation
from papadapi.annotate.tasks import (
    delete_annotate_post_schedule,
    transcode_annotation_audio,
    transcode_annotation_video,
)
from papadapi.common.ffmpeg import ConversionError
from papadapi.conftest import UserFactory


@pytest.mark.django_db(transaction=True)
async def test_delete_annotate_removes_row(annotation):
    """Task hard-deletes the annotation row from the database."""
    annotation_id = annotation.id
    await Annotation.objects.filter(id=annotation_id).aupdate(is_delete=True)
    await delete_annotate_post_schedule({}, annotation_id)
    assert not await Annotation.objects.filter(id=annotation_id).aexists()


@pytest.mark.django_db(transaction=True)
async def test_delete_annotate_noop_when_already_gone(annotation):
    """Task is idempotent — silently succeeds when the row is already absent."""
    annotation_id = annotation.id
    await Annotation.objects.filter(id=annotation_id).adelete()
    # Should not raise
    await delete_annotate_post_schedule({}, annotation_id)


@pytest.mark.django_db(transaction=True)
async def test_delete_annotate_leaves_other_annotations_intact(annotation, group):
    """Task only deletes the targeted annotation, not siblings."""
    other = await Annotation.objects.acreate(
        media_reference_id=annotation.media_reference_id,
        annotation_text="sibling",
        media_target="t=0,5",
        group=group,
    )
    await delete_annotate_post_schedule({}, annotation.id)
    assert await Annotation.objects.filter(id=other.id).aexists()


# ── conversion of the sound or video of a note ────────────────────────────────


@pytest.fixture(params=["audio", "video"])
def kind(request):
    return request.param


@pytest.fixture
def task(kind):
    return {
        "audio": transcode_annotation_audio,
        "video": transcode_annotation_video,
    }[kind]


@pytest.fixture
def raw(tmp_path, kind):
    """A real file with a picture and a sound"""
    path = tmp_path / "raw.mp4"
    subprocess.run(
        "ffmpeg -v error -f lavfi -i testsrc=duration=1:rate=5:size=320x240"
        f" -f lavfi -i sine=duration=1 -pix_fmt yuv420p {path}".split(),
        check=True,
        timeout=30,
    )
    return path


@pytest.fixture
def storage():
    with patch("papadapi.common.storage.minio_client") as client:
        yield client.return_value


async def convert(annotation, task, source):
    with patch("papadapi.annotate.tasks.internal_url", return_value=str(source)):
        await task({}, annotation.id)
    await annotation.arefresh_from_db()


async def give_file(annotation, kind, name):
    if name and not default_storage.exists(name):
        default_storage.save(name, ContentFile(b"what the phone sent"))
    setattr(annotation, f"annotation_{kind}", name)
    await annotation.asave()


def stored(annotation, kind):
    return getattr(annotation, f"annotation_{kind}").name


@pytest.mark.django_db(transaction=True)
async def test_the_stream_replaces_the_raw_file(annotation, kind, task, raw, storage):
    await give_file(annotation, kind, f"annotate/{kind}/raw.mp4")
    await convert(annotation, task, raw)
    name = stored(annotation, kind)
    assert name.startswith(f"annotate/{kind}/{annotation.id}/")
    uploaded = {call.args[1] for call in storage.fput_object.call_args_list}
    assert name in uploaded
    assert len(uploaded) > 1  # the playlist and its parts
    assert not default_storage.exists(f"annotate/{kind}/raw.mp4")


@pytest.mark.django_db(transaction=True)
async def test_a_copy_made_before_the_conversion_plays_too(
    media, annotation, kind, task, raw, storage
):
    await give_file(annotation, kind, f"annotate/{kind}/raw.mp4")
    keeper = await sync_to_async(UserFactory)()
    await media.group.users.aadd(keeper, through_defaults={"role": "keeper"})
    client = APIClient()
    client.force_authenticate(keeper)
    data = {"from_group": media.group_id, "to_group": media.group_id}
    data["copy_annotations"] = True
    url = f"/api/v1/archive/copy/{media.uuid}/"
    copied = await sync_to_async(client.put)(url, data)
    copy = await Annotation.objects.aget(media_reference_id=copied.data["uuid"])
    assert stored(copy, kind) == f"annotate/{kind}/raw.mp4"

    await convert(annotation, task, raw)
    await copy.arefresh_from_db()
    assert stored(copy, kind) == stored(annotation, kind)
    assert stored(copy, kind).endswith(".m3u8")


@pytest.mark.django_db(transaction=True)
async def test_a_second_file_gets_a_new_address(annotation, kind, task, raw, storage):
    names = []
    for _ in range(2):
        await give_file(annotation, kind, f"annotate/{kind}/raw.mp4")
        await convert(annotation, task, raw)
        names.append(stored(annotation, kind))
    assert names[0] != names[1]


@pytest.mark.django_db(transaction=True)
async def test_a_file_that_came_during_the_conversion_stays(
    annotation, kind, task, raw, storage
):
    await give_file(annotation, kind, f"annotate/{kind}/raw.mp4")
    field = f"annotation_{kind}"

    def replaced_meanwhile(*_):
        type(annotation).objects.filter(id=annotation.id).update(**{field: "new.mp4"})

    storage.fput_object.side_effect = replaced_meanwhile
    with patch.dict("os.environ", {"DJANGO_ALLOW_ASYNC_UNSAFE": "true"}):
        await convert(annotation, task, raw)
    assert stored(annotation, kind) == "new.mp4"


@pytest.mark.django_db(transaction=True)
async def test_a_broken_file_stays_as_it_is(annotation, kind, task, tmp_path, storage):
    broken = tmp_path / "raw.mp4"
    broken.write_bytes(b"no film")
    await give_file(annotation, kind, f"annotate/{kind}/raw.mp4")
    with pytest.raises(ConversionError):
        await convert(annotation, task, broken)
    await annotation.arefresh_from_db()
    assert stored(annotation, kind) == f"annotate/{kind}/raw.mp4"
    assert default_storage.exists(f"annotate/{kind}/raw.mp4")


@pytest.mark.django_db(transaction=True)
async def test_a_note_without_a_file_is_left_alone(annotation, kind, task, storage):
    await give_file(annotation, kind, None)
    await task({}, annotation.id)
    storage.fput_object.assert_not_called()
