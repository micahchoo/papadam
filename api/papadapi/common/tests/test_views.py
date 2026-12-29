"""Tests for common views.

Covers: TagsViewSet, GroupViewSet, UpdateGroupViewSet,
        AddUserFromGroupView, RemoveUserFromGroupView,
        RemoveCustomQuestionFromGroupView, AddCustomQuestionFromGroupView,
        UpdateCustomQuestionFromGroupView, InstanceGroupStats,
        GroupTagGraphView, HealthCheck, RuntimeConfigView
"""

import json

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import RefreshToken

from papadapi.common.models import Group, Question, Tags
from papadapi.conftest import (
    AnnotationFactory,
    GroupFactory,
    MediaStoreFactory,
    TagFactory,
    UserFactory,
)


def _auth_client_for(user):
    """Return an APIClient authenticated as the given user."""
    client = APIClient()
    refresh = RefreshToken.for_user(user)
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {refresh.access_token}")
    return client


# ── TagsViewSet ──────────────────────────────────────────────────────────────


@pytest.mark.django_db
class TestTagsViewSet:
    def test_list_tags_anon_returns_200(self):
        """Anonymous GET returns 200 with tag results."""
        client = APIClient()
        resp = client.get("/api/v1/tags/")
        assert resp.status_code == 200

    def test_list_tags_authed_returns_200(self):
        """Authenticated GET returns 200."""
        user = UserFactory()
        client = _auth_client_for(user)
        resp = client.get("/api/v1/tags/")
        assert resp.status_code == 200

    def test_create_tag_requires_auth(self):
        """POST from anon returns 401."""
        client = APIClient()
        resp = client.post("/api/v1/tags/", data={"name": "new"}, format="json")
        assert resp.status_code == 401

    def test_create_tag_authed_succeeds(self):
        """Authenticated POST creates a tag."""
        user = UserFactory()
        client = _auth_client_for(user)
        resp = client.post("/api/v1/tags/", data={"name": "fresh"}, format="json")
        assert resp.status_code == 201
        assert Tags.objects.filter(name="fresh").exists()

    def test_list_tags_includes_count(self):
        """GET tags endpoint returns tag count data from groups."""
        group = GroupFactory(is_public=True)
        tag = TagFactory(name="counted")
        media = MediaStoreFactory(group=group)
        media.tags.add(tag)
        client = APIClient()
        resp = client.get("/api/v1/tags/")
        assert resp.status_code == 200
        # TagsViewSet overrides get_paginated_response to return a bare list
        # (the UI consumes `Tag[]`, not a paginated envelope).
        assert isinstance(resp.data, list)
        assert any(t["name"] == "counted" and t["count"] == 1 for t in resp.data)


def _tag_names(client, query=""):
    resp = client.get(f"/api/v1/tags/{query}")
    assert resp.status_code == 200
    return [t["name"] for t in resp.data]


@pytest.mark.django_db
@pytest.mark.parametrize("make_item", [MediaStoreFactory, AnnotationFactory])
class TestWhoSeesATag:
    @pytest.mark.parametrize(
        ("group_is_public", "item_is_public"), [(False, True), (True, False)]
    )
    def test_tag_of_a_private_thing_shows_only_to_members(
        self, make_item, group_is_public, item_is_public
    ):
        member, outsider = UserFactory(), UserFactory()
        group = GroupFactory(is_public=group_is_public)
        group.users.add(member)
        # A collection of their own must not open the one of somebody else
        GroupFactory(is_public=False).users.add(outsider)
        make_item(group=group, is_public=item_is_public).tags.add(
            TagFactory(name="secret")
        )

        assert _tag_names(APIClient()) == []
        assert _tag_names(_auth_client_for(outsider)) == []
        assert _tag_names(_auth_client_for(member)) == ["secret"]

    def test_tag_of_a_closed_collection_is_hidden(self, make_item):
        make_item(group=GroupFactory(is_active=False)).tags.add(TagFactory())
        assert _tag_names(APIClient()) == []

    def test_tag_shows_when_one_of_its_uses_is_public(self, make_item):
        tag = TagFactory()
        make_item(group=GroupFactory(is_public=False)).tags.add(tag)
        MediaStoreFactory().tags.add(tag)
        assert _tag_names(APIClient()) == [tag.name]

    def test_tag_that_is_only_in_the_bin_is_hidden(self, make_item):
        make_item(is_delete=True).tags.add(TagFactory())
        assert _tag_names(APIClient()) == []


@pytest.mark.django_db
class TestTagListPages:
    def test_unused_tag_shows_to_everybody(self):
        tag = TagFactory()
        assert _tag_names(APIClient()) == [tag.name]
        assert _tag_names(_auth_client_for(UserFactory())) == [tag.name]

    def test_no_tags_gives_an_empty_list(self):
        assert _tag_names(APIClient()) == []

    def test_tag_with_many_uses_shows_once(self):
        tag = TagFactory()
        for make_item in (MediaStoreFactory, AnnotationFactory):
            for _ in range(3):
                make_item().tags.add(tag)
        assert _tag_names(APIClient()) == [tag.name]

    def test_most_used_first_then_by_name(self):
        for name, count in (("b", 1), ("c", 9), ("a", 1)):
            TagFactory(name=name, count=count)
        assert _tag_names(APIClient()) == ["c", "a", "b"]

    def test_pages_follow_each_other_without_gaps(self):
        TagFactory.create_batch(25)
        client = APIClient()
        everything = _tag_names(client, "?page_size=100")
        first = _tag_names(client)
        assert 0 < len(first) < len(everything) == 25
        assert first == _tag_names(client, "?page=1")
        assert first + _tag_names(client, "?page=2") == everything[: 2 * len(first)]
        assert _tag_names(client, "?page_size=7&page=last") == everything[21:]
        # More digits than a database number can hold
        assert _tag_names(client, f"?page_size={10**30}") == everything

    @pytest.mark.parametrize("page", ["99", "0", "-1", "x"])
    def test_page_that_does_not_exist_gives_404(self, page):
        TagFactory()
        assert APIClient().get(f"/api/v1/tags/?page={page}").status_code == 404

    @pytest.mark.parametrize("hidden", [0, 45, 55])
    def test_suggestions_are_the_first_page_of_all_tags(self, hidden):
        """Also when others use the most used tags, where this person cannot look."""
        member = UserFactory()
        private = GroupFactory(is_public=False)
        private.users.add(member)
        # Three tags for each count: the name decides between them
        tags = [TagFactory(name=f"tag {i:02}", count=99 - i // 3) for i in range(60)]
        MediaStoreFactory(group=private).tags.add(*tags[:hidden])
        MediaStoreFactory().tags.add(*tags[hidden:])

        for client, seen in (
            (_auth_client_for(member), tags),
            (_auth_client_for(UserFactory()), tags[hidden:]),
            (APIClient(), tags[hidden:]),
        ):
            suggested = _tag_names(client)
            assert suggested == _tag_names(client, "?page=1")
            assert suggested == [tag.name for tag in seen[: len(suggested)]]

    def test_list_takes_one_trip_to_the_database(self):
        MediaStoreFactory().tags.add(*TagFactory.create_batch(25))
        with CaptureQueriesContext(connection) as trips:
            assert _tag_names(APIClient())
        assert len(trips) == 1


# ── GroupViewSet ─────────────────────────────────────────────────────────────


@pytest.mark.django_db
class TestGroupViewSet:
    def test_list_public_groups_anon(self):
        """Anonymous user sees public groups."""
        group = GroupFactory(is_public=True, is_active=True)
        client = APIClient()
        resp = client.get("/api/v1/group/")
        assert resp.status_code == 200
        names = [g["name"] for g in resp.data["results"]]
        assert group.name in names

    def test_list_excludes_user_groups_for_authed(self):
        """Authenticated user does not see their own groups in the list."""
        user = UserFactory()
        my_group = GroupFactory(is_public=True, is_active=True)
        my_group.users.add(user, through_defaults={"role": "keeper"})
        other_group = GroupFactory(is_public=True, is_active=True)
        client = _auth_client_for(user)
        resp = client.get("/api/v1/group/")
        assert resp.status_code == 200
        names = [g["name"] for g in resp.data["results"]]
        assert my_group.name not in names
        assert other_group.name in names

    def test_list_membership_joined_returns_only_user_groups(self):
        """?membership=joined inverts the filter: only the user's collections."""
        user = UserFactory()
        my_group = GroupFactory(is_public=True, is_active=True)
        my_group.users.add(user, through_defaults={"role": "keeper"})
        other_group = GroupFactory(is_public=True, is_active=True)
        client = _auth_client_for(user)
        resp = client.get("/api/v1/group/?membership=joined")
        assert resp.status_code == 200
        names = [g["name"] for g in resp.data["results"]]
        assert my_group.name in names
        assert other_group.name not in names

    def test_list_membership_joined_includes_private_member_group(self):
        """A private collection the user belongs to appears under ?membership=joined."""
        user = UserFactory()
        private_group = GroupFactory(is_public=False, is_active=True)
        private_group.users.add(user, through_defaults={"role": "keeper"})
        client = _auth_client_for(user)
        resp = client.get("/api/v1/group/?membership=joined")
        names = [g["name"] for g in resp.data["results"]]
        assert private_group.name in names

    def test_create_group_requires_auth(self):
        """POST from anon returns 401."""
        client = APIClient()
        resp = client.post(
            "/api/v1/group/", data={"name": "test"}, format="json"
        )
        assert resp.status_code == 401

    def test_create_group_authed(self):
        """Authenticated POST creates group and adds creator as member."""
        user = UserFactory()
        other = UserFactory()
        client = _auth_client_for(user)
        resp = client.post(
            "/api/v1/group/",
            data={
                "name": "New Group",
                "description": "A test group",
                "users": str(other.id),
            },
            format="multipart",
        )
        assert resp.status_code == 200
        g = Group.objects.get(name="New Group")
        assert user in g.users.all()
        assert other in g.users.all()

    def test_create_group_with_extra_questions(self):
        """Creating group with group_extra_questions creates Questions."""
        user = UserFactory()
        client = _auth_client_for(user)
        extra = json.dumps(
            {
                "extra": [
                    {"question": "Age?", "mandatory": False, "type": "number"},
                    {"question": "Location?", "mandatory": True, "type": "text"},
                ]
            }
        )
        resp = client.post(
            "/api/v1/group/",
            data={
                "name": "Q Group",
                "description": "has questions",
                "users": "",
                "group_extra_questions": extra,
            },
            format="multipart",
        )
        assert resp.status_code == 200
        g = Group.objects.get(name="Q Group")
        assert g.extra_group_questions.count() == 2


# ── UpdateGroupViewSet ───────────────────────────────────────────────────────


@pytest.mark.django_db
class TestUpdateGroupViewSet:
    def test_retrieve_group_by_id(self):
        """GET /group/<id>/ returns group details."""
        group = GroupFactory(is_public=True)
        client = APIClient()
        resp = client.get(f"/api/v1/group/{group.id}/")
        assert resp.status_code == 200
        assert resp.data["name"] == group.name

    def test_update_group_as_member(self):
        """PUT from member updates group name/description."""
        group = GroupFactory()
        user = UserFactory()
        group.users.add(user, through_defaults={"role": "keeper"})
        client = _auth_client_for(user)
        resp = client.put(
            f"/api/v1/group/{group.id}/",
            data={
                "name": "Updated",
                "description": "New desc",
                "users": "",
            },
            format="multipart",
        )
        assert resp.status_code == 200
        assert resp.data["name"] == "Updated"

    def test_update_group_denied_for_non_member(self):
        """PUT from non-member returns 403."""
        group = GroupFactory()
        user = UserFactory()
        client = _auth_client_for(user)
        resp = client.put(
            f"/api/v1/group/{group.id}/",
            data={"name": "Hacked", "description": "No", "users": ""},
            format="multipart",
        )
        assert resp.status_code == 403

    def test_update_group_adds_new_users(self):
        """PUT with users CSV adds those users to the group."""
        group = GroupFactory()
        user = UserFactory()
        group.users.add(user, through_defaults={"role": "keeper"})
        new_user = UserFactory()
        client = _auth_client_for(user)
        resp = client.put(
            f"/api/v1/group/{group.id}/",
            data={
                "name": group.name,
                "description": group.description,
                "users": str(new_user.id),
            },
            format="multipart",
        )
        assert resp.status_code == 200
        group.refresh_from_db()
        assert new_user in group.users.all()


# ── AddUserFromGroupView ────────────────────────────────────────────────────


@pytest.mark.django_db
class TestAddUserFromGroupView:
    def test_add_user_to_group(self):
        """PUT adds a user to the group."""
        group = GroupFactory()
        member = UserFactory()
        group.users.add(member, through_defaults={"role": "keeper"})
        new_user = UserFactory()
        client = _auth_client_for(member)
        resp = client.put(
            f"/api/v1/group/add_user/{group.id}/",
            data={"user": new_user.id},
            format="json",
        )
        assert resp.status_code == 200
        assert new_user in group.users.all()

    def test_add_user_already_member_is_noop(self):
        """Adding an already-present user does not duplicate membership."""
        group = GroupFactory()
        member = UserFactory()
        group.users.add(member, through_defaults={"role": "keeper"})
        client = _auth_client_for(member)
        resp = client.put(
            f"/api/v1/group/add_user/{group.id}/",
            data={"user": member.id},
            format="json",
        )
        assert resp.status_code == 200
        assert group.users.filter(id=member.id).count() == 1

    def test_add_user_denied_for_non_member(self):
        """Non-member cannot add users."""
        group = GroupFactory()
        outsider = UserFactory()
        new_user = UserFactory()
        client = _auth_client_for(outsider)
        resp = client.put(
            f"/api/v1/group/add_user/{group.id}/",
            data={"user": new_user.id},
            format="json",
        )
        assert resp.status_code == 403


# ── RemoveUserFromGroupView ──────────────────────────────────────────────────


@pytest.mark.django_db
class TestRemoveUserFromGroupView:
    def test_remove_user_from_group(self):
        """PUT removes a user from the group when >1 members."""
        group = GroupFactory()
        member1 = UserFactory()
        member2 = UserFactory()
        group.users.add(member1, member2, through_defaults={"role": "keeper"})
        client = _auth_client_for(member1)
        resp = client.put(
            f"/api/v1/group/remove_user/{group.id}/",
            data={"user": member2.id},
            format="json",
        )
        assert resp.status_code == 200
        assert member2 not in group.users.all()

    def test_remove_last_user_returns_403(self):
        """Cannot remove the last user from a group."""
        group = GroupFactory()
        sole_member = UserFactory()
        group.users.add(sole_member, through_defaults={"role": "keeper"})
        client = _auth_client_for(sole_member)
        resp = client.put(
            f"/api/v1/group/remove_user/{group.id}/",
            data={"user": sole_member.id},
            format="json",
        )
        assert resp.status_code == 403
        assert "only keeper" in resp.data["detail"]

    def test_remove_user_denied_for_non_member(self):
        """Non-member cannot remove users."""
        group = GroupFactory()
        member = UserFactory()
        group.users.add(member, through_defaults={"role": "keeper"})
        outsider = UserFactory()
        client = _auth_client_for(outsider)
        resp = client.put(
            f"/api/v1/group/remove_user/{group.id}/",
            data={"user": member.id},
            format="json",
        )
        assert resp.status_code == 403


# ── RemoveCustomQuestionFromGroupView ────────────────────────────────────────


@pytest.mark.django_db
class TestRemoveCustomQuestionFromGroupView:
    def test_remove_question_from_group(self):
        """PUT removes a question from the group."""
        group = GroupFactory()
        user = UserFactory()
        group.users.add(user, through_defaults={"role": "keeper"})
        q = Question.objects.create(
            question="Test?", question_type="text", question_mandatory=False
        )
        group.extra_group_questions.add(q)
        client = _auth_client_for(user)
        resp = client.put(
            f"/api/v1/group/remove_question/{group.id}/",
            data={
                "question_id": q.id,
                "remove_existing_data": "False",
            },
            format="json",
        )
        assert resp.status_code == 200
        assert q not in group.extra_group_questions.all()

    def test_remove_question_with_existing_data_cleanup(self):
        """PUT with remove_existing_data=True cleans media extra_group_response."""
        group = GroupFactory()
        user = UserFactory()
        group.users.add(user, through_defaults={"role": "keeper"})
        q = Question.objects.create(
            question="Where?", question_type="text", question_mandatory=False
        )
        group.extra_group_questions.add(q)
        media = MediaStoreFactory(
            group=group,
            extra_group_response=[
                {
                    "question_id": q.id,
                    "question": "Where?",
                    "question_type": "text",
                    "question_mandatory": False,
                    "response": "Here",
                }
            ],
        )
        client = _auth_client_for(user)
        resp = client.put(
            f"/api/v1/group/remove_question/{group.id}/",
            data={
                "question_id": q.id,
                "remove_existing_data": "True",
            },
            format="json",
        )
        assert resp.status_code == 200
        media.refresh_from_db()
        # The question response should be removed from the media
        remaining_ids = [r["question_id"] for r in media.extra_group_response]
        assert q.id not in remaining_ids


# ── AddCustomQuestionFromGroupView ───────────────────────────────────────────


@pytest.mark.django_db
class TestAddCustomQuestionFromGroupView:
    def test_add_question_to_group(self):
        """PUT creates and adds a question to the group."""
        group = GroupFactory()
        user = UserFactory()
        group.users.add(user, through_defaults={"role": "keeper"})
        client = _auth_client_for(user)
        resp = client.put(
            f"/api/v1/group/add_question/{group.id}/",
            data={
                "question": "How many?",
                "mandatory": True,
                "type": "number",
                "add_default_value": "False",
            },
            format="json",
        )
        assert resp.status_code == 200
        assert group.extra_group_questions.filter(question="How many?").exists()

    def test_add_question_with_default_value_backfills_media(self):
        """PUT with add_default_value=True backfills existing media."""
        group = GroupFactory()
        user = UserFactory()
        group.users.add(user, through_defaults={"role": "keeper"})
        media = MediaStoreFactory(group=group, extra_group_response=[])
        client = _auth_client_for(user)
        resp = client.put(
            f"/api/v1/group/add_question/{group.id}/",
            data={
                "question": "Name?",
                "mandatory": False,
                "type": "text",
                "add_default_value": "True",
                "default_value": "Unknown",
            },
            format="json",
        )
        assert resp.status_code == 200
        media.refresh_from_db()
        assert len(media.extra_group_response) == 1
        assert media.extra_group_response[0]["response"] == "Unknown"

    def test_add_question_denied_for_non_member(self):
        """Non-member cannot add questions."""
        group = GroupFactory()
        user = UserFactory()
        client = _auth_client_for(user)
        resp = client.put(
            f"/api/v1/group/add_question/{group.id}/",
            data={
                "question": "hack?",
                "mandatory": False,
                "type": "text",
                "add_default_value": "False",
            },
            format="json",
        )
        assert resp.status_code == 403


# ── UpdateCustomQuestionFromGroupView ────────────────────────────────────────


@pytest.mark.django_db
class TestUpdateCustomQuestionFromGroupView:
    def test_update_question_text(self):
        """PUT updates the question text and cascades to media responses."""
        group = GroupFactory()
        user = UserFactory()
        group.users.add(user, through_defaults={"role": "keeper"})
        q = Question.objects.create(
            question="Old?", question_type="text", question_mandatory=False
        )
        group.extra_group_questions.add(q)
        media = MediaStoreFactory(
            group=group,
            extra_group_response=[
                {
                    "question_id": q.id,
                    "question": "Old?",
                    "question_type": "text",
                    "question_mandatory": False,
                    "response": "ans",
                }
            ],
        )
        client = _auth_client_for(user)
        resp = client.put(
            f"/api/v1/group/update_question/{group.id}/",
            data={"question_id": q.id, "question": "New?"},
            format="json",
        )
        assert resp.status_code == 200
        q.refresh_from_db()
        assert q.question == "New?"
        media.refresh_from_db()
        assert media.extra_group_response[0]["question"] == "New?"

    def test_update_nonexistent_question_returns_404(self):
        """PUT with invalid question_id returns 404."""
        group = GroupFactory()
        user = UserFactory()
        group.users.add(user, through_defaults={"role": "keeper"})
        client = _auth_client_for(user)
        resp = client.put(
            f"/api/v1/group/update_question/{group.id}/",
            data={"question_id": 99999, "question": "Nope"},
            format="json",
        )
        assert resp.status_code == 404

    def test_update_question_denied_for_non_member(self):
        """Non-member cannot update questions."""
        group = GroupFactory()
        user = UserFactory()
        q = Question.objects.create(
            question="X?", question_type="text", question_mandatory=False
        )
        client = _auth_client_for(user)
        resp = client.put(
            f"/api/v1/group/update_question/{group.id}/",
            data={"question_id": q.id, "question": "Y?"},
            format="json",
        )
        assert resp.status_code == 403


# ── InstanceGroupStats ───────────────────────────────────────────────────────


@pytest.mark.django_db
class TestInstanceGroupStats:
    def test_superuser_gets_stats(self):
        """Superuser gets 200 with group creation stats."""
        admin = UserFactory(is_superuser=True)
        GroupFactory()
        client = _auth_client_for(admin)
        resp = client.get("/api/v1/instancegroupstats/")
        assert resp.status_code == 200

    def test_normal_user_denied(self):
        """Non-superuser gets 403."""
        user = UserFactory()
        client = _auth_client_for(user)
        resp = client.get("/api/v1/instancegroupstats/")
        assert resp.status_code == 403

    def test_anon_denied(self):
        """Unauthenticated user gets 401."""
        client = APIClient()
        resp = client.get("/api/v1/instancegroupstats/")
        assert resp.status_code == 401


# ── GroupTagGraphView ────────────────────────────────────────────────────────


@pytest.mark.django_db
class TestGroupTagGraphView:
    def test_member_gets_tag_graph(self):
        """Member gets 200 with nodes and links."""
        group = GroupFactory()
        user = UserFactory()
        group.users.add(user, through_defaults={"role": "keeper"})
        tag = TagFactory(name="graphtag")
        media = MediaStoreFactory(group=group)
        media.tags.add(tag)
        client = _auth_client_for(user)
        resp = client.get(f"/api/v1/group/taggraph/{group.id}/")
        assert resp.status_code == 200
        assert "nodes" in resp.data
        assert "links" in resp.data

    def test_anon_public_group_gets_graph(self):
        """Anonymous user can access tag graph of a public group."""
        group = GroupFactory(is_public=True)
        client = APIClient()
        resp = client.get(f"/api/v1/group/taggraph/{group.id}/")
        assert resp.status_code == 200
        assert "nodes" in resp.data

    def test_empty_group_returns_empty_graph(self):
        """Group with no media returns empty nodes/links."""
        group = GroupFactory()
        user = UserFactory()
        group.users.add(user, through_defaults={"role": "keeper"})
        client = _auth_client_for(user)
        resp = client.get(f"/api/v1/group/taggraph/{group.id}/")
        assert resp.status_code == 200
        assert resp.data["nodes"] == []
        assert resp.data["links"] == []


# ── HealthCheck ──────────────────────────────────────────────────────────────


@pytest.mark.django_db
class TestHealthCheck:
    def test_returns_200(self):
        """GET /healthcheck/ returns 200."""
        client = APIClient()
        resp = client.get("/healthcheck/")
        assert resp.status_code == 200


# ── RuntimeConfigView ────────────────────────────────────────────────────────


@pytest.mark.django_db
class TestRuntimeConfigView:
    def test_returns_api_and_crdt_urls(self):
        """GET /config.json returns API_URL and CRDT_URL."""
        client = APIClient()
        resp = client.get("/config.json")
        assert resp.status_code == 200
        assert "API_URL" in resp.data
        assert "CRDT_URL" in resp.data

    def test_returns_empty_string_defaults(self, settings):
        """When env vars not set, values are empty strings."""
        # Ensure no settings are set
        if hasattr(settings, "PUBLIC_API_URL"):
            delattr(settings, "PUBLIC_API_URL")
        if hasattr(settings, "PUBLIC_CRDT_URL"):
            delattr(settings, "PUBLIC_CRDT_URL")
        client = APIClient()
        resp = client.get("/config.json")
        assert resp.status_code == 200
        assert resp.data["API_URL"] == ""
        assert resp.data["CRDT_URL"] == ""


# ── Adversarial ──────────────────────────────────────────────────────────────


@pytest.mark.django_db
class TestCommonViewsAdversarial:
    def test_update_group_with_nonexistent_user_id_returns_400(self):
        """PUT /group/<id>/ with an invalid user id in the CSV returns 400.

        The User PK is a UUID, so a non-UUID value raises Django's
        ValidationError; the view must translate that into a client error
        rather than crashing with a 500.
        """
        group = GroupFactory()
        user = UserFactory()
        group.users.add(user, through_defaults={"role": "keeper"})
        client = _auth_client_for(user)
        resp = client.put(
            f"/api/v1/group/{group.id}/",
            data={
                "name": "ok",
                "description": "ok",
                "users": "999999",
            },
            format="multipart",
        )
        assert resp.status_code == 400
        assert "users" in resp.data

    def test_remove_user_anon_returns_401(self):
        """Anon PUT to remove_user returns 401."""
        group = GroupFactory()
        client = APIClient()
        resp = client.put(
            f"/api/v1/group/remove_user/{group.id}/",
            data={"user": 1},
            format="json",
        )
        assert resp.status_code == 401

    def test_tag_graph_nonexistent_group_returns_404(self):
        """Tag graph for non-existent group returns 404."""
        client = APIClient()
        resp = client.get("/api/v1/group/taggraph/999999/")
        assert resp.status_code == 404

    def test_create_group_empty_users_string(self):
        """Creating group with empty users string does not crash."""
        user = UserFactory()
        client = _auth_client_for(user)
        resp = client.post(
            "/api/v1/group/",
            data={
                "name": "Solo Group",
                "description": "just me",
                "users": "",
            },
            format="multipart",
        )
        # data["users"] is "" which is falsy, so the `if data["users"]:` branch
        # is skipped. Creator is still added.
        assert resp.status_code == 200
        g = Group.objects.get(name="Solo Group")
        assert g.users.count() == 1
        assert user in g.users.all()
