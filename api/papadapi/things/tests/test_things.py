"""Words, objects and recipes; promises and problems."""

import io
import subprocess
from datetime import timedelta

import pytest
from django.core.files.storage import default_storage
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.utils import timezone
from PIL import Image
from rest_framework.test import APIClient

from papadapi.common.bin import erase_due
from papadapi.common.models import Activity, Membership
from papadapi.conftest import GroupFactory, MediaStoreFactory, UserFactory
from papadapi.things.models import Thing, ThingStep, ToDo

pytestmark = pytest.mark.django_db


@pytest.fixture
def group():
    return GroupFactory(is_public=True)


def person(group=None, role=None):
    client = APIClient()
    if role:
        user = UserFactory()
        group.users.add(user, through_defaults={"role": role})
        client.force_authenticate(user)
    return client


@pytest.fixture
def adder(group):
    return person(group, Membership.Role.CONTRIBUTOR)


@pytest.fixture
def listener(group):
    return person(group, Membership.Role.LISTENER)


def photo():
    file = io.BytesIO()
    Image.new("RGB", (40, 30), "red").save(file, "JPEG")
    return SimpleUploadedFile("pot.jpg", file.getvalue(), "image/jpeg")


@pytest.fixture
def voice(tmp_path):
    path = tmp_path / "v.wav"
    tone = ["-f", "lavfi", "-i", "sine=440:duration=1"]
    subprocess.run(["ffmpeg", "-v", "error", *tone, str(path)], check=True, timeout=30)
    return SimpleUploadedFile("v.wav", path.read_bytes(), "audio/wav")


def things(group):
    return f"/api/v1/group/{group.pk}/things/"


def to_do(group):
    return f"/api/v1/group/{group.pk}/to-do/"


# ── Things ────────────────────────────────────────────────────────────────────


def test_a_word_has_a_voice_a_picture_and_a_meaning_and_everybody_finds_it(
    group, adder, voice
):
    made = adder.post(
        things(group),
        {"kind": "word", "name": "Kuruba", "text": "A shepherd", "voice": voice,
         "picture": photo()},
    )  # fmt: skip
    assert made.status_code == 201, made.data
    assert made.data["voice"].endswith(".m4a") or ".m4a" in made.data["voice"]
    adder.post(things(group), {"kind": "object", "name": "Pot"})
    visitor = person()
    found = visitor.get(f"{things(group)}?search=SHEPHERD&kind=word").data
    assert [t["name"] for t in found] == ["Kuruba"]
    assert visitor.get(f"{things(group)}?search=nobody").data == []


def test_an_object_shows_each_person_only_the_voices_they_may_hear(group, adder):
    open_one = MediaStoreFactory(group=group)
    closed = MediaStoreFactory(group=group, is_public=False)
    made = adder.post(
        things(group),
        {"kind": "object", "name": "Pot",
         "recordings": [str(closed.uuid), str(open_one.uuid)]},
        format="json",
    ).data  # fmt: skip
    assert [r["name"] for r in made["recordings"]] == [closed.name, open_one.name]
    seen = person().get(f"/api/v1/things/{made['uuid']}/").data
    assert [r["name"] for r in seen["recordings"]] == [open_one.name]
    assert seen["may_change"] is False
    of = person().get(f"/api/v1/archive/{open_one.uuid}/things/").data
    assert [t["name"] for t in of] == ["Pot"]
    assert person().get(f"/api/v1/archive/{closed.uuid}/things/").status_code == 404


def test_who_may_only_listen_changes_nothing(group, adder, listener):
    made = adder.post(things(group), {"kind": "object", "name": "Pot"}).data
    address = f"/api/v1/things/{made['uuid']}/"
    for client, code in ((listener, 403), (person(), 401)):
        word = {"kind": "word", "name": "x"}
        assert client.post(things(group), word).status_code == code
        assert client.patch(address, {"name": "x"}).status_code == code
        assert client.delete(address).status_code == code
        assert client.post(f"{address}steps/", {"text": "x"}).status_code == code
    assert Thing.objects.get().name == "Pot"


def test_a_private_collection_keeps_its_things(adder):
    closed = GroupFactory(is_public=False)
    Thing.objects.create(group=closed, kind="word", name="Secret")
    assert person().get(things(closed)).status_code in (401, 403)
    assert person().get(f"/api/v1/group/{closed.pk}/parts/").data["things"] == 0


def test_more_steps_take_no_more_trips_to_put_in_order(group, adder):
    def turn_round(count):
        made = adder.post(things(group), {"kind": "recipe", "name": "Soup"}).data
        steps = f"/api/v1/things/{made['uuid']}/steps/"
        for n in range(count):
            full = adder.post(steps, {"text": f"Stir {n}"}).data
        wanted = [step["id"] for step in reversed(full["steps"])]
        with CaptureQueriesContext(connection) as asked:
            moved = adder.put(steps, {"order": wanted}, format="json")
        assert [step["id"] for step in moved.data["steps"]] == wanted
        return len(asked)

    assert turn_round(12) == turn_round(2)


def test_the_steps_of_a_recipe_are_heard_seen_and_moved(group, adder, voice):
    made = adder.post(things(group), {"kind": "recipe", "name": "Ragi mudde"}).data
    steps = f"/api/v1/things/{made['uuid']}/steps/"
    adder.post(steps, {"text": "Boil water", "picture": photo()})
    full = adder.post(steps, {"voice": voice}).data
    first, second = full["steps"]
    assert (first["text"], bool(first["picture"]), bool(second["voice"])) == (
        "Boil water", True, True,
    )  # fmt: skip
    moved = adder.put(steps, {"order": [second["id"], first["id"]]}, format="json")
    assert [s["id"] for s in moved.data["steps"]] == [second["id"], first["id"]]
    for bad in ([], [first["id"]], [first["id"], first["id"]], "x", None):
        assert adder.put(steps, {"order": bad}, format="json").status_code == 400
    assert adder.post(steps, {"text": " "}).status_code == 400
    left = adder.delete(f"{steps}{first['id']}/").data["steps"]
    assert [s["id"] for s in left] == [second["id"]]


def test_a_thing_waits_in_the_bin_and_then_its_files_go(
    group, adder, voice, django_capture_on_commit_callbacks
):
    made = adder.post(things(group), {"kind": "recipe", "name": "Soup"}).data
    address = f"/api/v1/things/{made['uuid']}/"
    adder.post(f"{address}steps/", {"voice": voice})
    name = ThingStep.objects.get().voice.name
    assert adder.delete(address).status_code == 204
    assert person().get(address).status_code == 404
    assert adder.post(f"{address}restore/").data["steps"]
    adder.delete(address)
    assert default_storage.exists(name)
    with django_capture_on_commit_callbacks(execute=True):
        erase_due(timezone.now() + timedelta(days=400))
    assert not Thing.objects.exists()
    assert not default_storage.exists(name)
    assert [a.did for a in Activity.objects.filter(kind="thing").order_by("pk")] == [
        "added", "removed", "restored", "removed",
    ]  # fmt: skip


def test_a_file_that_is_no_photo_is_refused(group, adder):
    bad = SimpleUploadedFile("x.jpg", b"no photo", "image/jpeg")
    sent = {"kind": "object", "name": "Pot", "picture": bad}
    assert adder.post(things(group), sent).status_code == 400
    assert not Thing.objects.exists()


# ── To do ─────────────────────────────────────────────────────────────────────


def test_a_promise_knows_who_when_and_where_it_was_said(group, adder):
    meeting = MediaStoreFactory(group=group)
    late = {"kind": "promise", "text": "Paint", "who": "Ravi", "due": ""}
    soon = {
        "kind": "promise", "text": "Repair the road", "who": "Sarpanch",
        "due": "2027-01-31", "recording": str(meeting.uuid), "at": "62.5",
    }  # fmt: skip
    assert adder.post(to_do(group), late).status_code == 201
    assert adder.post(to_do(group), soon).status_code == 201
    rows = person().get(to_do(group)).data
    assert [r["text"] for r in rows] == ["Repair the road", "Paint"]
    assert (rows[0]["recording_name"], rows[0]["at"]) == (meeting.name, 62.5)
    said_there = person().get(f"{to_do(group)}?recording={meeting.uuid}").data
    assert len(said_there) == 1
    meeting.is_public = False
    meeting.save()
    hidden = person().get(to_do(group)).data[0]
    assert (hidden["recording"], hidden["recording_name"]) == (None, "")


def test_a_problem_stays_open_until_somebody_shows_that_it_is_solved(
    group, adder, voice
):
    sent = {"kind": "problem", "voice": voice, "picture": photo(), "place": "Well 3"}
    made = adder.post(to_do(group), sent).data
    parts = f"/api/v1/group/{group.pk}/parts/"
    assert person().get(parts).data == {"things": 0, "to_do": 1, "open": 1}
    other = person(group, Membership.Role.CONTRIBUTOR)
    done = f"/api/v1/to-do/{made['uuid']}/done/"
    solved = other.post(done, {"text": "New pump", "done_picture": photo()}).data
    assert solved["done_at"]
    assert solved["done_picture"]
    assert solved["done_text"] == "New pump"
    assert other.post(done, {"text": "Me too"}).status_code == 409
    assert person().get(parts).data["open"] == 0
    again = other.delete(done).data
    assert (again["done_at"], again["done_picture"], again["done_text"]) == (
        None, "", "",
    )  # fmt: skip


def test_a_to_do_that_says_nothing_or_nonsense_is_refused(group, adder, listener):
    elsewhere = MediaStoreFactory()
    for more in (
        {}, {"text": "x", "due": "soon"}, {"text": "x", "at": "nan"},
        {"text": "x", "at": -1}, {"text": "x", "recording": str(elsewhere.uuid)},
    ):  # fmt: skip
        sent = {"kind": "promise", **more}
        assert adder.post(to_do(group), sent).status_code == 400, more
    problem = {"kind": "problem", "text": "x"}
    assert listener.post(to_do(group), problem).status_code == 403
    assert not ToDo.objects.exists()
    assert adder.get(f"{to_do(group)}?recording=x").status_code == 400


def test_the_bin_of_the_collection_shows_a_person_what_they_can_take_back(group, adder):
    thing = adder.post(things(group), {"kind": "object", "name": "Pot"}).data
    task = adder.post(to_do(group), {"kind": "problem", "text": "Dry well"}).data
    adder.delete(f"/api/v1/things/{thing['uuid']}/")
    adder.delete(f"/api/v1/to-do/{task['uuid']}/")
    address = f"/api/v1/media-relation/bin/{group.pk}/"
    mine = adder.get(address).data
    assert [t["name"] for t in mine["things"]] == ["Pot"]
    assert [t["name"] for t in mine["to_do"]] == ["Dry well"]
    other = person(group, Membership.Role.CONTRIBUTOR).get(address).data
    assert other["things"] == other["to_do"] == []


def promises(group, author, count):
    """Each with a recording, from *author* and from somebody else in turn."""
    for number in range(count):
        ToDo.objects.create(
            group=group,
            text="Call them",
            recording=MediaStoreFactory(group=group),
            created_by=UserFactory() if number % 2 else author,
        )


def test_each_role_may_change_its_own_part_of_the_list(group):
    author = UserFactory()
    promises(group, author, 4)

    def may_change(client):
        return [row["may_change"] for row in client.get(to_do(group)).data]

    roles = Membership.Role
    assert may_change(person(group, roles.KEEPER)) == [True] * 4
    for client in (
        person(group, roles.CONTRIBUTOR),
        person(group, roles.LISTENER),
        person(),
    ):
        assert may_change(client) == [False] * 4
    maker = APIClient()
    maker.force_authenticate(author)
    # They left the collection: what they made is no longer theirs to change
    assert may_change(maker) == [False] * 4
    group.users.add(author, through_defaults={"role": roles.CONTRIBUTOR})
    for row in maker.get(to_do(group)).data:
        assert row["may_change"] is (row["by"] == author.username)


def test_a_long_list_does_not_take_more_trips(adder):
    def trips(count):
        group = GroupFactory(is_public=True)
        promises(group, UserFactory(), count)
        with CaptureQueriesContext(connection) as asked:
            assert len(adder.get(to_do(group)).data) == count
        return len(asked)

    assert trips(2) == trips(20)
