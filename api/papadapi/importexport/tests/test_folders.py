"""Take collections out as plain folders and tables that open without the app."""

import csv
import io
import zipfile
from unittest.mock import patch

import pytest
from django.core.files.base import ContentFile
from django.core.files.storage import default_storage
from django.core.management import CommandError, call_command
from rest_framework.test import APIClient

from papadapi.conftest import (
    AnnotationFactory,
    GroupFactory,
    MediaStoreFactory,
    UserFactory,
)
from papadapi.importexport.models import IERequest
from papadapi.importexport.tasks import _export_sync

pytestmark = pytest.mark.django_db


@pytest.fixture
def keeper():
    return UserFactory(username="asha")


@pytest.fixture
def songs(keeper):
    group = GroupFactory(name="Songs", is_public=False)
    group.users.add(keeper, through_defaults={"role": "keeper"})
    return group


def record(group, name, sound=b"rain", **more):
    return MediaStoreFactory(
        group=group, name=name, upload=ContentFile(sound, "x.mp3"), **more
    )


def ask(person, **body):
    client = APIClient()
    client.force_authenticate(person)
    with patch("papadapi.importexport.views.enqueue_after") as enqueue:
        r = client.post("/api/v1/export/", {"type": "folders", **body}, format="json")
    return r, enqueue


def take_out(person, **body):
    """The files in the zip, by name."""
    r, enqueue = ask(person, **body)
    assert r.status_code == 200, r.data
    _export_sync(enqueue.call_args.args[1])
    request = IERequest.objects.get(request_id=r.data["request_id"])
    assert request.is_authorized, request.detail
    assert str(request.requested_file).endswith(".zip")
    with request.requested_file.open("rb") as f, zipfile.ZipFile(f) as z:
        return {name: z.read(name) for name in z.namelist()}


def table(files, name):
    # Excel needs the mark at the start to read Kannada
    assert files[name].startswith(b"\xef\xbb\xbf")
    return list(csv.DictReader(io.StringIO(files[name].decode("utf-8-sig"))))


def test_the_table_leads_to_the_recording(keeper, songs):
    record(songs, "Rain", b"the sound of rain", created_by=keeper)
    files = take_out(keeper, id=songs.id)
    (row,) = table(files, "recordings.csv")
    assert (row["Collection"], row["Name"]) == ("Songs", "Rain")
    assert row["Added by"] == "asha"
    assert files[row["File"]] == b"the sound of rain"
    assert "Songs" in row["File"]
    assert "Rain" in row["File"]


def test_a_note_says_where_in_the_recording_it_belongs(keeper, songs):
    media = record(songs, "Rain")
    first = AnnotationFactory(
        media_reference_id=str(media.uuid),
        group=songs,
        annotation_text="Listen here",
        annotation_type="image",
        media_target="t=61,75.5&xywh=percent:10,20,5,5",
        names_person=True,
    )
    first.annotation_image = ContentFile(b"picture", "p.png")
    first.save()
    AnnotationFactory(
        media_reference_id=str(media.uuid),
        group=songs,
        annotation_text="I hear it",
        reply_to=first,
        media_target="nonsense",
    )
    files = take_out(keeper, id=songs.id)
    note, reply = table(files, "notes.csv")
    assert (note["From"], note["To"]) == ("1:01", "1:15")
    assert note["Is the name of a person"] == "yes"
    assert (note["Recording"], note["Text"]) == ("Rain", "Listen here")
    assert files[note["File"]] == b"picture"
    assert reply["Answers note"] == note["Note"]
    assert reply["From"] == ""


def test_all_my_collections_and_no_others(keeper, songs):
    stories = GroupFactory(name="Stories", is_public=True)
    stories.users.add(keeper)
    record(songs, "Rain")
    record(stories, "Fox")
    record(GroupFactory(name="Elsewhere", is_public=True), "Not mine")
    files = take_out(keeper)
    rows = table(files, "recordings.csv")
    assert {r["Name"] for r in rows} == {"Rain", "Fox"}


def test_an_administrator_gets_no_private_collection_of_others(songs):
    r, enqueue = ask(UserFactory(is_superuser=True), id=songs.id)
    assert r.status_code == 403
    enqueue.assert_not_called()


def test_a_person_who_left_before_the_job_ran_gets_nothing(keeper, songs):
    r, enqueue = ask(keeper, id=songs.id)
    songs.users.remove(keeper)
    _export_sync(enqueue.call_args.args[1])
    request = IERequest.objects.get(request_id=r.data["request_id"])
    assert (request.is_authorized, request.detail) == (False, "not_allowed")


@pytest.mark.parametrize("name", ["../../etc/passwd", "a/b\\c:d*?", "...", "ಮಳೆ" * 100])
def test_any_name_makes_a_folder_that_every_computer_can_open(keeper, songs, name):
    record(songs, name[:300])
    files = take_out(keeper, id=songs.id)
    (row,) = table(files, "recordings.csv")
    assert row["Name"] == name[:300]
    parts = row["File"].split("/")
    assert row["File"] in files
    assert len(parts) == 3
    for part in parts:
        assert not set(part) & set('\\:*?"<>|')
        assert part.strip(". ") == part
        assert len(part.encode()) < 255


def test_two_recordings_with_one_name_both_arrive(keeper, songs):
    record(songs, "Rain", b"one")
    record(songs, "Rain", b"two")
    files = take_out(keeper, id=songs.id)
    rows = table(files, "recordings.csv")
    assert {files[r["File"]] for r in rows} == {b"one", b"two"}


def test_a_text_cannot_become_a_formula(keeper, songs):
    record(songs, '=HYPERLINK("http://bad.example")')
    (row,) = table(take_out(keeper, id=songs.id), "recordings.csv")
    assert row["Name"].startswith("'=")


def test_what_is_in_the_bin_stays_out(keeper, songs):
    record(songs, "Thrown away", is_delete=True)
    assert table(take_out(keeper, id=songs.id), "recordings.csv") == []


def test_a_lost_file_is_named_and_the_rest_arrives(keeper, songs):
    lost = record(songs, "Lost", b"lost")
    record(songs, "Rain", b"rain")
    default_storage.delete(lost.upload.name)
    files = take_out(keeper, id=songs.id)
    rows = {r["Name"]: r for r in table(files, "recordings.csv")}
    assert rows["Lost"]["File"] == "MISSING"
    assert files[rows["Rain"]["File"]] == b"rain"


@pytest.mark.parametrize(("role", "hears"), [("listener", False), ("keeper", True)])
@pytest.mark.parametrize("kind", ["folders", "group"])
def test_the_yes_of_the_speaker_goes_only_to_who_may_hear_it(songs, kind, role, hears):
    person = UserFactory()
    songs.users.add(person, through_defaults={"role": role})
    record(songs, "Rain", consent=ContentFile(b"my name is Asha", "yes.webm"))
    r, enqueue = ask(person, id=songs.id, type=kind)
    _export_sync(enqueue.call_args.args[1])
    request = IERequest.objects.get(request_id=r.data["request_id"])
    with request.requested_file.open("rb") as f:
        assert (b"my name is Asha" in f.read()) is hears


def test_the_command_writes_the_whole_site_as_folders(songs, tmp_path):
    record(songs, "Rain", b"rain")
    record(GroupFactory(name="Stories"), "Fox", b"fox")
    target = tmp_path / "out"
    call_command("take_everything", str(target))
    files = {
        str(p.relative_to(target)): p.read_bytes()
        for p in target.rglob("*")
        if p.is_file()
    }
    rows = table(files, "recordings.csv")
    assert {files[r["File"]] for r in rows} == {b"rain", b"fox"}


def test_the_command_does_not_write_among_other_files(tmp_path):
    (tmp_path / "mine.txt").write_text("keep")
    with pytest.raises(CommandError, match="empty"):
        call_command("take_everything", str(tmp_path))
    assert (tmp_path / "mine.txt").read_text() == "keep"


def test_a_person_removes_only_their_own_file(
    keeper, songs, django_capture_on_commit_callbacks
):
    record(songs, "Rain")
    take_out(keeper, id=songs.id)
    request = IERequest.objects.get()
    name = str(request.requested_file)
    client = APIClient()
    client.force_authenticate(UserFactory())
    url = f"/api/v1/myierequests/{request.request_id}/"
    assert client.delete(url).status_code == 404
    assert default_storage.exists(name)
    client.force_authenticate(keeper)
    with django_capture_on_commit_callbacks(execute=True):
        assert client.delete(url).status_code == 204
    assert not default_storage.exists(name)
    assert not IERequest.objects.exists()


def test_a_job_that_still_runs_cannot_be_removed(keeper, songs):
    r, _ = ask(keeper, id=songs.id)
    client = APIClient()
    client.force_authenticate(keeper)
    url = f"/api/v1/myierequests/{r.data['request_id']}/"
    assert client.delete(url).status_code == 409
