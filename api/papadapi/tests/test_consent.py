"""The speaker says yes, and the yes is kept with the recording."""

import io
from datetime import timedelta

import pytest
from django.core.files.storage import default_storage
from django.core.files.uploadedfile import SimpleUploadedFile
from django.utils import timezone
from rest_framework.test import APIClient

from papadapi.archive.models import MediaStore
from papadapi.common.bin import erase
from papadapi.conftest import GroupFactory, MediaStoreFactory, UserFactory
from papadapi.importexport.bundle import (
    BundleReader,
    BundleWriter,
    describe_recording,
)
from papadapi.importexport.importing import Importer

pytestmark = pytest.mark.django_db


@pytest.fixture
def author():
    return UserFactory()


@pytest.fixture
def media(author):
    group = GroupFactory(is_public=True)
    group.users.add(author)
    song = SimpleUploadedFile("a.mp3", b"song", "audio/mpeg")
    return MediaStoreFactory(group=group, created_by=author, upload=song)


def client_for(user=None):
    client = APIClient()
    if user:
        client.force_authenticate(user)
    return client


def url(media):
    return f"/api/v1/archive/{media.uuid}/consent/"


def yes(content=b"I say yes", kind="audio/webm"):
    return {"consent": SimpleUploadedFile("yes.webm", content, kind)}


def test_the_yes_is_kept_and_can_be_heard_again(author, media):
    client = client_for(author)
    page = f"/api/v1/archive/{media.uuid}/"
    assert client.get(page).data["consent_at"] is None
    assert client.post(url(media), yes()).status_code == 200
    assert client.get(page).data["consent_at"]
    media.refresh_from_db()
    assert default_storage.open(media.consent.name).read() == b"I say yes"
    assert "/files/" in client.get(url(media)).data["url"]


@pytest.mark.parametrize("member", [True, False, None])
def test_only_who_may_change_it_hears_or_changes_the_yes(author, media, member):
    """It can hold a full name. A visitor learns only that there is one."""
    client_for(author).post(url(media), yes())
    person = None if member is None else UserFactory()
    if member:
        media.group.users.add(person)
    client = client_for(person)
    for answer in (
        client.get(url(media)),
        client.post(url(media), yes()),
        client.delete(url(media)),
    ):
        assert answer.status_code in (401, 403)
    seen = client.get(f"/api/v1/archive/{media.uuid}/").data
    assert seen["consent_at"]
    assert "consent/" not in str(seen)


@pytest.mark.parametrize(
    "data", [{}, yes(kind="text/html"), {"consent": "words"}, yes(content=b"")]
)
def test_only_sound_or_video_is_a_yes(author, media, data):
    assert client_for(author).post(url(media), data).status_code == 400
    media.refresh_from_db()
    assert not media.consent


def test_a_second_yes_does_not_replace_the_first(author, media):
    client = client_for(author)
    client.post(url(media), yes(b"first"))
    assert client.post(url(media), yes(b"second")).status_code == 409
    media.refresh_from_db()
    assert media.consent.read() == b"first"


def test_taking_it_away_erases_the_voice_too(
    author, media, django_capture_on_commit_callbacks
):
    client = client_for(author)
    client.post(url(media), yes())
    media.refresh_from_db()
    name = media.consent.name
    with django_capture_on_commit_callbacks(execute=True):
        assert client.delete(url(media)).status_code == 204
    assert not default_storage.exists(name)
    assert client.get(url(media)).status_code == 404


def test_it_goes_when_the_recording_is_erased(
    author, media, django_capture_on_commit_callbacks
):
    client_for(author).post(url(media), yes())
    media.refresh_from_db()
    name = media.consent.name
    with django_capture_on_commit_callbacks(execute=True):
        erase([MediaStore.objects.all()], timezone.now() + timedelta(days=2))
    assert not default_storage.exists(name)


def test_it_travels_with_an_export(author, media):
    client_for(author).post(url(media), yes())
    media.refresh_from_db()
    target = io.BytesIO()
    writer = BundleWriter(target)
    writer.close({"archive": {"x": describe_recording(media, writer, author)}})
    target.seek(0)
    importer = Importer(BundleReader(target), author)
    importer.new_collection({"name": "Copy"})
    copy = importer.recordings[0]
    assert copy.consent.read() == b"I say yes"
    assert copy.consent_at == media.consent_at
