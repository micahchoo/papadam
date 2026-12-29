"""The list of notes on the pages for administrators."""

import pytest
from django.test import Client

from papadapi.conftest import AnnotationFactory, MediaStoreFactory, UserFactory

pytestmark = pytest.mark.django_db

PAGE = "/nimda/annotate/annotation/"


@pytest.fixture
def admin():
    client = Client()
    client.force_login(UserFactory(is_staff=True, is_superuser=True))
    return client


def note_on(song, text="Rain"):
    return AnnotationFactory(
        media_reference_id=str(song.uuid), group=song.group, annotation_text=text
    )


def test_a_note_is_found_by_its_recording_its_uuid_or_its_words(admin):
    song = MediaStoreFactory()
    note, other = note_on(song, "The rain came late"), note_on(MediaStoreFactory())
    for words in (song.uuid, str(song.uuid).upper(), note.uuid, "came late"):
        page = admin.get(PAGE, {"q": str(words)}).content.decode()
        assert str(note.uuid) in page
        assert str(other.uuid) not in page


def test_a_search_without_a_result_shows_no_note(admin):
    note = note_on(MediaStoreFactory())
    page = admin.get(PAGE, {"q": "nobody said this"})
    assert page.status_code == 200
    assert str(note.uuid) not in page.content.decode()


def test_the_page_does_not_name_every_recording(admin):
    for _ in range(100):
        note_on(MediaStoreFactory())
    # The newest note is on the second page, so nothing else names its recording
    song = MediaStoreFactory()
    note_on(song)
    assert str(song.uuid) in admin.get(PAGE, {"p": 2}).content.decode()
    assert str(song.uuid) not in admin.get(PAGE).content.decode()
