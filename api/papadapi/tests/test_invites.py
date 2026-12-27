"""Join a collection with a link."""

from datetime import timedelta

import pytest
from django.utils import timezone
from rest_framework.test import APIClient

from papadapi.common.models import Invite
from papadapi.common.permissions import role_in
from papadapi.conftest import GroupFactory, UserFactory

pytestmark = pytest.mark.django_db


def client_for(user=None):
    client = APIClient()
    if user:
        client.force_authenticate(user)
    return client


@pytest.fixture
def keeper():
    return UserFactory()


@pytest.fixture
def group(keeper):
    group = GroupFactory(is_public=False)
    group.users.add(keeper, through_defaults={"role": "keeper"})
    return group


def url(group):
    return f"/api/v1/group/{group.pk}/invite/"


def make(keeper, group, role="contributor"):
    answer = client_for(keeper).post(url(group), {"role": role})
    assert answer.status_code == 200, answer.data
    return f"/api/v1/invite/{answer.data['invite']['token']}/"


def test_a_stranger_joins_a_private_collection_with_the_role_of_the_link(keeper, group):
    link = make(keeper, group, "listener")
    stranger = UserFactory()
    seen = client_for(stranger).get(link).data
    assert (seen["name"], seen["is_member"]) == (group.name, False)
    assert client_for(stranger).post(link).status_code == 200
    assert role_in(stranger, group) == "listener"
    assert client_for(stranger).get(link).data["is_member"] is True


def test_a_visitor_sees_the_name_but_must_log_in_to_join(keeper, group):
    link = make(keeper, group)
    assert client_for().get(link).data["name"] == group.name
    assert client_for().post(link).status_code == 401


def test_a_member_keeps_their_role(keeper, group):
    link = make(keeper, group, "listener")
    client_for(keeper).post(link)
    assert role_in(keeper, group) == "keeper"


@pytest.mark.parametrize("role", ["keeper", "", "admin"])
def test_a_link_never_makes_a_keeper(keeper, group, role):
    answer = client_for(keeper).post(url(group), {"role": role})
    assert answer.status_code == 400
    assert not Invite.objects.exists()


@pytest.mark.parametrize("role", ["listener", "contributor", None])
def test_only_a_keeper_sees_or_makes_the_link(keeper, group, role):
    make(keeper, group)
    person = UserFactory()
    if role:
        group.users.add(person, through_defaults={"role": role})
    client = client_for(person)
    for answer in (
        client.get(url(group)),
        client.post(url(group), {"role": "listener"}),
        client.delete(url(group)),
    ):
        assert answer.status_code == 403
    assert Invite.objects.count() == 1


def _new_link(keeper, group):
    make(keeper, group)


def _stop(keeper, group):
    client_for(keeper).delete(url(group))


def _expire(keeper, group):
    Invite.objects.update(expires_at=timezone.now() - timedelta(seconds=1))


def _close(keeper, group):
    type(group).objects.filter(pk=group.pk).update(is_active=False)


@pytest.mark.parametrize("end", [_new_link, _stop, _expire, _close])
def test_a_link_that_ended_opens_nothing(keeper, group, end):
    link = make(keeper, group)
    end(keeper, group)
    stranger = UserFactory()
    assert client_for(stranger).get(link).status_code == 404
    assert client_for(stranger).post(link).status_code == 404
    assert role_in(stranger, group) is None


def test_the_keeper_finds_the_link_again_until_it_ends(keeper, group):
    client = client_for(keeper)
    assert client.get(url(group)).data["invite"] is None
    link = make(keeper, group)
    assert client.get(url(group)).data["invite"]["token"] in link
    _expire(keeper, group)
    assert client.get(url(group)).data["invite"] is None
