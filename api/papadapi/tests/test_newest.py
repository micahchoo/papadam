"""The order of a list of recordings."""

from datetime import timedelta

import pytest
from django.utils import timezone
from rest_framework.test import APIClient

from papadapi.archive.models import MediaStore
from papadapi.conftest import GroupFactory, MediaStoreFactory

pytestmark = pytest.mark.django_db

ARCHIVE = "/api/v1/archive/"


@pytest.fixture
def made():
    """The names, from the oldest to the newest. The ids go the other way."""
    group = GroupFactory(is_public=True)
    now = timezone.now()
    names = []
    for days in range(5):
        media = MediaStoreFactory(group=group, name=f"{days} days old")
        MediaStore.objects.filter(pk=media.pk).update(
            created_at=now - timedelta(days=days)
        )
        names.insert(0, media.name)
    return names


def names(**params):
    answer = APIClient().get(ARCHIVE, {"searchFrom": "public", **params})
    assert answer.status_code == 200
    return [r["name"] for r in answer.data["results"]]


def test_newest_gives_the_last_recording_first(made):
    assert names(order="newest") == made[::-1]


def test_a_short_page_of_the_newest_leaves_out_the_oldest(made):
    assert names(order="newest", page_size=2) == made[::-1][:2]


@pytest.mark.parametrize("params", [{}, {"order": ""}, {"order": "-name; drop"}])
def test_without_a_known_order_the_oldest_comes_first(made, params):
    assert names(**params) == made


def test_pages_of_the_newest_repeat_and_skip_nothing_of_one_moment(made):
    MediaStore.objects.update(created_at=timezone.now())
    seen = []
    for page in (1, 2, 3):
        seen += names(order="newest", page_size=2, page=page)
    # The highest id first, and it was made last
    assert seen == made
