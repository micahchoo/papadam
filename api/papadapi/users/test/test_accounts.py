"""Accounts: join, members, password reset, password change, deletion."""

import re

import pytest
from django.core import mail
from rest_framework.test import APIClient

from papadapi.annotate.models import Annotation
from papadapi.archive.models import MediaStore
from papadapi.conftest import (
    AnnotationFactory,
    GroupFactory,
    MediaStoreFactory,
    UserFactory,
)

PASSWORD = "testpass123"
NEW = "monsoon-lantern-42"


class Phone(APIClient):
    status: int
    refresh: str


def login(user, password=PASSWORD):
    client = Phone()
    r = client.post(
        "/auth/jwt/create/", {"username": user.username, "password": password}
    )
    if r.status_code == 200:
        client.credentials(HTTP_AUTHORIZATION=f"Bearer {r.data['access']}")
        client.refresh = r.data["refresh"]
    client.status = r.status_code
    return client


@pytest.mark.django_db
class TestJoin:
    def test_a_person_joins_a_public_collection(self, user, group):
        r = login(user).post(f"/api/v1/group/{group.id}/join/")
        assert r.status_code == 200
        assert group.users.filter(pk=user.pk).exists()

    def test_joining_twice_changes_nothing(self, user, group):
        client = login(user)
        client.post(f"/api/v1/group/{group.id}/join/")
        assert client.post(f"/api/v1/group/{group.id}/join/").status_code == 200
        assert group.users.count() == 1

    @pytest.mark.parametrize("flags", [{"is_public": False}, {"is_active": False}])
    def test_a_private_or_closed_collection_does_not_admit_it_exists(self, user, flags):
        closed = GroupFactory(**flags)
        client = login(user)
        hidden = client.post(f"/api/v1/group/{closed.id}/join/")
        missing = client.post("/api/v1/group/999999/join/")
        assert (hidden.status_code, hidden.data) == (404, missing.data)
        assert not closed.users.exists()

    def test_a_visitor_must_log_in_to_join(self, api_client, group):
        assert api_client.post(f"/api/v1/group/{group.id}/join/").status_code == 401


@pytest.mark.django_db
class TestMembers:
    @pytest.mark.parametrize("action", ["add_user", "remove_user"])
    @pytest.mark.parametrize("who", ["not-an-id", "", None])
    def test_an_unknown_person_is_a_clear_refusal(self, member_client, action, who):
        r = member_client.put(
            f"/api/v1/group/{action}/{member_client.group.id}/",
            {"user": who},
            format="json",
        )
        assert r.status_code == 400

    def test_a_member_leaves(self, member_client):
        member_client.group.users.add(
            UserFactory(), through_defaults={"role": "keeper"}
        )
        r = member_client.put(
            f"/api/v1/group/remove_user/{member_client.group.id}/",
            {"user": str(member_client.user.id)},
        )
        assert r.status_code == 200
        assert not member_client.group.users.filter(pk=member_client.user.pk).exists()

    def test_search_does_not_reveal_who_uses_an_email_domain(self, user):
        other = UserFactory(username="asha", email="asha@private.example")
        client = login(user)
        found = client.get("/api/v1/users/search/", {"search": "private.example"})
        assert found.data["results"] == []
        found = client.get("/api/v1/users/search/", {"search": other.email})
        assert [u["username"] for u in found.data["results"]] == ["asha"]

    def test_search_without_a_word_lists_nobody(self, user):
        assert login(user).get("/api/v1/users/search/").data["results"] == []


@pytest.mark.django_db
class TestForgottenPassword:
    def ask(self, email):
        return APIClient().post("/auth/users/reset_password/", {"email": email})

    def confirm(self, body):
        [(uid, token)] = re.findall(r"/auth/reset-password#([^/\s]+)/(\S+)", body)
        return {"uid": uid, "token": token, "new_password": NEW}

    def test_the_link_in_the_email_sets_a_new_password_once(self, user):
        assert self.ask(user.email).status_code == 204
        assert "https://archive.example/auth/reset-password#" in mail.outbox[0].body
        payload = self.confirm(mail.outbox[0].body)
        url = "/auth/users/reset_password_confirm/"
        assert APIClient().post(url, payload).status_code == 204
        assert login(user, NEW).status == 200
        assert login(user).status == 401
        assert APIClient().post(url, payload).status_code == 400

    def test_the_address_given_at_registration_receives_the_link(self):
        person = {"username": "asha", "password": NEW, "email": "asha@example.com"}
        created = APIClient().post(
            "/auth/users/", {**person, "first_name": "", "last_name": ""}
        )
        assert created.status_code == 201
        self.ask(person["email"])
        assert [m.to for m in mail.outbox] == [[person["email"]]]

    def test_an_unknown_email_gets_the_same_answer(self, user):
        known, unknown = self.ask(user.email), self.ask("nobody@example.com")
        assert (known.status_code, known.data) == (unknown.status_code, unknown.data)
        assert len(mail.outbox) == 1

    def test_a_family_that_shares_an_email_gets_a_link_for_each_account(self):
        UserFactory(username="asha", email="home@example.com")
        UserFactory(username="ravi", email="Home@example.com")
        assert self.ask("home@example.com").status_code == 204
        assert len(mail.outbox) == 2
        text = "".join(str(m.body) for m in mail.outbox)
        assert "asha" in text
        assert "ravi" in text

    def test_accounts_without_an_email_never_match(self):
        UserFactory(email="")
        assert self.ask("").status_code == 400
        assert mail.outbox == []


@pytest.mark.django_db
class TestMyAccount:
    def test_a_new_password_ends_every_old_session(self, user):
        here, stolen = login(user), login(user)
        r = here.post(
            "/auth/users/set_password/",
            {"current_password": PASSWORD, "new_password": NEW},
        )
        assert r.status_code == 204
        assert stolen.get("/auth/users/me/").status_code == 401
        renewed = APIClient().post("/auth/jwt/refresh/", {"refresh": stolen.refresh})
        if renewed.status_code == 200:
            stolen.credentials(HTTP_AUTHORIZATION=f"Bearer {renewed.data['access']}")
            assert stolen.get("/auth/users/me/").status_code == 401
        assert login(user, NEW).status == 200

    def test_a_used_refresh_token_ends_when_the_next_one_is_used(self, user):
        """The app must store the new one; see renewAccess in ui/src/lib/outbox.ts"""
        first = login(user).refresh
        r = APIClient().post("/auth/jwt/refresh/", {"refresh": first})
        assert r.status_code == 200
        assert r.data["refresh"] != first
        following = APIClient().post(
            "/auth/jwt/refresh/", {"refresh": r.data["refresh"]}
        )
        assert following.status_code == 200
        again = APIClient().post("/auth/jwt/refresh/", {"refresh": first})
        assert again.status_code == 401
        assert "blacklisted" in str(again.data["detail"])

    def test_the_login_of_a_deleted_person_ends(self, user):
        refresh = login(user).refresh
        user.delete()
        r = APIClient().post("/auth/jwt/refresh/", {"refresh": refresh})
        assert r.status_code == 401

    def test_a_person_changes_their_name(self, user):
        r = login(user).patch("/auth/users/me/", {"first_name": "Asha"})
        assert r.data["first_name"] == "Asha"

    def test_a_new_recovery_email_needs_the_password(self, user):
        client = login(user)
        r = client.patch("/auth/users/me/", {"email": "thief@example.com"})
        assert r.status_code == 400
        r = client.patch(
            "/auth/users/me/",
            {"email": "new@example.com", "current_password": PASSWORD},
        )
        assert r.data["email"] == "new@example.com"
        assert "current_password" not in r.data

    def test_a_person_cannot_make_themselves_an_administrator(self, user):
        login(user).patch("/auth/users/me/", {"is_superuser": True})
        user.refresh_from_db()
        assert not user.is_superuser


@pytest.mark.django_db
class TestDeleteAccount:
    def delete(self, user, password=PASSWORD):
        return login(user).delete("/auth/users/me/", {"current_password": password})

    def test_recordings_and_notes_stay_in_the_archive(self, user, group):
        group.users.add(user, UserFactory())
        media = MediaStoreFactory(group=group, created_by=user)
        note = AnnotationFactory(
            group=group, media_reference_id=str(media.uuid), created_by=user
        )
        assert self.delete(user).status_code == 204
        assert MediaStore.objects.get(pk=media.pk).created_by is None
        assert Annotation.objects.get(pk=note.pk).created_by is None
        page = APIClient().get(f"/api/v1/archive/{media.uuid}/")
        assert page.status_code == 200

    def test_the_only_member_must_first_find_a_successor(self, user):
        alone = GroupFactory(is_public=False, name="Harvest songs")
        alone.users.add(user, through_defaults={"role": "keeper"})
        r = self.delete(user)
        assert r.status_code == 400
        assert "Harvest songs" in str(r.data)
        assert type(user).objects.filter(pk=user.pk).exists()

    def test_a_wrong_password_deletes_nothing(self, user):
        assert self.delete(user, "wrong").status_code == 400
        assert type(user).objects.filter(pk=user.pk).exists()


@pytest.mark.django_db
@pytest.mark.parametrize(("host", "expected"), [("smtp.example", True), (None, False)])
def test_the_app_learns_if_this_server_can_send_email(
    api_client, settings, host, expected
):
    settings.EMAIL_HOST = host
    assert api_client.get("/config.json").json()["EMAIL"] is expected
