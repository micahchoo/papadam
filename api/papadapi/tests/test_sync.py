"""Two archives exchange new items; a stick brings a collection, and brings it once.

Both archives live in one database here: two collections with the same origin.
The calls between them are real ones, over the network of this computer.
"""

import io
from unittest.mock import patch

import pytest
from django.core.files.base import ContentFile
from django.core.files.storage import InMemoryStorage, default_storage
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import connection
from django.test import Client
from django.test.utils import CaptureQueriesContext
from PIL import Image
from rest_framework.test import APIClient

from papadapi.annotate.models import Annotation
from papadapi.archive.models import MediaStore
from papadapi.common import bin as bin_module
from papadapi.common.models import Group
from papadapi.conftest import (
    AnnotationFactory,
    GroupFactory,
    MediaStoreFactory,
    UserFactory,
)
from papadapi.importexport import sync as sync_module
from papadapi.importexport.models import IERequest, SyncDoor, SyncPartner
from papadapi.importexport.tasks import _export_sync, _import_sync
from papadapi.things.models import Thing

pytestmark = pytest.mark.django_db(transaction=True)


@pytest.fixture(autouse=True)
def _quiet():
    with (
        patch("papadapi.importexport.tasks.start_conversion"),
        patch("papadapi.importexport.tasks.enqueue_after"),
        patch("papadapi.importexport.sync.enqueue", return_value="job"),
        patch("papadapi.importexport.views.enqueue_after"),
    ):
        yield


def keeper_of(group):
    person = UserFactory()
    group.users.add(person, through_defaults={"role": "keeper"})
    client = APIClient()
    client.force_authenticate(person)
    client.person = person
    return client


def record(group, name, **more):
    return MediaStoreFactory(
        group=group, name=name, file_extension="audio/mpeg",
        upload=ContentFile(f"sound of {name}".encode(), f"{name}.mp3"), **more,
    )  # fmt: skip


def note(media, text, **more):
    return AnnotationFactory(
        media_reference_id=str(media.uuid), group=media.group,
        annotation_text=text, **more,
    )  # fmt: skip


def names(group):
    return sorted(MediaStore.objects.filter(group=group).values_list("name", flat=True))


def notes(group):
    found = Annotation.objects.filter(group=group)
    return sorted(found.values_list("annotation_text", flat=True))


@pytest.fixture
def town(live_server, settings):
    """The main server, with an open door."""
    settings.PUBLIC_APP_URL, settings.SYNC_INSIDE = live_server.url, True
    group = GroupFactory(name="Songs", is_public=False)
    group.client = keeper_of(group)
    group.code = group.client.post(f"/api/v1/group/{group.pk}/sync/door/").data["code"]
    return group


@pytest.fixture
def village(town):
    """The box in the village; its keeper has entered the code."""
    group = GroupFactory(name="Our songs", is_public=False, origin=town.origin)
    group.client = keeper_of(group)
    address = f"/api/v1/group/{group.pk}/sync/partner/"
    r = group.client.put(address, {"code": town.code}, format="json")
    assert r.status_code == 200, r.data
    return group


def run(village):
    sync_module.sync(SyncPartner.objects.get(group=village))
    return SyncPartner.objects.get(group=village)


# ── Two archives ──────────────────────────────────────────────────────────────


def test_each_gets_what_only_the_other_has(town, village):
    rain = record(town, "rain", speaker="Asha")
    first = note(rain, "by the river")
    note(rain, "which one?", reply_to=first)
    record(village, "wind")
    after = run(village)
    assert (after.problem, after.received, after.sent) == ("", 3, 1)
    assert names(town) == names(village) == ["rain", "wind"]
    here = MediaStore.objects.get(group=village, name="rain")
    assert here.speaker == "Asha"
    assert here.upload.open().read() == b"sound of rain"
    reply = Annotation.objects.get(group=village, annotation_text="which one?")
    assert reply.reply_to.annotation_text == "by the river"
    assert reply.media_reference_id == str(here.uuid)


def test_the_second_time_nothing_moves(town, village):
    note(record(town, "rain"), "one")
    record(village, "wind")
    before = run(village)
    after = run(village)
    assert (after.received, after.sent) == (before.received, before.sent)
    assert names(town) == names(village) == ["rain", "wind"]
    assert notes(town) == notes(village) == ["one"]


def test_a_new_note_travels_without_the_recording(town, village):
    rain = record(town, "rain")
    old = note(rain, "old")
    run(village)
    here = MediaStore.objects.get(group=village, name="rain")
    note(here, "from the village")
    note(rain, "from the town", reply_to=old)
    with patch.object(sync_module, "describe_recording") as whole:
        after = run(village)
    whole.assert_not_called()
    assert after.problem == ""
    assert notes(town) == notes(village) == ["from the town", "from the village", "old"]
    answer = Annotation.objects.get(group=village, annotation_text="from the town")
    assert answer.reply_to.annotation_text == "old"


@pytest.mark.parametrize("where", ["town", "village"])
def test_what_was_erased_does_not_come_back(town, village, where):
    rain = record(town, "rain")
    note(rain, "stays away too")
    record(town, "wind")
    run(village)
    place = {"town": town, "village": village}[where]
    MediaStore.objects.get(group=place, name="rain").delete()
    Annotation.objects.filter(group=place).delete()
    run(village)
    assert names(place) == ["wind"]
    assert notes(place) == []


def test_what_is_in_the_bin_stays_there_and_goes_nowhere(town, village):
    record(town, "secret").put_in_bin()
    rain = record(town, "rain")
    run(village)
    here = MediaStore.objects.get(group=village, name="rain")
    here.put_in_bin()
    note(rain, "later")
    run(village)
    assert names(village) == ["rain"]
    here.refresh_from_db()
    assert here.is_delete
    assert bin_module.IN_BIN["is_delete"]


def test_a_break_keeps_what_came_before_it(town, village):
    for n in range(3):
        record(town, f"song {n}")
    real, calls = sync_module.unpack, []

    def breaks(*args):
        calls.append(1)
        if len(calls) == 2:
            raise ConnectionResetError
        return real(*args)

    with patch.object(sync_module, "unpack", breaks):
        after = run(village)
    assert after.problem == "unreachable"
    assert after.worked_at is None
    assert len(names(village)) == 1
    assert run(village).problem == ""
    assert names(village) == ["song 0", "song 1", "song 2"]


def test_one_bad_recording_does_not_hold_up_the_others(town, village):
    lost = record(town, "lost")
    record(town, "rain")
    lost.upload.storage.delete(lost.upload.name)
    after = run(village)
    assert names(village) == ["rain"]
    assert (after.problem, after.skipped) == ("", 1)


# ── A note that points at another recording ──────────────────────────────────


def points(at, to, text="see this"):
    return note(at, text, annotation_type="media_ref", media_ref_uuid=to.uuid)


def ends(group):
    """The names of the recordings of this collection that its links open."""
    links = Annotation.objects.filter(group=group, annotation_type="media_ref")
    here = MediaStore.objects.filter(group=group)
    names_of = {m.uuid: m.name for m in here}
    return [names_of.get(n.media_ref_uuid) for n in links.order_by("annotation_text")]


def without_travel(village):
    """Run it, and say whether nothing moved."""
    before = SyncPartner.objects.get(group=village)
    after = run(village)
    return (after.received, after.sent) == (before.received, before.sent)


@pytest.mark.parametrize("maker", ["town", "village"])
def test_a_link_opens_the_same_recording_in_both(town, village, maker):
    here = {"town": town, "village": village}[maker]
    rain, wind = record(here, "rain"), record(here, "wind")
    points(rain, wind, "1 to one that travels later")
    points(wind, rain, "2 to one that is there already")
    assert run(village).problem == ""
    assert ends(town) == ends(village) == ["wind", "rain"]
    # A note that travels alone, from the side that has the copies
    other = {"town": village, "village": town}[maker]
    copies = {m.name: m for m in MediaStore.objects.filter(group=other)}
    points(copies["rain"], copies["wind"], "3 written there")
    run(village)
    assert ends(town) == ends(village) == ["wind", "rain", "wind"]


def test_a_link_waits_for_its_recording_when_the_line_breaks(town, village):
    rain = record(town, "rain")
    points(rain, record(town, "wind"))
    real, calls = sync_module.unpack, []

    def breaks(*args):
        calls.append(1)
        if len(calls) == 2:
            raise ConnectionResetError
        return real(*args)

    with patch.object(sync_module, "unpack", breaks):
        run(village)
    assert (names(village), ends(village)) == (["rain"], [None])
    run(village)
    assert ends(village) == ["wind"]


@pytest.mark.parametrize("loser", ["town", "village"])
def test_a_link_that_was_lost_earlier_comes_back(town, village, loser):
    rain = record(town, "rain")
    points(rain, record(town, "wind"))
    run(village)
    lost = {"town": town, "village": village}[loser]
    Annotation.objects.filter(group=lost).update(media_ref_uuid=None)
    run(village)
    assert ends(town) == ends(village) == ["wind"]
    assert notes(town) == notes(village) == ["see this"]
    assert without_travel(village)


@pytest.mark.parametrize("hidden", ["another collection", "bin"])
def test_a_link_does_not_tell_of_a_hidden_recording(town, village, hidden):
    rain = record(town, "rain")
    if hidden == "bin":
        secret = record(town, "secret")
    else:
        # The keeper of the door may see it; the other archive may not
        private = GroupFactory(is_public=False)
        private.users.add(town.client.person, through_defaults={"role": "keeper"})
        secret = record(private, "secret")
    points(rain, secret)
    if hidden == "bin":
        secret.put_in_bin()
    head = {"HTTP_AUTHORIZATION": f"Sync {town.code.split('#')[1]}"}
    r = Client().post(
        "/api/v1/sync/", {"recording": str(rain.uuid), "notes": None},
        content_type="application/json", **head,
    )  # fmt: skip
    told = b"".join(r.streaming_content)
    assert b"see this" in told
    assert str(secret.uuid).encode() not in told
    run(village)
    assert Annotation.objects.get(group=village).media_ref_uuid is None
    assert without_travel(village)


def test_a_link_to_a_recording_that_comes_out_of_the_bin_is_made_good(town, village):
    rain, wind = record(town, "rain"), record(town, "wind")
    points(rain, wind)
    wind.put_in_bin()
    run(village)
    wind.take_from_bin()
    run(village)
    assert ends(village) == ["wind"]


# ── The door ──────────────────────────────────────────────────────────────────


def test_a_longer_list_takes_no_more_trips(town):
    head = {"Authorization": f"Sync {town.code.partition('#')[2]}"}

    def ask():
        note(record(town, "rain"), "one")
        with CaptureQueriesContext(connection) as asked:
            answer = APIClient().get("/api/v1/sync/", headers=head)
        items = answer.json()["items"]
        assert sum(map(len, items.values())) == len(items)
        return len(asked), len(items)

    (few, short), (many, long) = ask(), ask()
    assert long > short
    assert many == few


@pytest.mark.parametrize("how", ["stopped", "new code", "no keeper", "gone"])
def test_a_closed_door_gives_and_takes_nothing(town, village, how):
    record(town, "rain")
    record(village, "wind")
    if how == "stopped":
        town.client.delete(f"/api/v1/group/{town.pk}/sync/door/")
    elif how == "new code":
        town.client.post(f"/api/v1/group/{town.pk}/sync/door/")
    elif how == "no keeper":
        town.users.through.objects.filter(group=town).update(role="listener")
    else:
        Group.objects.filter(pk=town.pk).update(is_active=False)
    assert run(village).problem == "refused"
    assert names(town) == ["rain"]
    assert names(village) == ["wind"]


@pytest.mark.parametrize("head", ["", "Sync ", "Sync x", "Bearer x"])
def test_without_the_code_nobody_gets_in(town, head):
    for how in ("get", "post", "put"):
        kind = {} if how == "get" else {"content_type": "application/json"}
        r = getattr(Client(), how)("/api/v1/sync/", HTTP_AUTHORIZATION=head, **kind)
        assert r.status_code == 403


def test_the_code_opens_only_its_own_collection(town):
    other = record(GroupFactory(), "other")
    head = {"HTTP_AUTHORIZATION": f"Sync {town.code.split('#')[1]}"}
    r = Client().post(
        "/api/v1/sync/", {"recording": str(other.uuid), "notes": None},
        content_type="application/json", **head,
    )  # fmt: skip
    assert r.status_code == 400
    for kind in ("application/x-tar", "application/json"):
        bad = Client().put("/api/v1/sync/", b"{}", content_type=kind, **head)
        assert bad.status_code == 400


def test_the_code_is_shown_once_and_only_to_a_keeper(town):
    address = f"/api/v1/group/{town.pk}/sync/"
    assert town.client.get(address).data["code"] == ""
    assert town.code.split("#")[1] not in str(SyncDoor.objects.values())
    listener = UserFactory()
    town.users.add(listener, through_defaults={"role": "contributor"})
    client = APIClient()
    client.force_authenticate(listener)
    assert client.get(address).status_code == 403
    assert client.post(f"{address}door/").status_code == 403


@pytest.mark.parametrize(
    ("change", "status", "code"),
    [(lambda c: "words", 400, None), (lambda c: c + "x", 422, "refused")],
)
def test_a_wrong_code_is_said_at_once(town, change, status, code):
    group = GroupFactory()
    r = keeper_of(group).put(
        f"/api/v1/group/{group.pk}/sync/partner/", {"code": change(town.code)},
        format="json",
    )  # fmt: skip
    assert r.status_code == status
    assert r.data.get("code") == code or status == 400
    assert not SyncPartner.objects.filter(group=group).exists()


def test_a_keeper_cannot_make_the_server_call_inside(town, settings):
    settings.SYNC_INSIDE = False
    group = GroupFactory()
    r = keeper_of(group).put(
        f"/api/v1/group/{group.pk}/sync/partner/", {"code": town.code}, format="json"
    )
    assert (r.status_code, r.data["code"]) == (422, "not_public")


def everything_stored(folder=""):
    folders, files = default_storage.listdir(folder)
    below = {f for name in folders for f in everything_stored(f"{folder}{name}/")}
    return below | {f"{folder}{name}" for name in files}


@pytest.fixture
def full_disk():
    """There is still room for a recording, and none for the consent after it."""
    real = InMemoryStorage._save

    def save(self, name, content):
        if name.startswith("consent/"):
            raise OSError("no space left")
        return real(self, name, content)

    return lambda: patch.object(InMemoryStorage, "_save", save)


@pytest.mark.parametrize("maker", ["town", "village"])
def test_a_recording_that_fails_leaves_no_file(town, village, full_disk, maker):
    giver = {"town": town, "village": village}[maker]
    record(giver, "rain", consent=ContentFile(b"yes", "yes.mp3"))
    before = everything_stored()
    with full_disk():
        run(village)
        run(village)
    assert everything_stored() == before
    assert run(village).problem == ""
    assert names(town) == names(village) == ["rain"]


def test_a_document_of_an_unknown_kind_arrives(town, village):
    """The browser of the giver did not know the kind; its name says a long one."""
    minutes = record(town, "minutes")
    minutes.upload.save("minutes.docx", ContentFile(b"what we decided"))
    MediaStore.objects.update(file_extension="application/octet-stream")
    assert run(village).problem == ""
    here = MediaStore.objects.get(group=village)
    assert here.upload.open().read() == b"what we decided"
    # Postgres refuses a longer one; SQLite, which can run this test, does not
    here.clean_fields(exclude=["created_by", "description"])


# ── A stick ───────────────────────────────────────────────────────────────────


def carry(group, person):
    """Take the collection out; the bytes that go onto the stick."""
    job = IERequest.objects.create(
        requested_by=person, request_type="export",
        ie_metadata={"type": "group", "id": group.pk},
    )  # fmt: skip
    assert _export_sync(job.pk)
    job.refresh_from_db()
    return job.requested_file.read()


def arrive(client, content):
    file = SimpleUploadedFile("songs.tar", content, "application/x-tar")
    form = {"upload": file, "ie_metadata": '{"type": "auto"}'}
    r = client.post("/api/v1/import/", form)
    assert r.status_code == 200, r.data
    job = IERequest.objects.get(request_id=r.data["request_id"])
    assert _import_sync(job.pk), job.detail
    job.refresh_from_db()
    return job.ie_metadata


def test_a_stick_brings_a_collection_and_later_only_what_is_new():
    songs = GroupFactory(name="Songs", is_public=True)
    giver = keeper_of(songs)
    rain = record(songs, "rain")
    note(rain, "one")
    other = UserFactory()
    client = APIClient()
    client.force_authenticate(other)
    assert arrive(client, carry(songs, giver.person))["new"] == 1
    [made] = Group.objects.filter(users=other)
    assert (made.name, names(made)) == ("Songs", ["rain"])
    assert not made.is_public

    record(songs, "wind")
    note(rain, "two")
    said = arrive(client, carry(songs, giver.person))
    assert (said["new"], said["new_notes"], said["known"]) == (1, 1, 1)
    assert list(Group.objects.filter(users=other)) == [made]
    assert names(made) == ["rain", "wind"]
    assert notes(made) == ["one", "two"]


def test_a_stick_that_fails_leaves_only_its_own_file():
    songs = GroupFactory(name="Songs")
    giver = keeper_of(songs)
    record(songs, "rain")
    picture = io.BytesIO()
    Image.new("RGB", (9, 9)).save(picture, "PNG")
    for name in ("pot", "song"):
        Thing.objects.create(
            group=songs, kind="object", name=name,
            picture=ContentFile(picture.getvalue(), "p.png"),
            voice=ContentFile(b"a voice", "v.mp3"),
        )  # fmt: skip
    content = carry(songs, giver.person)
    real, voices = InMemoryStorage._save, []

    def save(self, name, content):
        voices.extend([name] if name.endswith(".mp3") else [])
        if len(voices) == 3:
            raise OSError("no space left")
        return real(self, name, content)

    job = IERequest.objects.create(
        requested_by=giver.person, request_type="import",
        ie_metadata={"type": "group"}, requested_file=ContentFile(content, "s.tar"),
    )  # fmt: skip
    before = everything_stored()
    with patch.object(InMemoryStorage, "_save", save):
        assert not _import_sync(job.pk)
    assert len(voices) == 3
    assert everything_stored() == before
    assert Group.objects.count() == 1


def test_a_stick_does_not_add_to_a_collection_of_others():
    songs = GroupFactory(name="Songs")
    content = carry(songs, keeper_of(songs).person) if record(songs, "rain") else b""
    listener = UserFactory()
    songs.users.add(listener, through_defaults={"role": "listener"})
    client = APIClient()
    client.force_authenticate(listener)
    arrive(client, content)
    assert names(songs) == ["rain"]
    assert Group.objects.filter(users=listener).count() == 2


def test_an_erased_collection_can_come_back_from_the_stick():
    songs = GroupFactory(name="Songs")
    giver = keeper_of(songs)
    record(songs, "rain")
    content = carry(songs, giver.person)
    songs.delete()
    arrive(giver, content)
    assert names(Group.objects.get(users=giver.person)) == ["rain"]


def test_a_large_file_arrives_in_parts():
    songs = GroupFactory(name="Songs")
    giver = keeper_of(songs)
    record(songs, "rain")
    content = carry(songs, giver.person)
    form = {"name": "s.tar", "content_type": "application/x-tar", "size": len(content)}
    begun = giver.post("/api/v1/uploads/", form, format="json").data
    giver.put(
        f"/api/v1/uploads/{begun['id']}/0/", io.BytesIO(content).read(),
        content_type="application/octet-stream",
    )  # fmt: skip
    ask = {"upload_id": str(begun["id"]), "ie_metadata": '{"type": "auto"}'}
    first = giver.post("/api/v1/import/", ask)
    assert first.status_code == 200
    # The answer got lost, and the browser asks again
    again = giver.post("/api/v1/import/", ask)
    assert again.data["request_id"] == first.data["request_id"]
    job = IERequest.objects.get(request_id=first.data["request_id"])
    assert _import_sync(job.pk)


def test_a_copy_of_what_arrived_is_a_thing_of_its_own(town, village):
    note(record(town, "rain"), "one")
    run(village)
    here = MediaStore.objects.get(group=village)
    r = village.client.put(
        f"/api/v1/archive/copy/{here.uuid}/",
        {"from_group": village.pk, "to_group": village.pk, "copy_annotations": True},
        format="json",
    )  # fmt: skip
    assert r.status_code == 200
    run(village)
    assert names(town) == ["rain", "rain"]
    assert notes(town) == ["one", "one"]
