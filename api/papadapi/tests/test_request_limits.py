"""Reading has a generous limit; writing, password attempts included, a strict one."""

import json

import jwt
import pytest
from django.core.cache import cache
from rest_framework.test import APIClient
from rest_framework.views import APIView
from rest_framework_simplejwt.tokens import RefreshToken

from papadapi.common.throttling import ReadThrottle, WriteThrottle
from papadapi.conftest import UserFactory

pytestmark = pytest.mark.django_db

LOGIN = "/auth/jwt/create/"
RENEW = "/auth/jwt/refresh/"
READ = "/api/v1/group/"


@pytest.fixture(autouse=True)
def _limits(monkeypatch, settings):
    """The test settings have no limits; this puts small ones on every view."""
    # The usual test cache forgets everything, so nothing would be counted
    settings.CACHES = {
        "default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}
    }
    cache.clear()
    monkeypatch.setattr(APIView, "throttle_classes", [ReadThrottle, WriteThrottle])
    monkeypatch.setattr(ReadThrottle, "anon_rate", "6/hour")
    monkeypatch.setattr(ReadThrottle, "user_rate", "6/hour")
    monkeypatch.setattr(WriteThrottle, "anon_rate", "2/hour")
    yield
    cache.clear()


def guess(client):
    body = {"username": "someone", "password": "wrong"}
    return client.post(LOGIN, body).status_code


def test_password_attempts_stop_and_reading_goes_on():
    client = APIClient()
    assert [guess(client) for _ in range(3)] == [401, 401, 429]
    assert client.get(READ).status_code == 200


def test_reading_does_not_use_up_the_password_attempts():
    client = APIClient()
    assert [client.get(READ).status_code for _ in range(7)][-2:] == [200, 429]
    assert guess(client) == 401


def test_two_people_at_one_address_do_not_share_a_limit():
    first, second = APIClient(), APIClient()
    first.force_authenticate(UserFactory())
    second.force_authenticate(UserFactory())
    for _ in range(7):
        last = first.get(READ)
    assert last.status_code == 429
    assert second.get(READ).status_code == 200


def token_of(user, **changes):
    token = RefreshToken.for_user(user)
    token.payload.update(changes)
    return str(token)


def renew(token, **more):
    return APIClient().post(RENEW, {"refresh": token, **more}, format="json")


def test_a_school_behind_one_address_stays_logged_in():
    people = UserFactory.create_batch(5)
    assert [renew(token_of(p)).status_code for p in people] == [200] * 5
    # And nobody's renewal was taken from the attempts to log in
    assert [guess(APIClient()) for _ in range(3)] == [401, 401, 429]


def test_a_class_that_comes_back_after_a_week_can_log_in():
    for person in UserFactory.create_batch(5):
        assert renew(token_of(person, exp=1)).status_code == 401
    assert guess(APIClient()) == 401


def test_who_is_locked_out_of_logging_in_can_still_renew():
    for _ in range(3):
        last = guess(APIClient())
    assert last == 429
    assert renew(token_of(UserFactory())).status_code == 200


def test_one_person_cannot_renew_without_end(monkeypatch):
    monkeypatch.setattr(WriteThrottle, "user_rate", "3/hour")
    token = token_of(UserFactory())
    for _ in range(3):
        answer = renew(token)
        token = answer.data["refresh"]
    assert answer.status_code == 200
    assert renew(token).status_code == 429
    assert renew(token_of(UserFactory())).status_code == 200


def forged():
    return jwt.encode({"user_id": 1, "token_type": "refresh"}, "x" * 32)


@pytest.mark.parametrize(
    "body",
    [
        lambda: {"refresh": forged()},
        lambda: {"refresh": "rubbish"},
        lambda: {"refresh": ["a", "list"]},
        lambda: {},
        lambda: "not json",
        # Large on purpose: reading it before it is counted would be the attack
        lambda: {"refresh": token_of(UserFactory()), "more": "x" * 100_000},
    ],
    ids=["forged", "rubbish", "list", "empty", "not json", "large"],
)
def test_what_is_no_token_of_ours_counts_like_a_password_attempt(body):
    sent = body()
    sent = sent if isinstance(sent, str) else json.dumps(sent)
    for _ in range(2):
        first = APIClient().post(RENEW, sent, content_type="application/json")
        assert first.status_code != 429
    last = APIClient().post(RENEW, sent, content_type="application/json")
    assert last.status_code == 429
    assert guess(APIClient()) == 429


@pytest.mark.parametrize(
    "address",
    [
        LOGIN,
        "/api/v1/card-login/",
        "/auth/users/",
        "/auth/users/reset_password/",
        "/auth/users/reset_password_confirm/",
        "/auth/jwt/verify/",
    ],
)
def test_the_other_doors_stay_as_strict_after_renewals(address):
    for person in UserFactory.create_batch(3):
        renew(token_of(person))
    # With a real token too: only the renewal may count for a person
    body = {"refresh": token_of(UserFactory())}
    codes = [APIClient().post(address, body).status_code for _ in range(3)]
    assert codes[-1] == 429
    assert 429 not in codes[:2]
