"""The migration that joins doubled tags: nothing that had a tag loses it."""

import pytest
from django.db import IntegrityError, connection, transaction
from django.db.migrations.executor import MigrationExecutor
from rest_framework.test import APIClient

from papadapi.common.models import TagPicture, Tags
from papadapi.conftest import (
    AnnotationFactory,
    GroupFactory,
    MediaStoreFactory,
    TagFactory,
)

pytestmark = pytest.mark.django_db(transaction=True)

A = "/api/v1"
JOINED = [("common", "0030_one_row_per_tag")]


def go_to(target):
    MigrationExecutor(connection).migrate(target)


@pytest.fixture(autouse=True)
def before():
    """The database as it was: a name can have many rows."""
    go_to([("common", "0029_numbers")])
    yield
    Tags.objects.all().delete()
    go_to(JOINED)


def note_with(*tags):
    song = MediaStoreFactory()
    made = AnnotationFactory(media_reference_id=str(song.uuid), group=song.group)
    made.tags.add(*tags)
    return made


def recording(*tags, **more):
    made = MediaStoreFactory(**more)
    made.tags.add(*tags)
    return made


def shown_tags(kind, item):
    seen = APIClient().get(f"{A}/{kind}/{item.uuid}/")
    assert seen.status_code == 200
    return [(t["id"], t["name"]) for t in seen.data["tags"]]


def all_tags():
    return {t["name"]: t["count"] for t in APIClient().get(f"{A}/tags/").data}


def pictures_of(group):
    seen = APIClient().get(f"{A}/group/{group.pk}/").data["tag_pictures"]
    return [(p["name"], p["picture"]) for p in seen]


def test_doubled_tags_become_the_oldest_and_keep_their_links():
    oldest, second, third = (TagFactory(name=n) for n in ("Rain", "rain", " RAIN "))
    song = TagFactory(name="song")
    a, b = recording(oldest), recording(second, song)
    note = note_with(third)
    go_to(JOINED)
    rain = (oldest.pk, "rain")
    assert shown_tags("archive", a) == [rain]
    assert sorted(shown_tags("archive", b)) == [rain, (song.pk, "song")]
    assert shown_tags("annotate", note) == [rain]
    assert all_tags() == {"rain": 3, "song": song.count}


def test_an_item_with_both_rows_has_the_tag_once():
    rows = [TagFactory(name="rain") for _ in range(3)]
    all_three, last_two = recording(*rows), recording(*rows[1:])
    note = note_with(*rows[1:])
    go_to(JOINED)
    once = [(rows[0].pk, "rain")]
    assert shown_tags("archive", all_three) == once
    assert shown_tags("archive", last_two) == once
    assert shown_tags("annotate", note) == once
    assert all_tags() == {"rain": 3}


def test_a_name_with_one_row_only_changes_its_letters():
    tag = TagFactory(name=" Ünïque ", count=7)
    song = recording(tag)
    go_to(JOINED)
    assert shown_tags("archive", song) == [(tag.pk, "ünïque")]
    assert all_tags() == {"ünïque": 7}


def test_the_picture_of_the_oldest_row_stays_and_else_the_first_one():
    oldest, second, third = (TagFactory(name=n) for n in ("rain", "Rain", "RAIN"))
    its_own, first = GroupFactory(), GroupFactory()
    for group, tag, picture in (
        (its_own, second, "🌧"), (its_own, oldest, "☔"),
        (first, third, "💧"), (first, second, "🌊"),
    ):
        TagPicture.objects.create(group=group, tag=tag, picture=picture)
    recording(oldest, group=its_own)
    recording(second, group=first)
    go_to(JOINED)
    assert pictures_of(its_own) == [("rain", "☔")]
    assert pictures_of(first) == [("rain", "💧")]


def test_doubled_tags_that_nothing_uses_become_one():
    TagFactory(name="rain", count=4)
    TagFactory(name="rain")
    go_to(JOINED)
    assert all_tags() == {"rain": 1}


def test_an_empty_table_is_no_problem():
    go_to(JOINED)
    assert all_tags() == {}


def test_afterwards_the_database_refuses_a_second_row():
    TagFactory(name="rain")
    go_to(JOINED)
    with pytest.raises(IntegrityError), transaction.atomic():
        TagFactory(name="rain")


def test_the_way_back_removes_only_the_rule():
    TagFactory(name="rain")
    TagFactory(name="Rain")
    go_to(JOINED)
    go_to([("common", "0029_numbers")])
    assert all_tags() == {"rain": 1}
    TagFactory(name="rain")
    assert Tags.objects.count() == 2


def test_every_table_that_points_at_a_tag_is_joined():
    """A new one before this migration would lose its rows."""
    go_to(JOINED)
    state = MigrationExecutor(connection).loader.project_state(JOINED)
    tags = state.apps.get_model("common", "Tags")
    pointing = {
        field.related_model._meta.db_table
        for field in tags._meta.get_fields(include_hidden=True)
        if field.one_to_many
    }
    assert pointing == {
        "archive_mediastore_tags", "annotate_annotation_tags", "common_tagpicture"
    }
