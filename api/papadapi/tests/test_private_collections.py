"""A private collection is visible to its members and to nobody else.

One table covers every route that can return private content. Each route is
tried by a visitor without a login, by a logged-in outsider, and by a member.
The member row is the control: it fails if a route is blocked for everybody.
"""

from __future__ import annotations

import base64
import uuid
from typing import TYPE_CHECKING
from unittest.mock import patch

import pytest
from rest_framework.test import APIClient

from papadapi.annotate.models import Annotation
from papadapi.archive.models import MediaStore
from papadapi.common.models import Question, Tags
from papadapi.conftest import (
    AnnotationFactory,
    GroupFactory,
    MediaStoreFactory,
    UserFactory,
)
from papadapi.crdt.models import YDocState
from papadapi.exhibit.models import Exhibit
from papadapi.importexport.models import IERequest
from papadapi.importexport.tasks import _export_sync

if TYPE_CHECKING:
    from papadapi.users.models import User

pytestmark = pytest.mark.django_db

SECRET = "secret-harvest-song"


class World:
    """One of everything that only members may see.

    ``private`` is a private collection, or with ``by_item`` a public one in
    which the recording itself is private.
    """

    def __init__(self, by_item: bool = False) -> None:
        self.member = UserFactory()
        self.outsider = UserFactory()
        self.private = GroupFactory(is_public=by_item)
        self.private.users.add(self.member, through_defaults={"role": "keeper"})
        self.public = GroupFactory(is_public=True)
        self.own = GroupFactory(is_public=False)
        self.own.users.add(self.outsider, through_defaults={"role": "keeper"})
        self.media = MediaStoreFactory(
            group=self.private, name=SECRET, is_public=not by_item
        )
        self.public_media = MediaStoreFactory(group=self.public, name="open song")
        tag = Tags.objects.create(name=SECRET)
        self.media.tags.add(tag)
        self.note = AnnotationFactory(
            media_reference_id=str(self.media.uuid),
            group=self.private,
            annotation_text=SECRET,
        )
        self.reply = AnnotationFactory(
            media_reference_id=str(self.media.uuid),
            group=self.private,
            annotation_text=SECRET,
            reply_to=self.note,
        )
        self.link = AnnotationFactory(
            media_reference_id=str(self.media.uuid),
            group=self.private,
            annotation_text=SECRET,
            annotation_type=Annotation.AnnotationType.MEDIA_REF,
            media_ref_uuid=self.public_media.uuid,
        )
        YDocState.objects.create(
            media_uuid=self.media.uuid, state_vector=SECRET.encode()
        )


@pytest.fixture
def world() -> World:
    return World()


@pytest.fixture(params=["private collection", "private item"])
def hidden(request: pytest.FixtureRequest) -> World:
    return World(by_item=request.param == "private item")


def client_for(user: User | None) -> APIClient:
    client = APIClient()
    if user is not None:
        client.force_authenticate(user)
    return client


READS = {
    "selected collections, media": lambda w: (
        f"/api/v1/archive/?searchFrom=selected_collections"
        f"&searchCollections={w.private.id}"
    ),
    "selected collections, annotations": lambda w: (
        f"/api/v1/annotate/?searchFrom=selected_collections"
        f"&searchCollections={w.private.id}"
    ),
    "annotations of a media": lambda w: f"/api/v1/annotate/search/{w.media.uuid}/",
    "annotations of a media, decoy parameter": lambda w: (
        f"/api/v1/annotate/search/{w.media.uuid}/"
        f"?media_reference_id={w.public_media.uuid}"
    ),
    "replies": lambda w: f"/api/v1/media-relation/replies/{w.note.uuid}/",
    "links to a public media": lambda w: (
        f"/api/v1/media-relation/media-refs/{w.public_media.uuid}/"
    ),
    "tag graph": lambda w: f"/api/v1/group/taggraph/{w.private.id}/",
    "tag names": lambda w: "/api/v1/tags/",
    "one media": lambda w: f"/api/v1/archive/{w.media.uuid}/",
    "one annotation": lambda w: f"/api/v1/annotate/{w.note.uuid}/",
}


@pytest.mark.parametrize("route", READS)
def test_private_content_is_visible_only_to_members(hidden: World, route: str) -> None:
    url = READS[route](hidden)
    assert SECRET not in client_for(None).get(url).content.decode()
    assert SECRET not in client_for(hidden.outsider).get(url).content.decode()
    assert SECRET in client_for(hidden.member).get(url).content.decode()


@pytest.mark.parametrize("route", ["groupmediastats", "groupannotationstats"])
def test_private_statistics_are_visible_only_to_members(
    world: World, route: str
) -> None:
    url = f"/api/v1/{route}/{world.private.id}/"
    assert client_for(None).get(url).status_code in (401, 403)
    assert client_for(world.outsider).get(url).status_code == 403
    assert client_for(world.member).get(url).json()


@pytest.mark.parametrize("route", ["groupmediastats", "groupannotationstats"])
def test_statistics_of_an_unknown_collection_are_not_found(
    world: World, route: str
) -> None:
    assert client_for(world.member).get(f"/api/v1/{route}/999999/").status_code == 404


@pytest.mark.parametrize("bad", ["abc", "", "1,,x", "999999"])
def test_malformed_collection_choice_returns_nothing_private(
    world: World, bad: str
) -> None:
    r = client_for(None).get(
        "/api/v1/archive/",
        {"searchFrom": "selected_collections", "searchCollections": bad},
    )
    assert r.status_code == 200
    assert SECRET not in r.content.decode()


def test_public_collection_can_still_be_selected_by_anyone(world: World) -> None:
    r = client_for(None).get(
        "/api/v1/archive/",
        {"searchFrom": "selected_collections", "searchCollections": world.public.id},
    )
    assert [m["name"] for m in r.json()["results"]] == [world.public_media.name]


# ── Live-editing document ─────────────────────────────────────────────────────


def test_live_document_is_readable_only_by_members(hidden: World) -> None:
    url = f"/api/v1/crdt/{hidden.media.uuid}/"
    assert client_for(hidden.outsider).get(url).status_code == 403
    assert client_for(hidden.member).get(url).status_code == 200


def test_live_document_cannot_be_overwritten_by_an_outsider(hidden: World) -> None:
    url = f"/api/v1/crdt/{hidden.media.uuid}/"
    body = {"state_vector": base64.b64encode(b"vandal").decode()}
    r = client_for(hidden.outsider).put(url, body, format="json")
    assert r.status_code == 403
    state = YDocState.objects.get(media_uuid=hidden.media.uuid)
    assert bytes(state.state_vector) == SECRET.encode()


def test_live_document_for_unknown_media_is_not_created(world: World) -> None:
    missing = uuid.uuid4()
    r = client_for(world.member).put(
        f"/api/v1/crdt/{missing}/", {"state_vector": ""}, format="json"
    )
    assert r.status_code == 404
    assert not YDocState.objects.filter(media_uuid=missing).exists()


# ── Writes by an outsider ─────────────────────────────────────────────────────


def test_outsider_cannot_reply_in_a_private_collection(hidden: World) -> None:
    before = Annotation.objects.count()
    r = client_for(hidden.outsider).post(
        f"/api/v1/media-relation/replies/{hidden.note.uuid}/",
        {"annotation_text": "hello", "media_target": "t=0,1"},
    )
    assert r.status_code == 404
    assert Annotation.objects.count() == before


def test_reply_stays_on_the_media_of_its_parent(world: World) -> None:
    r = client_for(world.member).post(
        f"/api/v1/media-relation/replies/{world.note.uuid}/",
        {
            "annotation_text": "hello",
            "media_target": "t=0,1",
            "media_reference_id": str(world.public_media.uuid),
        },
    )
    assert r.status_code == 201
    assert r.json()["media_reference_id"] == str(world.media.uuid)


def test_outsider_cannot_copy_private_media_into_own_collection(hidden: World) -> None:
    r = client_for(hidden.outsider).put(
        f"/api/v1/archive/copy/{hidden.media.uuid}/",
        {"from_group": hidden.private.id, "to_group": hidden.own.id},
        format="json",
    )
    assert r.status_code == 403
    assert not MediaStore.objects.filter(group=hidden.own).exists()


def test_media_cannot_be_copied_into_a_collection_of_others(world: World) -> None:
    r = client_for(world.outsider).put(
        f"/api/v1/archive/copy/{world.public_media.uuid}/",
        {"from_group": world.public.id, "to_group": world.private.id},
        format="json",
    )
    assert r.status_code == 403
    assert MediaStore.objects.filter(group=world.private).count() == 1


def test_member_can_copy_private_media_between_own_collections(world: World) -> None:
    world.own.users.add(world.member, through_defaults={"role": "keeper"})
    r = client_for(world.member).put(
        f"/api/v1/archive/copy/{world.media.uuid}/",
        {"from_group": world.private.id, "to_group": world.own.id},
        format="json",
    )
    assert r.status_code == 200
    assert MediaStore.objects.filter(group=world.own, name=SECRET).exists()


def test_outsider_cannot_publish_an_exhibit_for_another_collection(
    world: World,
) -> None:
    r = client_for(world.outsider).post(
        "/api/v1/exhibit/",
        {"title": "not yours", "group": world.private.id, "is_public": True},
        format="json",
    )
    assert r.status_code == 403
    assert not Exhibit.objects.exists()


def test_member_can_create_an_exhibit(world: World) -> None:
    r = client_for(world.member).post(
        "/api/v1/exhibit/",
        {"title": "ours", "group": world.private.id},
        format="json",
    )
    assert r.status_code == 201


def test_exhibit_cannot_be_moved_to_a_collection_of_others(world: World) -> None:
    exhibit = Exhibit.objects.create(
        title="mine", group=world.own, created_by=world.outsider
    )
    r = client_for(world.outsider).patch(
        f"/api/v1/exhibit/{exhibit.uuid}/", {"group": world.private.id}, format="json"
    )
    assert r.status_code == 403
    exhibit.refresh_from_db()
    assert exhibit.group == world.own


@pytest.mark.parametrize("action", ["update_question", "remove_question"])
def test_question_of_another_collection_cannot_be_changed(
    world: World, action: str
) -> None:
    question = Question.objects.create(
        question="original", question_mandatory=False, question_type="text"
    )
    world.private.extra_group_questions.add(question)
    r = client_for(world.outsider).put(
        f"/api/v1/group/{action}/{world.own.id}/",
        {"question_id": question.id, "question": "vandal"},
        format="json",
    )
    assert r.status_code == 404
    question.refresh_from_db()
    assert question.question == "original"


# ── An annotation always belongs to the collection of its media ───────────────


def test_new_annotation_gets_the_collection_of_its_media(world: World) -> None:
    client = client_for(world.member)
    r = client.post(
        "/api/v1/annotate/",
        {
            "media_reference_id": str(world.media.uuid),
            "annotation_text": "new",
            "media_target": "t=0,1",
        },
    )
    assert r.status_code == 201
    assert r.json()["group"] == world.private.id
    # An annotation with no collection cannot be answered.
    reply = client.post(
        f"/api/v1/media-relation/replies/{r.json()['uuid']}/",
        {"annotation_text": "answer"},
    )
    assert reply.status_code == 201


def test_copied_annotations_move_to_the_new_collection(world: World) -> None:
    """A public note copied into a private collection must become private."""
    world.own.users.add(world.member, through_defaults={"role": "keeper"})
    AnnotationFactory(
        media_reference_id=str(world.public_media.uuid),
        group=world.public,
        annotation_text="copied note",
    )
    r = client_for(world.member).put(
        f"/api/v1/archive/copy/{world.public_media.uuid}/",
        {
            "from_group": world.public.id,
            "to_group": world.private.id,
            "copy_annotations": True,
        },
        format="json",
    )
    copies = Annotation.objects.filter(media_reference_id=r.json()["uuid"])
    assert [c.group for c in copies] == [world.private]


# ── Export ────────────────────────────────────────────────────────────────────


@pytest.mark.parametrize("kind", ["group", "archive", "annotation"])
def test_outsider_cannot_request_an_export(world: World, kind: str) -> None:
    ids = {
        "group": world.private.id,
        "archive": str(world.media.uuid),
        "annotation": str(world.note.uuid),
    }
    with patch("papadapi.importexport.views.enqueue_after") as enqueue:
        r = client_for(world.outsider).post(
            "/api/v1/export/", {"type": kind, "id": ids[kind]}, format="json"
        )
        assert r.status_code == 403
        enqueue.assert_not_called()
        r = client_for(world.member).post(
            "/api/v1/export/", {"type": kind, "id": ids[kind]}, format="json"
        )
        assert r.status_code == 200
        enqueue.assert_called_once()


@pytest.mark.parametrize("kind", ["archive", "annotation"])
def test_export_job_refuses_a_requester_who_is_not_a_member(
    world: World, kind: str
) -> None:
    """The job checks again: membership can change while a request waits."""
    target = world.media if kind == "archive" else world.note
    request = IERequest.objects.create(
        requested_by=world.outsider,
        request_type="export",
        ie_metadata={"type": kind, "id": str(target.uuid)},
    )
    _export_sync(request.id)
    request.refresh_from_db()
    assert request.is_complete
    assert not request.is_authorized
    assert not request.requested_file


@pytest.mark.parametrize("route", ["export", "import"])
def test_export_record_is_visible_only_to_its_requester(
    world: World, route: str
) -> None:
    record = IERequest.objects.create(
        requested_by=world.member,
        request_type="export",
        ie_metadata={"type": "group", "id": world.private.id},
        detail=SECRET,
    )
    url = f"/api/v1/{route}/{record.request_id}/"
    assert SECRET not in client_for(world.outsider).get(url).content.decode()
    assert SECRET not in client_for(world.outsider).get(
        f"/api/v1/{route}/"
    ).content.decode()
    assert SECRET in client_for(world.member).get(url).content.decode()


# ── Tag search ────────────────────────────────────────────────────────────────


@pytest.mark.parametrize("route", ["archive", "annotate"])
def test_tag_search_matches_whole_and_partial_names(world: World, route: str) -> None:
    tag = Tags.objects.create(name="monsoon")
    note = AnnotationFactory(
        media_reference_id=str(world.public_media.uuid), group=world.public
    )
    world.public_media.tags.add(tag)
    note.tags.add(tag)
    expected = str(world.public_media.uuid if route == "archive" else note.uuid)
    for term in ("monsoon", "Monsoon", "mons"):
        r = client_for(None).get(
            f"/api/v1/{route}/", {"search": term, "searchWhere": "tags"}
        )
        assert [item["uuid"] for item in r.json()["results"]] == [expected]
    r = client_for(None).get(
        f"/api/v1/{route}/", {"search": "winter", "searchWhere": "tags"}
    )
    assert r.json()["results"] == []


# ── A private item in a public collection ─────────────────────────────────────


def test_the_page_of_a_collection_does_not_name_the_tags_of_a_private_item() -> None:
    world = World(by_item=True)
    page = client_for(None).get(f"/api/v1/group/{world.private.id}/")
    assert SECRET not in page.content.decode()


def test_nobody_outside_can_export_a_private_item() -> None:
    world = World(by_item=True)
    r = client_for(world.outsider).post(
        "/api/v1/export/", {"type": "archive", "id": str(world.media.uuid)}
    )
    assert r.status_code == 403


def test_the_switch_hides_and_shows_a_recording_with_its_notes() -> None:
    world = World(by_item=True)
    url = f"/api/v1/archive/{world.media.uuid}/"
    notes = f"/api/v1/annotate/{world.note.uuid}/"
    member, visitor = client_for(world.member), client_for(None)
    assert member.patch(url, {"is_public": "true"}).data["is_public"] is True
    assert [visitor.get(u).status_code for u in (url, notes)] == [200, 200]
    member.patch(url, {"name": "other"})
    assert visitor.get(url).status_code == 200
    member.patch(url, {"is_public": "false"})
    assert {visitor.get(u).status_code for u in (url, notes)} <= {401, 403, 404}


def test_a_note_added_to_a_private_item_is_private_too() -> None:
    world = World(by_item=True)
    note = AnnotationFactory(
        media_reference_id=str(world.media.uuid), group=world.private, is_public=True
    )
    r = client_for(None).get(f"/api/v1/annotate/{note.uuid}/")
    assert r.status_code in (401, 403, 404)


# ── A closed collection ───────────────────────────────────────────────────────


def test_a_closed_public_collection_is_for_its_members_only(world: World) -> None:
    keeper = UserFactory()
    world.public.users.add(keeper, through_defaults={"role": "keeper"})
    r = client_for(keeper).patch(
        f"/api/v1/group/{world.public.id}/", {"is_active": False}, format="json"
    )
    assert r.data["is_active"] is False
    for url in (
        f"/api/v1/group/{world.public.id}/",
        f"/api/v1/archive/{world.public_media.uuid}/",
    ):
        assert client_for(None).get(url).status_code in (401, 403)
        assert client_for(keeper).get(url).status_code == 200
