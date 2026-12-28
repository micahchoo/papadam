"""People talk around a recording: questions, touches, corrections, new recordings."""

import subprocess

import pytest
from django.core.files.base import ContentFile
from rest_framework.test import APIClient

from papadapi.annotate.models import Annotation, Reaction
from papadapi.archive.models import MediaStore
from papadapi.common.models import Membership
from papadapi.conftest import (
    AnnotationFactory,
    GroupFactory,
    MediaStoreFactory,
    UserFactory,
)

pytestmark = pytest.mark.django_db

ROLES = Membership.Role


def client_for(person=None):
    client = APIClient()
    if person:
        client.force_authenticate(person)
    return client


@pytest.fixture
def group():
    return GroupFactory(is_public=True)


@pytest.fixture
def join(group):
    def _join(role=ROLES.CONTRIBUTOR, **more):
        person = UserFactory(**more)
        Membership.objects.create(group=group, user=person, role=role)
        return person

    return _join


@pytest.fixture
def song(group):
    return MediaStoreFactory(group=group, name="Song")


def note_on(media, person, **more):
    return AnnotationFactory(
        media_reference_id=str(media.uuid),
        group=media.group,
        created_by=person,
        **more,
    )


# ── A question ────────────────────────────────────────────────────────────────


def questions(person):
    found = client_for(person).get("/api/v1/news/").data["questions"]
    return [q["text"] for q in found]


def test_a_question_waits_for_the_group_until_somebody_answers(join, song):
    asker, friend, listener = join(), join(), join(ROLES.LISTENER)
    r = client_for(asker).post(
        "/api/v1/annotate/",
        {
            "media_reference_id": str(song.uuid),
            "annotation_text": "Who sings?",
            "media_target": "t=0,5",
            "is_question": "true",
        },
    )
    assert r.status_code == 201, r.data
    assert questions(friend) == ["Who sings?"]
    # Not to the person who asked, who may only listen, or who is not here
    assert questions(asker) == questions(listener) == questions(UserFactory()) == []

    url = f"/api/v1/media-relation/replies/{r.data['uuid']}/"
    answer = client_for(friend).post(url, {"annotation_text": "My aunt"})
    assert answer.status_code == 201
    assert questions(friend) == []
    # A deleted answer is no answer
    client_for(friend).delete(f"/api/v1/annotate/{answer.data['uuid']}/")
    assert questions(friend) == ["Who sings?"]


@pytest.mark.parametrize("role", [ROLES.LISTENER, None])
def test_who_may_only_listen_cannot_reply(join, song, role):
    note = note_on(song, join())
    person = join(role) if role else UserFactory()
    url = f"/api/v1/media-relation/replies/{note.uuid}/"
    assert client_for(person).post(url, {"annotation_text": "x"}).status_code == 403
    assert not Annotation.objects.filter(reply_to=note).exists()


# ── A touch at a moment ───────────────────────────────────────────────────────


def test_everybody_sees_a_touch_but_not_whose_it_is(song):
    me, url = client_for(UserFactory()), f"/api/v1/archive/{song.uuid}/reactions/"
    made = me.post(url, {"kind": "heart", "at": 12.5})
    assert made.status_code == 201
    assert me.post(url, {"kind": "heart", "at": 13}).data["id"] == made.data["id"]
    assert me.post(url, {"kind": "star", "at": 13}).status_code == 201
    [heart, _star] = client_for().get(url).data
    assert heart == {"id": made.data["id"], "kind": "heart", "at": 12.5, "mine": False}
    assert me.get(url).data[0]["mine"] is True


def test_only_i_take_my_touch_away(song):
    me = UserFactory()
    touch = Reaction.objects.create(recording=song, user=me, kind="star", at=1)
    url = f"/api/v1/reactions/{touch.pk}/"
    assert client_for(UserFactory()).delete(url).status_code == 404
    assert client_for(me).delete(url).status_code == 204
    assert not Reaction.objects.exists()


@pytest.mark.parametrize(
    "bad",
    [
        {"kind": "bomb", "at": 1},
        {"kind": "heart", "at": -1},
        {"kind": "heart", "at": "inf"},
        {"kind": "heart", "at": "nan"},
        {"kind": "heart"},
    ],
)
def test_a_wrong_touch_is_refused(song, bad):
    url = f"/api/v1/archive/{song.uuid}/reactions/"
    assert client_for(UserFactory()).post(url, bad).status_code == 400
    assert client_for().post(url, {"kind": "heart", "at": 1}).status_code == 401


def test_a_closed_recording_shows_no_touches(song):
    song.is_public = False
    song.save()
    url = f"/api/v1/archive/{song.uuid}/reactions/"
    stranger = client_for(UserFactory())
    assert stranger.get(url).status_code == 404
    assert stranger.post(url, {"kind": "heart", "at": 1}).status_code == 404


# ── A correction ──────────────────────────────────────────────────────────────


def propose(person, note, text):
    url = f"/api/v1/annotate/{note.uuid}/change/"
    return client_for(person).post(url, {"text": text}).status_code


def waiting(person):
    return client_for(person).get("/api/v1/note-changes/").data["waiting"]


def decide(person, change, accept):
    url = f"/api/v1/note-changes/{change['uuid']}/"
    return client_for(person).post(url, {"accept": accept}).status_code


@pytest.mark.parametrize("accept", [True, False])
def test_the_author_decides_and_the_helper_hears_it(join, song, accept):
    author, helper = join(), join(username="helper")
    note = note_on(song, author, annotation_text="Teh song")
    assert propose(helper, note, "The sing") == 201
    assert propose(helper, note, "The song") == 201  # thought again: still one
    [change] = waiting(author)
    assert (change["who"], change["now"], change["text"]) == (
        "helper", "Teh song", "The song",
    )  # fmt: skip
    assert client_for(author).get("/api/v1/news/").data["changes"] == 1
    assert waiting(helper) == []

    assert decide(helper, change, accept=True) == 404
    assert decide(author, change, accept) == 204
    assert decide(author, change, accept) == 404  # a second tap
    note.refresh_from_db()
    assert note.annotation_text == ("The song" if accept else "Teh song")
    [told] = client_for(helper).get("/api/v1/note-changes/").data["decided"]
    assert told["decision"] == ("accepted" if accept else "declined")


@pytest.mark.parametrize("gone", ["account", "role"])
def test_a_keeper_decides_when_the_author_cannot(join, song, gone):
    author, helper, keeper = join(), join(), join(ROLES.KEEPER)
    note = note_on(song, author, annotation_text="Teh")
    propose(helper, note, "The")
    assert waiting(keeper) == []
    if gone == "account":
        author.delete()
    else:
        Membership.objects.filter(user=author).update(role=ROLES.LISTENER)
        assert waiting(author) == []
    [change] = waiting(keeper)
    assert decide(keeper, change, accept=True) == 204


def test_who_cannot_propose(join, song):
    note = note_on(song, join(), annotation_text="Teh")
    assert propose(join(ROLES.LISTENER), note, "The") == 403
    assert propose(UserFactory(), note, "The") == 403
    assert propose(None, note, "The") == 401
    helper = join()
    assert propose(helper, note, "Teh") == 400
    assert propose(helper, note, "  ") == 400
    note.put_in_bin()
    assert propose(helper, note, "The") == 404


# ── An answer becomes a recording ─────────────────────────────────────────────


@pytest.fixture
def spoken(join, song, tmp_path):
    path = tmp_path / "a.webm"
    tone = ["-f", "lavfi", "-i", "sine=440:duration=2"]
    subprocess.run(["ffmpeg", "-v", "error", *tone, str(path)], check=True, timeout=30)
    note = note_on(song, join(), annotation_type="audio")
    note.annotation_audio.save("a.webm", ContentFile(path.read_bytes()))
    return note


def test_a_spoken_answer_becomes_a_recording_of_the_same_person(join, song, spoken):
    url = f"/api/v1/annotate/{spoken.uuid}/to-recording/"
    song.is_public = False
    song.save()
    spoken.save()  # a note follows its recording
    r = client_for(join(ROLES.KEEPER)).post(
        url, {"name": "What my aunt knows", "description": ""}
    )
    assert r.status_code == 201, r.data
    made = MediaStore.objects.get(uuid=r.data["uuid"])
    assert (made.name, made.group) == ("What my aunt knows", song.group)
    assert made.created_by == spoken.created_by
    assert made.file_extension == "audio/webm"
    assert not made.is_public, "a closed answer must not become open"
    assert made.upload.read() == spoken.annotation_audio.read()
    # Two files: the bin of one must not take the sound of the other
    assert made.upload.name != spoken.annotation_audio.name


def test_who_cannot_make_a_recording_of_an_answer(join, song, spoken):
    url = f"/api/v1/annotate/{spoken.uuid}/to-recording/"
    assert client_for(join()).post(url, {"name": "Mine now"}).status_code == 403
    keeper = client_for(join(ROLES.KEEPER))
    assert keeper.post(url, {"name": ""}).status_code == 400
    written = note_on(song, join())
    silent = f"/api/v1/annotate/{written.uuid}/to-recording/"
    assert keeper.post(silent, {"name": "x"}).status_code == 400
    assert MediaStore.objects.count() == 1
