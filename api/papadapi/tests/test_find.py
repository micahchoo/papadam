"""Find recordings by year, by a search that was kept, and with tidy tags."""

from concurrent.futures import ThreadPoolExecutor, wait
from datetime import UTC, datetime, timedelta

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.utils import timezone
from rest_framework.test import APIClient

from papadapi.archive.models import MediaStore
from papadapi.common.models import Membership, TagPicture, Tags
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
def group():
    return GroupFactory(is_public=True)


@pytest.fixture
def keeper(group):
    person = UserFactory()
    group.users.add(person, through_defaults={"role": Membership.Role.KEEPER})
    return person


def recording(group, name, happened="", added=2020, **more):
    media = MediaStoreFactory(group=group, name=name, happened=happened, **more)
    at = datetime(added, 6, 1, tzinfo=UTC)
    MediaStore.objects.filter(pk=media.pk).update(created_at=at)
    return media


# ── By year ───────────────────────────────────────────────────────────────────


def test_a_story_stands_in_its_own_year_and_not_in_that_of_the_upload(group):
    recording(group, "Flood", "1974-08")
    recording(group, "Well", "1974")
    recording(group, "Nobody knows", added=2021)
    recording(group, "Closed", "1950", is_public=False)
    years = client_for().get(f"/api/v1/group/{group.pk}/years/").data
    assert years == [{"year": "1974", "count": 2}, {"year": "2021", "count": 1}]

    def of(year):
        found = client_for().get(f"/api/v1/archive/?year={year}").data["results"]
        return {r["name"] for r in found}

    assert of("1974") == {"Flood", "Well"}
    assert of("2021") == {"Nobody knows"}
    assert of("2020") == of("1950") == of("0000") == of("19") == of("x") == set()


@pytest.mark.parametrize(
    ("when", "code"),
    [
        ("1974", 200),
        ("1974-05", 200),
        ("1974-05-12", 200),
        ("", 200),
        ("74", 400),
        ("1974-13", 400),
        ("1974-02-30", 400),
        ("0000", 400),
        ("last year", 400),
        ("१९७४", 400),
        ((timezone.localdate() + timedelta(days=2)).isoformat(), 400),
    ],
)
def test_when_it_was_can_be_only_a_year(group, keeper, when, code):
    media = recording(group, "Song")
    url = f"/api/v1/archive/{media.uuid}/"
    r = client_for(keeper).patch(url, {"happened": when})
    assert r.status_code == code
    media.refresh_from_db()
    assert media.happened == (when if code == 200 else "")


# ── A search with a name ──────────────────────────────────────────────────────

SAVED = "/api/v1/saved-searches/"


def test_a_long_search_in_hindi_is_kept():
    me = client_for(UserFactory())
    words = "बारिश का गीत " * 20
    assert me.post(SAVED, {"name": "a", "query": f"q={words}"}).status_code == 201


def test_a_search_is_kept_for_its_owner_only():
    me, other = client_for(UserFactory()), client_for(UserFactory())
    made = me.post(SAVED, {"name": "Rain songs", "query": "?q=rain+song&in=3&evil=1"})
    assert made.status_code == 201
    assert made.data["query"] == "q=rain+song&in=3"
    again = me.post(SAVED, {"name": "Rain songs", "query": "q=rain&year=1974"})
    assert [s["query"] for s in me.get(SAVED).data] == ["q=rain&year=1974"]
    assert other.get(SAVED).data == []
    url = f"{SAVED}{again.data['id']}/"
    assert other.delete(url).status_code == 404
    assert me.delete(url).status_code == 204
    assert me.get(SAVED).data == []


@pytest.mark.parametrize(
    "bad",
    [
        {"name": "", "query": "q=a"},
        {"name": "a", "query": ""},
        {"name": "a", "query": "javascript:alert(1)"},
        {"name": "a", "query": "q=" + "a" * 4001},
        # Short as it is sent, too long as it is kept
        {"name": "a", "query": "q=" + "अ" * 500},
    ],
)
def test_what_is_no_search_is_refused(bad):
    assert client_for(UserFactory()).post(SAVED, bad).status_code == 400
    assert client_for().post(SAVED, {"name": "a", "query": "q=a"}).status_code == 401


# ── Double tags ───────────────────────────────────────────────────────────────


def tags_of(thing):
    return {t.name for t in thing.tags.all()}


def test_double_tags_become_one_in_this_collection_only(group, keeper):
    song, songs, rain = (Tags.objects.create(name=n) for n in ("song", "songs", "rain"))
    one, two = recording(group, "1"), recording(group, "2")
    one.tags.add(song, songs, rain)
    two.tags.add(songs)
    note = AnnotationFactory(media_reference_id=str(one.uuid), group=group)
    note.tags.add(songs)
    elsewhere = recording(GroupFactory(), "3")
    elsewhere.tags.add(songs)
    TagPicture.objects.create(group=group, tag=songs, picture="🎵")

    url = f"/api/v1/group/{group.pk}/merge-tags/"
    r = client_for(keeper).post(url, {"tags": [song.pk, songs.pk], "name": "Song"})
    assert r.data == {"id": song.pk, "name": "song"}
    assert tags_of(one) == {"song", "rain"}
    assert tags_of(two) == tags_of(note) == {"song"}
    assert tags_of(elsewhere) == {"songs"}
    assert TagPicture.objects.get(group=group).tag == song
    song.refresh_from_db()
    assert song.count == 3


def test_joining_the_tags_of_many_takes_no_more_trips(group, keeper):
    def trips(count, old):
        tag = Tags.objects.create(name=old)
        for n in range(count):
            media = recording(group, f"{old} {n}")
            media.tags.add(tag)
            note = AnnotationFactory(media_reference_id=str(media.uuid), group=group)
            note.tags.add(tag)
        url = f"/api/v1/group/{group.pk}/merge-tags/"
        with CaptureQueriesContext(connection) as asked:
            r = client_for(keeper).post(url, {"tags": [tag.pk], "name": "song"})
        assert r.status_code == 200
        return len(asked)

    trips(1, "warm")  # makes the tag that is kept
    assert trips(2, "few") == trips(10, "many")
    assert Tags.objects.get(name="song").count == 2 * (1 + 2 + 10)


@pytest.mark.skipif(
    connection.vendor != "postgresql", reason="SQLite does not lock single rows"
)
@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("does", ["tags one more", "joins the other way"])
def test_what_another_person_does_while_tags_are_joined_loses_no_tag(
    group, keeper, does
):
    song, songs = (Tags.objects.create(name=n) for n in ("song", "songs"))
    both, late = recording(group, "both"), recording(group, "late")
    both.tags.add(song, songs)
    url = f"/api/v1/group/{group.pk}/merge-tags/"

    def other():
        try:
            if does == "tags one more":
                late.tags.add(songs)
            else:
                sent = {"tags": [song.pk], "name": "songs"}
                assert client_for(keeper).post(url, sent).status_code == 200
        finally:
            connection.close()

    waits = []

    def before_the_first_delete(execute, sql, params, many, context):
        if not waits and sql.startswith("DELETE"):
            waits.append(pool.submit(other))
            # Time to finish, unless it must wait until the tags are joined
            wait(waits, timeout=0.5)
        return execute(sql, params, many, context)

    with ThreadPoolExecutor(1) as pool:
        with connection.execute_wrapper(before_the_first_delete):
            sent = {"tags": [songs.pk], "name": "song"}
            assert client_for(keeper).post(url, sent).status_code == 200
        waits[0].result()
    assert len(tags_of(both)) == 1
    assert tags_of(late) == ({"songs"} if does == "tags one more" else set())


def test_only_a_keeper_joins_tags(group, keeper):
    tag = Tags.objects.create(name="song")
    contributor = UserFactory()
    group.users.add(contributor)
    url = f"/api/v1/group/{group.pk}/merge-tags/"
    good = {"tags": [tag.pk], "name": "x"}
    assert client_for(contributor).post(url, good).status_code == 403
    for bad in (
        {"tags": [], "name": "x"},
        {"tags": [tag.pk], "name": " "},
        {"tags": [999999], "name": "x"},
    ):
        r = client_for(keeper).post(url, bad, format="json")
        assert r.status_code == 400
