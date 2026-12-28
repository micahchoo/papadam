"""A day to open, words of warning, how others may use it, and problems."""

from datetime import timedelta

import pytest
from django.utils import timezone
from rest_framework.test import APIClient

from papadapi.annotate.models import Annotation
from papadapi.archive.tasks import open_due
from papadapi.conftest import (
    AnnotationFactory,
    GroupFactory,
    MediaStoreFactory,
    UserFactory,
)

pytestmark = pytest.mark.django_db


def client_for(person=None):
    client = APIClient()
    if person:
        client.force_authenticate(person)
    return client


@pytest.fixture
def keeper():
    return UserFactory()


@pytest.fixture
def media(keeper):
    group = GroupFactory(is_public=True)
    group.users.add(keeper, through_defaults={"role": "keeper"})
    return MediaStoreFactory(group=group, created_by=keeper, is_public=True)


def url(media):
    return f"/api/v1/archive/{media.uuid}/"


def day(days):
    return (timezone.localdate() + timedelta(days=days)).isoformat()


def test_it_stays_closed_until_the_day_and_then_opens_with_its_notes(keeper, media):
    note = AnnotationFactory(media_reference_id=str(media.uuid), group=media.group)
    r = client_for(keeper).patch(url(media), {"is_public": "true", "opens_on": day(2)})
    assert r.status_code == 200, r.data
    assert (r.data["is_public"], r.data["opens_on"]) == (False, day(2))
    assert client_for().get(url(media)).status_code == 401

    assert open_due(timezone.localdate() + timedelta(days=1)) == 0
    assert client_for().get(url(media)).status_code == 401

    assert open_due(timezone.localdate() + timedelta(days=2)) == 1
    seen = client_for().get(url(media))
    assert (seen.status_code, seen.data["opens_on"]) == (200, None)
    assert Annotation.objects.get(pk=note.pk).is_public


def test_a_keeper_can_open_it_before_the_day(keeper, media):
    client_for(keeper).patch(url(media), {"opens_on": day(9)})
    r = client_for(keeper).patch(url(media), {"is_public": "true", "opens_on": ""})
    assert (r.data["is_public"], r.data["opens_on"]) == (True, None)


def test_a_form_without_the_day_does_not_lose_it(keeper, media):
    client_for(keeper).patch(url(media), {"opens_on": day(9)})
    r = client_for(keeper).patch(url(media), {"name": "New name"})
    assert (r.data["is_public"], r.data["opens_on"]) == (False, day(9))


def test_what_is_in_the_bin_does_not_open(keeper, media):
    client_for(keeper).patch(url(media), {"opens_on": day(1)})
    media.refresh_from_db()
    media.put_in_bin()
    assert open_due(timezone.localdate() + timedelta(days=3)) == 0


@pytest.mark.parametrize(
    "form",
    [
        {"opens_on": day(0)},
        {"opens_on": "soon"},
        {"licence": "mine"},
        {"warning": "x" * 301},
    ],
)
def test_wrong_values_change_nothing(keeper, media, form):
    assert client_for(keeper).patch(url(media), form).status_code == 400
    assert client_for().get(url(media)).status_code == 200


def test_the_warning_and_the_licence_reach_a_visitor(keeper, media):
    form = {"warning": " A death in the family ", "licence": "ask"}
    assert client_for(keeper).patch(url(media), form).status_code == 200
    seen = client_for().get(url(media)).data
    assert (seen["warning"], seen["licence"]) == ("A death in the family", "ask")


def report(media, **form):
    return client_for().post(
        f"{url(media)}take-back/", {"kind": "problem", "reason": "Hate speech", **form}
    )


def test_a_visitor_reports_a_problem_without_a_name(keeper, media):
    r = report(media)
    assert r.status_code == 201, r.data
    [waiting] = client_for(keeper).get("/api/v1/take-back/").data
    assert (waiting["kind"], waiting["reason"], waiting["who"]) == (
        "problem",
        "Hate speech",
        "",
    )


def test_a_problem_needs_words_and_a_speaker_needs_a_name(media):
    assert report(media, reason=" ").status_code == 400
    assert report(media, kind="take_back").status_code == 400
    assert report(media, kind="joke").status_code == 400
