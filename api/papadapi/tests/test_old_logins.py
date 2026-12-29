"""Logins that are over leave the database at night; the others keep working."""

from datetime import timedelta
from unittest.mock import patch

import pytest
from asgiref.sync import async_to_sync
from django.utils import timezone
from rest_framework.test import APIClient
from rest_framework_simplejwt.token_blacklist.models import (
    BlacklistedToken,
    OutstandingToken,
)

from papadapi.archive.models import MediaStore
from papadapi.common.tasks import erase_daily
from papadapi.conftest import MediaStoreFactory, UserFactory

# The night has its own thread, which sees only what is stored
pytestmark = pytest.mark.django_db(transaction=True)

FLUSH = (
    "rest_framework_simplejwt.token_blacklist.management.commands"
    ".flushexpiredtokens.Command.handle"
)


def night():
    async_to_sync(erase_daily)({})


def log_in():
    r = APIClient().post(
        "/auth/jwt/create/",
        {"username": UserFactory().username, "password": "testpass123"},
    )
    assert r.status_code == 200, r.data
    return r.data["refresh"]


def renew(refresh):
    return APIClient().post("/auth/jwt/refresh/", {"refresh": refresh})


def make_old():
    """The time of every login up to now is over."""
    OutstandingToken.objects.update(expires_at=timezone.now() - timedelta(seconds=1))


def test_only_logins_that_are_over_leave():
    # One that was used, the one that came for it and ended it, and the next
    renew(renew(log_in()).data["refresh"])
    make_old()
    live = log_in()
    night()
    assert [t.token for t in OutstandingToken.objects.all()] == [live]
    assert not BlacklistedToken.objects.exists()
    assert renew(live).status_code == 200


def test_a_used_login_is_still_refused_after_the_night():
    used = log_in()
    fresh = renew(used).data["refresh"]
    fresh = renew(fresh).data["refresh"]  # this ends the used one
    night()
    assert renew(used).status_code == 401
    assert renew(fresh).status_code == 200


def test_a_night_without_old_logins_is_quiet():
    night()
    assert not OutstandingToken.objects.exists()


def test_a_failure_with_the_logins_keeps_nothing_else_from_being_erased():
    due = {"is_delete": True, "delete_at": timezone.now()}
    gone = MediaStoreFactory(**due)
    with patch(FLUSH, side_effect=RuntimeError), pytest.raises(RuntimeError):
        night()
    assert not MediaStore.objects.filter(pk=gone.pk).exists()
