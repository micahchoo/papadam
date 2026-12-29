"""Who comes into a collection, who they are, and what they did there."""

from __future__ import annotations

import subprocess
from datetime import timedelta
from unittest.mock import patch

import pytest
from django.core.files.storage import default_storage
from django.core.files.uploadedfile import SimpleUploadedFile
from django.utils import timezone
from rest_framework.test import APIClient

from papadapi.archive.models import GuestLink, MediaStore
from papadapi.common.activity import forget_old_activity
from papadapi.common.models import Activity, Membership
from papadapi.common.stored_files import file_names
from papadapi.conftest import GroupFactory, MediaStoreFactory, UserFactory

pytestmark = pytest.mark.django_db
ROLES = Membership.Role


def client_for(person=None):
    client = APIClient()
    if person:
        client.force_authenticate(person)
    return client


@pytest.fixture
def group():
    return GroupFactory(is_public=False, name="Secret songs")


@pytest.fixture
def join(group):
    def _join(role=ROLES.CONTRIBUTOR):
        person = UserFactory()
        group.users.add(person, through_defaults={"role": role})
        return person

    return _join


@pytest.fixture
def keeper(join):
    return join(ROLES.KEEPER)


@pytest.fixture(scope="module")
def voice(tmp_path_factory):
    path = tmp_path_factory.mktemp("voice") / "v.webm"
    sound = ["-f", "lavfi", "-i", "sine=duration=2", "-metadata", "title=my street"]
    subprocess.run(["ffmpeg", "-v", "error", *sound, str(path)], check=True)
    return path.read_bytes()


def sound_file(content, kind="audio/webm"):
    return SimpleUploadedFile("v.webm", content, kind)


# ── Asking for a place ────────────────────────────────────────────────────────


def test_a_stranger_asks_and_a_keeper_lets_them_in(group, keeper, join):
    stranger = UserFactory(username="ravi")
    url = f"/api/v1/group/{group.pk}/ask/"
    asked = client_for(stranger).post(url, {"words": "I am from the school"})
    assert asked.status_code == 201
    # The name of a private collection stays private
    assert group.name not in str(asked.data)
    client_for(stranger).post(url, {"words": "Again"})

    assert client_for(join()).get("/api/v1/join-requests/").data == []
    [request] = client_for(keeper).get("/api/v1/join-requests/").data
    assert (request["who"], request["words"]) == ("ravi", "I am from the school")
    assert client_for(keeper).get("/api/v1/news/").data["asks"] == 1

    answer = f"/api/v1/join-requests/{request['id']}/"
    assert client_for(join()).post(answer, {"answer": "listener"}).status_code == 404
    # Never a keeper at once
    assert client_for(keeper).post(answer, {"answer": "keeper"}).status_code == 400
    assert client_for(keeper).post(answer, {"answer": "listener"}).status_code == 204
    assert group.memberships.get(user=stranger).role == ROLES.LISTENER
    assert client_for(keeper).get("/api/v1/join-requests/").data == []


def test_a_no_is_told_and_cannot_be_asked_away(group, keeper):
    stranger = client_for(UserFactory())
    url = f"/api/v1/group/{group.pk}/ask/"
    stranger.post(url)
    [request] = client_for(keeper).get("/api/v1/join-requests/").data
    answer = f"/api/v1/join-requests/{request['id']}/"
    client_for(keeper).post(answer, {"answer": "no"})
    assert stranger.get(url).data["state"] == "no"
    assert stranger.post(url).data["state"] == "no"
    assert client_for(keeper).get("/api/v1/join-requests/").data == []


@pytest.mark.parametrize("change", [{"is_public": True}, {"is_active": False}])
def test_only_an_open_private_collection_can_be_asked(group, change):
    for name, value in change.items():
        setattr(group, name, value)
    group.save()
    url = f"/api/v1/group/{group.pk}/ask/"
    assert client_for(UserFactory()).post(url).status_code == 404


# ── A spoken hello ────────────────────────────────────────────────────────────


def test_members_hear_who_a_person_is_and_others_do_not(group, join, voice):
    ravi, friend = join(), join(ROLES.LISTENER)
    made = client_for(ravi).post("/api/v1/me/hello/", {"hello": sound_file(voice)})
    assert made.status_code == 200, made.data
    ravi.refresh_from_db()
    with default_storage.open(ravi.hello.name) as f:
        content = f.read()
    # A file that an iPhone plays, and nothing about the phone in it
    assert content[4:8] == b"ftyp"
    assert b"my street" not in content
    url = f"/api/v1/group/{group.pk}/hellos/"
    assert list(client_for(friend).get(url).data) == [str(ravi.pk)]
    assert client_for(UserFactory()).get(url).status_code == 403
    # The backup knows it
    assert ravi.hello.name in file_names()


@pytest.mark.parametrize(
    ("content", "kind"),
    [(b"no sound", "audio/webm"), (b"", "audio/webm"), (b"x", "text/html")],
)
def test_what_is_no_sound_is_refused_and_the_old_hello_stays(
    join, voice, content, kind
):
    ravi = join()
    client = client_for(ravi)
    client.post("/api/v1/me/hello/", {"hello": sound_file(voice)})
    before = client.get("/api/v1/me/hello/").data["url"].rsplit("/", 1)[1]
    refused = client.post("/api/v1/me/hello/", {"hello": sound_file(content, kind)})
    assert refused.status_code == 400
    assert client.get("/api/v1/me/hello/").data["url"].endswith(before)


@pytest.mark.parametrize("how", ["taken back", "account deleted"])
def test_the_voice_goes_when_the_person_wants(
    join, voice, how, django_capture_on_commit_callbacks
):
    ravi = join()
    client_for(ravi).post("/api/v1/me/hello/", {"hello": sound_file(voice)})
    ravi.refresh_from_db()
    name = ravi.hello.name
    with django_capture_on_commit_callbacks(execute=True):
        if how == "taken back":
            client_for(ravi).delete("/api/v1/me/hello/")
        else:
            ravi.delete()
    assert not default_storage.exists(name)


# ── What happened ─────────────────────────────────────────────────────────────


def did(person, group):
    r = client_for(person).get(f"/api/v1/group/{group.pk}/activity/")
    assert r.status_code == 200
    return [(a["who"], a["did"], a["kind"], a["name"]) for a in r.data["items"]]


def test_the_list_says_who_did_what_the_newest_first(group, keeper):
    media = MediaStoreFactory(group=group, name="Rain", created_by=keeper)
    me, api = keeper.username, client_for(keeper)
    url = f"/api/v1/archive/{media.uuid}/"
    api.put(url, {"name": "Rain song"})
    api.put(url, {"name": "Rain song, 1974"})
    note = api.post(
        "/api/v1/annotate/",
        {"media_reference_id": str(media.uuid), "annotation_text": "x"},
    )
    assert note.status_code == 201, note.data
    api.delete(url)
    api.post(f"{url}restore/")
    assert did(keeper, group) == [
        (me, "restored", "recording", "Rain song, 1974"),
        (me, "removed", "recording", "Rain song, 1974"),
        (me, "added", "note", "Rain song, 1974"),
        # Two corrections in one hour are one change
        (me, "changed", "recording", "Rain song, 1974"),
    ]


def test_people_who_come_change_and_go_are_in_it(group, keeper):
    ravi = UserFactory(username="ravi")
    api = client_for(keeper)
    api.put(f"/api/v1/group/add_user/{group.pk}/", {"user": str(ravi.pk)})
    api.put(f"/api/v1/group/add_user/{group.pk}/", {"user": str(ravi.pk)})
    role = {"user": str(ravi.pk), "role": "listener"}
    api.put(f"/api/v1/group/set_role/{group.pk}/", role)
    api.put(f"/api/v1/group/remove_user/{group.pk}/", {"user": str(ravi.pk)})
    api.put(f"/api/v1/group/remove_user/{group.pk}/", {"user": str(ravi.pk)})
    assert [row[1:] for row in did(keeper, group)] == [
        ("removed", "person", "ravi"),
        ("changed", "person", "ravi"),
        ("added", "person", "ravi"),
    ]


def test_who_may_only_listen_does_not_see_what_was_removed(group, join):
    url = f"/api/v1/group/{group.pk}/activity/"
    for person in (join(ROLES.LISTENER), UserFactory(), UserFactory(is_superuser=True)):
        join(ROLES.KEEPER)
        assert client_for(person).get(url).status_code == 403


def test_the_list_comes_in_pieces_and_ends_after_a_year(group, keeper):
    for number in range(35):
        Activity.objects.create(
            group=group, did="added", kind="note", name=str(number)
        )
    api, url = client_for(keeper), f"/api/v1/group/{group.pk}/activity/"
    first = api.get(url).data
    rest = api.get(url, {"before": first["items"][-1]["id"]}).data
    names = [a["name"] for a in [*first["items"], *rest["items"]]]
    assert names == [str(n) for n in reversed(range(35))]
    assert (first["more"], rest["more"]) == (True, False)

    long_ago = timezone.now() - timedelta(days=366)
    Activity.objects.filter(name="0").update(at=long_ago)
    assert forget_old_activity() == 1


# ── A guest ───────────────────────────────────────────────────────────────────


@pytest.fixture
def link(group, keeper):
    r = client_for(keeper).post(
        f"/api/v1/group/{group.pk}/guest-link/", {"people": 1}
    )
    assert r.status_code == 200, r.data
    return r.data["link"]["token"]


def send(link, voice, **more):
    form = {"who": "Grandma Devi", "upload": sound_file(voice), **more}
    with patch("papadapi.archive.guests.start_conversion"):
        return client_for().post(f"/api/v1/guest/{link}/", form)


def test_a_guest_is_thanked_also_when_the_queue_is_away(link, voice):
    """Otherwise the guest says it all again, or finds that the link is used up."""
    form = {"who": "Grandma Devi", "upload": sound_file(voice)}
    with patch("papadapi.queue.create_pool", side_effect=ConnectionError):
        sent = client_for().post(f"/api/v1/guest/{link}/", form)
    assert sent.status_code == 201
    assert MediaStore.objects.count() == 1


def test_a_guest_records_once_and_only_members_hear_it(group, keeper, link, voice):
    group.is_public = True
    group.save()
    seen = client_for().get(f"/api/v1/guest/{link}/")
    assert seen.data == {"group_name": group.name}
    assert send(link, voice, name="The flood").status_code == 201

    media = MediaStore.objects.get()
    assert (media.name, media.speaker, media.created_by) == (
        "The flood",
        "Grandma Devi",
        None,
    )
    url = f"/api/v1/archive/{media.uuid}/"
    assert client_for().get(url).status_code in (401, 403, 404)
    assert client_for(keeper).get(url).status_code == 200
    [new] = client_for(keeper).get("/api/v1/news/").data["guests"]
    assert (new["who"], new["name"]) == ("Grandma Devi", "The flood")
    # Once
    assert send(link, voice).status_code == 404
    assert client_for().get(f"/api/v1/guest/{link}/").status_code == 404
    group.is_active = False
    group.save()
    assert client_for(keeper).get("/api/v1/news/").data["guests"] == []
    group.is_active = True
    group.save()
    # A keeper opens it: then it is no news any more
    client_for(keeper).put(url, {"is_public": "true"})
    assert client_for(keeper).get("/api/v1/news/").data["guests"] == []


def test_a_guest_takes_it_back(group, link, voice):
    undo = send(link, voice).data["undo"]
    assert client_for().post("/api/v1/guest/undo/", {"undo": undo}).status_code == 204
    assert MediaStore.objects.get().is_delete
    wrong = {"undo": undo[:-2] + "xx"}
    assert client_for().post("/api/v1/guest/undo/", wrong).status_code == 404


def test_what_is_no_recording_does_not_use_up_the_link(group, link, voice):
    page = SimpleUploadedFile("x.html", b"<script>", "text/html")
    assert send(link, voice, upload=page).status_code == 400
    assert send(link, voice, who="").status_code == 400
    assert not MediaStore.objects.exists()
    assert send(link, voice).status_code == 201


def test_a_stopped_or_old_link_and_a_closed_collection_take_nothing(
    group, keeper, link, voice
):
    GuestLink.objects.update(expires_at=timezone.now())
    assert send(link, voice).status_code == 404
    GuestLink.objects.update(expires_at=timezone.now() + timedelta(days=1))
    group.is_active = False
    group.save()
    assert send(link, voice).status_code == 404
    group.is_active = True
    group.save()
    client_for(keeper).delete(f"/api/v1/group/{group.pk}/guest-link/")
    assert send(link, voice).status_code == 404


def test_only_a_keeper_makes_a_guest_link(group, keeper, join):
    url = f"/api/v1/group/{group.pk}/guest-link/"
    for person in (join(), UserFactory()):
        assert client_for(person).post(url, {"people": 1}).status_code == 403
    assert client_for(keeper).post(url, {"people": 5000}).status_code == 400


# ── A card to log in ──────────────────────────────────────────────────────────


def new_card(person, password="testpass123"):
    return client_for(person).post("/api/v1/me/card/", {"password": password})


def show(secret):
    return client_for().post("/api/v1/card-login/", {"secret": secret})


def test_a_card_opens_the_account_of_its_person(join):
    ravi = join()
    secret = new_card(ravi).data["secret"]
    opened = show(secret)
    assert opened.status_code == 200
    phone = APIClient()
    phone.credentials(HTTP_AUTHORIZATION=f"Bearer {opened.data['access']}")
    assert phone.get("/auth/users/me/").data["username"] == ravi.username
    assert client_for(ravi).get("/api/v1/me/card/").data["used_at"] is not None


def test_a_lost_card_ends_with_a_new_card_a_new_password_or_a_stop(join):
    ravi = join()
    first = new_card(ravi).data["secret"]
    second = new_card(ravi).data["secret"]
    assert [show(first).status_code, show(second).status_code] == [404, 200]
    ravi.set_password("another-one-9")
    ravi.save()
    assert show(second).status_code == 404
    assert client_for(ravi).get("/api/v1/me/card/").data["exists"] is False
    third = new_card(ravi, "another-one-9").data["secret"]
    client_for(ravi).delete("/api/v1/me/card/")
    assert show(third).status_code == 404


@pytest.mark.parametrize("secret", ["", "x", "' OR 1=1"])
def test_a_wrong_card_opens_nothing(join, secret):
    new_card(join())
    assert show(secret).status_code == 404


def test_who_gets_no_card(join):
    ravi = join()
    # A phone that was left open must not give a way in for ever
    assert new_card(ravi, "wrong").status_code == 400
    assert new_card(UserFactory(is_superuser=True)).status_code == 403
    secret = new_card(ravi).data["secret"]
    ravi.is_superuser = True
    ravi.save()
    assert show(secret).status_code == 404
