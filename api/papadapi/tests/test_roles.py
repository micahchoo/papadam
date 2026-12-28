"""What a listener, a contributor and a keeper may do in a collection."""

import pytest
from rest_framework.test import APIClient

from papadapi.common.models import Membership
from papadapi.conftest import (
    AnnotationFactory,
    GroupFactory,
    MediaStoreFactory,
    UserFactory,
)
from papadapi.exhibit.models import Exhibit

LISTENER, CONTRIBUTOR, KEEPER = "listener", "contributor", "keeper"


def client_for(user):
    client = APIClient()
    client.force_authenticate(user)
    return client


@pytest.fixture
def place(db):
    """A private collection with one person in each role, and one item of a keeper."""
    group = GroupFactory(is_public=False)
    people = {}
    for role in (LISTENER, CONTRIBUTOR, KEEPER):
        people[role] = UserFactory(username=role)
        group.users.add(people[role], through_defaults={"role": role})
    media = MediaStoreFactory(group=group, created_by=people[KEEPER])
    return group, people, media


def role_in(group, user):
    return Membership.objects.get(group=group, user=user).role


@pytest.mark.parametrize("role", [LISTENER, CONTRIBUTOR, KEEPER])
def test_every_member_can_listen(place, role):
    _, people, media = place
    r = client_for(people[role]).get(f"/api/v1/archive/{media.uuid}/")
    assert r.status_code == 200


@pytest.mark.parametrize(
    ("role", "status"), [(LISTENER, 403), (CONTRIBUTOR, 200), (KEEPER, 200)]
)
def test_only_a_listener_cannot_add_a_note(place, role, status):
    _, people, media = place
    r = client_for(people[role]).post(
        "/api/v1/annotate/",
        {
            "media_reference_id": str(media.uuid),
            "annotation_text": "The rain song",
            "media_target": "t=0,5",
            "annotation_type": "text",
            "tags": "",
        },
    )
    assert r.status_code in ({200, 201} if status == 200 else {status})


@pytest.mark.parametrize(
    ("role", "allowed"), [(LISTENER, False), (CONTRIBUTOR, False), (KEEPER, True)]
)
def test_only_a_keeper_changes_what_another_person_made(place, role, allowed):
    group, people, _ = place
    author = UserFactory()
    media = MediaStoreFactory(group=group, created_by=author, name="before")
    note = AnnotationFactory(
        group=group, media_reference_id=str(media.uuid), created_by=author
    )
    exhibit = Exhibit.objects.create(title="before", group=group, created_by=author)
    client = client_for(people[role])
    codes = {
        client.patch(f"/api/v1/archive/{media.uuid}/", {"name": "x"}).status_code,
        client.patch(
            f"/api/v1/annotate/{note.uuid}/", {"annotation_text": "x"}
        ).status_code,
        client.patch(f"/api/v1/exhibit/{exhibit.uuid}/", {"title": "x"}).status_code,
        client.delete(f"/api/v1/annotate/{note.uuid}/").status_code,
        client.delete(f"/api/v1/archive/{media.uuid}/").status_code,
    }
    assert codes <= ({200, 202, 204} if allowed else {403})


def test_a_contributor_changes_and_deletes_their_own_recording(place):
    group, people, _ = place
    mine = MediaStoreFactory(group=group, created_by=people[CONTRIBUTOR])
    client = client_for(people[CONTRIBUTOR])
    url = f"/api/v1/archive/{mine.uuid}/"
    assert client.patch(url, {"name": "Rain"}).status_code == 200
    assert client.delete(url).status_code < 300


def test_a_contributor_loses_the_right_when_they_become_a_listener(place):
    group, people, _ = place
    mine = MediaStoreFactory(group=group, created_by=people[LISTENER])
    client = client_for(people[LISTENER])
    r = client.patch(f"/api/v1/archive/{mine.uuid}/", {"name": "x"})
    assert r.status_code == 403


def test_a_contributor_can_tag_any_recording(place):
    _, people, media = place
    r = client_for(people[CONTRIBUTOR]).put(
        f"/api/v1/archive/add_tag/{media.uuid}/", {"tags": "Rain, Harvest"}
    )
    assert {t["name"] for t in r.data["tags"]} == {"rain", "harvest"}
    assert {t["count"] for t in r.data["tags"]} == {1}


@pytest.mark.parametrize("role", [LISTENER, CONTRIBUTOR])
def test_only_a_keeper_manages_the_collection(place, role):
    group, people, _ = place
    client = client_for(people[role])
    other = str(people[KEEPER].id)
    base = "/api/v1/group"
    assert client.patch(f"{base}/{group.id}/", {"is_public": True}).status_code == 403
    for action, body in (
        ("add_user", {"user": str(UserFactory().id)}),
        ("remove_user", {"user": other}),
        ("set_role", {"user": str(people[role].id), "role": KEEPER}),
        ("add_question", {"question": "?", "mandatory": False, "type": "text"}),
    ):
        r = client.put(f"{base}/{action}/{group.id}/", body, format="json")
        assert r.status_code == 403, action
    assert client.patch("/api/v1/uiconfig/", {"brand_name": "x"}).status_code == 403


@pytest.mark.parametrize("role", [LISTENER, CONTRIBUTOR])
def test_anyone_can_leave(place, role):
    group, people, _ = place
    r = client_for(people[role]).put(
        f"/api/v1/group/remove_user/{group.id}/", {"user": str(people[role].id)}
    )
    assert r.status_code == 200
    assert not group.users.filter(pk=people[role].pk).exists()


def test_a_keeper_sets_a_role(place):
    group, people, _ = place
    r = client_for(people[KEEPER]).put(
        f"/api/v1/group/set_role/{group.id}/",
        {"user": str(people[LISTENER].id), "role": CONTRIBUTOR},
    )
    assert r.status_code == 200
    assert {u["username"]: u["role"] for u in r.data["users"]}[LISTENER] == CONTRIBUTOR


@pytest.mark.parametrize(
    "body", [{"role": "king"}, {"role": ""}, {}, {"role": KEEPER, "user": "nobody"}]
)
def test_an_unknown_role_or_person_is_refused(place, body):
    group, people, _ = place
    payload = {"user": str(people[LISTENER].id), **body}
    r = client_for(people[KEEPER]).put(f"/api/v1/group/set_role/{group.id}/", payload)
    assert r.status_code == 400
    assert role_in(group, people[LISTENER]) == LISTENER


def test_the_last_keeper_cannot_leave_or_step_down(place):
    group, people, _ = place
    client = client_for(people[KEEPER])
    me = {"user": str(people[KEEPER].id)}
    r = client.put(f"/api/v1/group/remove_user/{group.id}/", me)
    assert r.status_code == 403
    r = client.put(f"/api/v1/group/set_role/{group.id}/", {**me, "role": LISTENER})
    assert r.status_code == 403
    assert role_in(group, people[KEEPER]) == KEEPER


def test_joining_or_adding_makes_a_contributor_and_creating_makes_a_keeper(user):
    public = GroupFactory()
    client = client_for(user)
    client.post(f"/api/v1/group/{public.id}/join/")
    assert role_in(public, user) == CONTRIBUTOR
    made = client.post("/api/v1/group/", {"name": "Mine", "description": ""})
    own = Membership.objects.get(group_id=made.data["id"], user=user)
    assert own.role == KEEPER
    friend = UserFactory()
    client.put(f"/api/v1/group/add_user/{own.group_id}/", {"user": str(friend.id)})
    assert role_in(own.group, friend) == CONTRIBUTOR


def test_joining_again_does_not_lower_a_keeper(user):
    public = GroupFactory()
    public.users.add(user, through_defaults={"role": KEEPER})
    client_for(user).post(f"/api/v1/group/{public.id}/join/")
    assert role_in(public, user) == KEEPER


def test_an_administrator_can_rescue_a_collection_without_a_keeper(admin_user):
    orphan = GroupFactory()
    member = UserFactory()
    orphan.users.add(member)
    url = f"/api/v1/group/set_role/{orphan.id}/"
    body = {"user": str(member.id), "role": KEEPER}
    assert client_for(admin_user).put(url, body).status_code == 200
    # It has a keeper now, so it is no longer the administrator's to manage
    body["role"] = LISTENER
    assert client_for(admin_user).put(url, body).status_code == 403


@pytest.mark.django_db
def test_the_form_for_the_look_is_only_for_who_can_store_it():
    group = GroupFactory(is_public=True)
    for role in ("keeper", "contributor", None):
        person = UserFactory()
        if role:
            group.users.add(person, through_defaults={"role": role})
        client = APIClient()
        client.force_authenticate(person)
        may = client.get("/api/v1/uiconfig/").data["may_change"]
        stored = client.patch("/api/v1/uiconfig/", {"brand_name": "x"}, format="json")
        assert may == (role == "keeper") == (stored.status_code == 200)
    assert APIClient().get("/api/v1/uiconfig/").data["may_change"] is False
