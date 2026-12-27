"""How much arrived on each day, for a collection and for the whole site."""

from datetime import UTC, datetime, timedelta

import pytest
from rest_framework.test import APIClient

from papadapi.annotate.models import Annotation
from papadapi.archive.models import MediaStore
from papadapi.conftest import (
    AnnotationFactory,
    GroupFactory,
    MediaStoreFactory,
    UserFactory,
)

pytestmark = pytest.mark.django_db

FIRST = datetime(2026, 1, 1, 12, tzinfo=UTC)


def client_for(user):
    client = APIClient()
    if user:
        client.force_authenticate(user)
    return client


def made(item, day):
    type(item).objects.filter(pk=item.pk).update(created_at=FIRST + timedelta(days=day))
    return item


def total(response):
    assert response.status_code == 200
    return sum(row["total"] for row in response.data)


@pytest.fixture
def world():
    member = UserFactory()
    group = GroupFactory(is_public=True)
    group.users.add(member)
    for day in (0, 0, 3):
        media = made(MediaStoreFactory(group=group), day)
        made(AnnotationFactory(group=group, media_reference_id=str(media.uuid)), day)
    hidden = MediaStoreFactory(group=group, is_public=False)
    AnnotationFactory(group=group, media_reference_id=str(hidden.uuid))
    gone = MediaStoreFactory(group=group, is_delete=True)
    AnnotationFactory(group=group, media_reference_id=str(gone.uuid), is_delete=True)
    return member, group


@pytest.mark.parametrize("route", ["groupmediastats", "groupannotationstats"])
def test_a_collection_counts_what_each_person_can_open(world, route):
    member, group = world
    url = f"/api/v1/{route}/{group.id}/"
    rows = client_for(member).get(url).data
    assert rows[0] == {"created_date": "2026-01-01", "total": 2}
    assert total(client_for(member).get(url)) == 4
    assert total(client_for(None).get(url)) == 3


@pytest.mark.parametrize(
    ("route", "model"),
    [("instancemediastats", MediaStore), ("instanceannotationstats", Annotation)],
)
def test_the_site_counts_every_day_however_long_it_exists(world, route, model):
    _, group = world
    for day in range(10, 50):
        media = made(MediaStoreFactory(group=group), day)
        made(AnnotationFactory(group=group, media_reference_id=str(media.uuid)), day)
    url = f"/api/v1/{route}/"
    admin = client_for(UserFactory(is_superuser=True))
    assert total(admin.get(url)) == model.objects.filter(is_delete=False).count()
    assert client_for(UserFactory()).get(url).status_code == 403
