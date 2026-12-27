"""Change a note: its text, its file and its kind."""

from unittest.mock import patch

import pytest
from django.core.files.base import ContentFile
from django.core.files.uploadedfile import SimpleUploadedFile
from rest_framework.test import APIClient

from papadapi.conftest import (
    AnnotationFactory,
    GroupFactory,
    MediaStoreFactory,
    UserFactory,
)

pytestmark = pytest.mark.django_db


@pytest.fixture
def author():
    return UserFactory()


@pytest.fixture
def note(author):
    group = GroupFactory()
    group.users.add(author)
    note = AnnotationFactory(
        group=group,
        media_reference_id=str(MediaStoreFactory(group=group).uuid),
        created_by=author,
        annotation_type="audio",
        annotation_audio=ContentFile(b"old", "old.mp3"),
    )
    return note


@pytest.fixture
def change(author, note):
    client = APIClient()
    client.force_authenticate(author)

    def _change(**data):
        with patch("papadapi.annotate.views.enqueue") as enqueue:
            r = client.patch(
                f"/api/v1/annotate/{note.uuid}/", data, format="multipart"
            )
        note.refresh_from_db()
        return r, [call.args[0] for call in enqueue.call_args_list]

    return _change


def test_a_new_sound_replaces_the_old_and_is_converted(change, note):
    r, jobs = change(annotation_audio=SimpleUploadedFile("new.mp3", b"new"))
    assert r.status_code == 200
    assert note.annotation_audio.read() == b"new"
    assert jobs == ["transcode_annotation_audio"]


def test_a_note_that_becomes_a_video_loses_the_sound(change, note):
    video = SimpleUploadedFile("v.mp4", b"film")
    r, jobs = change(annotation_type="video", annotation_video=video)
    assert r.data["annotation_type"] == "video"
    assert note.annotation_video.read() == b"film"
    assert not note.annotation_audio
    assert jobs == ["transcode_annotation_video"]


def test_a_note_can_become_only_text(change, note):
    change(annotation_type="text", annotation_text="words")
    assert (note.annotation_type, bool(note.annotation_audio)) == ("text", False)


@pytest.mark.parametrize("kind", ["image", "video", "media_ref", "BOGUS"])
def test_a_kind_without_its_content_is_refused(change, note, kind):
    r, _ = change(annotation_type=kind)
    assert r.status_code == 400
    assert note.annotation_type == "audio"
    assert note.annotation_audio


def test_a_change_of_text_keeps_the_sound(change, note):
    _, jobs = change(annotation_text="words")
    assert note.annotation_audio.read() == b"old"
    assert jobs == []


def test_a_note_cannot_move_to_another_recording(change, note):
    before = note.media_reference_id
    foreign = MediaStoreFactory(group=GroupFactory(is_public=False))
    change(media_reference_id=str(foreign.uuid), annotation_text="moved")
    assert (note.media_reference_id, note.annotation_text) == (before, "moved")
