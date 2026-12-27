"""Reading has a generous limit; writing, password attempts included, a strict one."""

import pytest
from django.core.cache import cache
from rest_framework.test import APIClient
from rest_framework.views import APIView

from papadapi.common.throttling import ReadThrottle, WriteThrottle
from papadapi.conftest import UserFactory

pytestmark = pytest.mark.django_db

LOGIN = "/auth/jwt/create/"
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
