"""A renewed login whose answer never reached the phone, and what still ends a login."""

from datetime import timedelta
from unittest.mock import patch

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.utils import timezone
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import RefreshToken

from papadapi.conftest import UserFactory

pytestmark = pytest.mark.django_db


def log_in(user=None):
    r = APIClient().post(
        "/auth/jwt/create/",
        {"username": (user or UserFactory()).username, "password": "testpass123"},
    )
    assert r.status_code == 200, r.data
    return r.data["refresh"]


def ask(refresh):
    return APIClient().post("/auth/jwt/refresh/", {"refresh": refresh})


def renew(refresh):
    r = ask(refresh)
    assert r.status_code == 200, r.data
    return r.data["refresh"]


def opens(access):
    client = APIClient(HTTP_AUTHORIZATION=f"Bearer {access}")
    return client.get("/auth/users/me/").status_code == 200


def test_a_phone_that_never_got_the_answer_stays_logged_in():
    has = log_in()
    for _hour in range(3):
        for _lost in range(3):
            assert ask(has).status_code == 200
        answer = ask(has)
        assert opens(answer.data["access"])
        has = answer.data["refresh"]


def test_the_old_login_ends_when_the_phone_shows_the_new_one():
    old = log_in()
    new = renew(old)
    newer = renew(new)
    assert ask(old).status_code == 401
    renew(newer)
    assert ask(new).status_code == 401


def test_a_login_never_becomes_two():
    """A stolen copy cannot live on beside the phone with a life of its own."""
    phone = thief = log_in()
    phone, thief = renew(phone), renew(thief)
    assert phone == thief
    renew(renew(phone))
    assert ask(thief).status_code == 401


def test_asking_again_gives_no_more_time():
    old = log_in()
    new = renew(old)
    later = timezone.now() + timedelta(days=6)
    with patch("rest_framework_simplejwt.tokens.aware_utcnow", return_value=later):
        assert renew(old) == new
    after_its_week = timezone.now() + timedelta(days=7, minutes=1)
    with patch(
        "rest_framework_simplejwt.tokens.aware_utcnow", return_value=after_its_week
    ):
        assert ask(old).status_code == 401


def test_a_new_password_ends_both():
    user = UserFactory()
    old = log_in(user)
    new = renew(old)
    r = APIClient(HTTP_AUTHORIZATION=f"Bearer {ask(old).data['access']}").post(
        "/auth/users/set_password/",
        {"current_password": "testpass123", "new_password": "a-new-Secret-81"},
    )
    assert r.status_code == 204, r.data
    for token in (old, new):
        assert not opens(ask(token).data["access"])


def test_a_person_who_is_shut_out_can_renew_with_neither():
    user = UserFactory()
    old = log_in(user)
    new = renew(old)
    user.is_active = False
    user.save()
    assert [ask(old).status_code, ask(new).status_code] == [401, 401]


def test_a_login_from_before_this_rule_goes_on():
    user = UserFactory()
    # As the old rule made them: the used one ended at once
    used = RefreshToken.for_user(user)
    used.blacklist()
    has = str(RefreshToken.for_user(user))
    assert ask(str(used)).status_code == 401
    assert renew(has) == renew(has)
    renew(renew(has))
    assert ask(has).status_code == 401


def test_a_renewal_costs_the_same_however_long_the_login_lasts():
    def trips(token):
        with CaptureQueriesContext(connection) as asked:
            token = renew(token)
        return len(asked), token

    first, token = trips(renew(log_in()))
    for _ in range(10):
        token = renew(token)
    assert trips(token)[0] == first
