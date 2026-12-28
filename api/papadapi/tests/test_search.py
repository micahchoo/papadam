"""One word finds recordings and notes, whichever field holds it."""

import pytest
from rest_framework.test import APIClient

from papadapi.annotate.models import Annotation
from papadapi.archive.models import MediaStore, SpokenLine
from papadapi.common.models import Tags
from papadapi.conftest import (
    AnnotationFactory,
    GroupFactory,
    MediaStoreFactory,
    TagFactory,
    UserFactory,
)

pytestmark = pytest.mark.django_db


@pytest.fixture
def rain():
    """Three recordings and three notes; two of each are about rain."""
    group = GroupFactory(is_public=True)
    tag = Tags.objects.create(name="rain")
    text = MediaStoreFactory(group=group, name="Rain song", description="")
    tagged = MediaStoreFactory(group=group, name="Song two", description="")
    other = MediaStoreFactory(group=group, name="Sun song", description="")
    tagged.tags.add(tag, Tags.objects.create(name="rainbow"))
    ref = str(other.uuid)
    notes = [
        AnnotationFactory(group=group, media_reference_id=ref, annotation_text=t)
        for t in ("Rain again", "Nothing", "Sun")
    ]
    notes[1].tags.add(tag)
    return {"/api/v1/archive/": [text, tagged], "/api/v1/annotate/": notes[:2]}


@pytest.mark.parametrize("url", ["/api/v1/archive/", "/api/v1/annotate/"])
def test_a_word_finds_text_and_tags_once_each(rain, url):
    found = APIClient().get(url, {"search": "RAIN"}).data["results"]
    assert sorted(r["uuid"] for r in found) == sorted(str(r.uuid) for r in rain[url])


@pytest.mark.parametrize("url", ["/api/v1/archive/", "/api/v1/annotate/"])
@pytest.mark.parametrize("where", ["", "nowhere"])
def test_an_unknown_word_finds_nothing(rain, url, where):
    r = APIClient().get(url, {"search": "snow", "searchWhere": where})
    assert r.data["results"] == []


BOTH = pytest.mark.parametrize("url", ["/api/v1/archive/", "/api/v1/annotate/"])


def ask(url, person=None, **words):
    client = APIClient()
    if person:
        client.force_authenticate(person)
    return client.get(url, words).data


def ids(answer):
    return [r["uuid"] for r in answer["results"]]


def about_water(group, **more):
    """A recording and a note that say water only in tags and spoken lines,
    each of them more than once."""
    tags = [TagFactory(name=f"{name} {group.pk}") for name in ("water", "waterfall")]
    media = MediaStoreFactory(group=group, name="Song", description="", **more)
    note = AnnotationFactory(
        group=group, media_reference_id=str(media.uuid), annotation_text="", **more
    )
    for item in (media, note):
        item.tags.add(*tags)
    for start in range(3):
        SpokenLine.objects.create(
            recording=media, start=start, end=start + 1, text="Water came"
        )
    return {"/api/v1/archive/": str(media.uuid), "/api/v1/annotate/": str(note.uuid)}


@BOTH
@pytest.mark.parametrize("where", ["", "tags", "words"])
def test_many_matches_in_one_thing_count_once(url, where):
    wanted = about_water(GroupFactory(is_public=True))
    answer = ask(url, search="water", searchWhere=where)
    assert ids(answer) == [wanted[url]]
    assert answer["count"] == 1


@BOTH
@pytest.mark.parametrize("where", ["", "tags", "words"])
def test_a_search_finds_what_is_private_only_for_members(url, where):
    member, stranger = UserFactory(), UserFactory()
    closed, open_ = GroupFactory(is_public=False), GroupFactory(is_public=True)
    for group in (closed, open_):
        group.users.add(member)
    hidden = {about_water(closed)[url], about_water(open_, is_public=False)[url]}
    for person in (None, stranger):
        answer = ask(url, person, search="water", searchWhere=where)
        assert (ids(answer), answer["count"]) == ([], 0)
    assert set(ids(ask(url, member, search="water", searchWhere=where))) == hidden


def test_a_word_in_one_tag_and_another_whole_tag_find_the_recording_with_both():
    group = GroupFactory(is_public=True)
    water, river = TagFactory(name="water"), TagFactory(name="river")
    both, one, other = (MediaStoreFactory(group=group, name="Song") for _ in "123")
    both.tags.add(water, river)
    one.tags.add(water)
    other.tags.add(river)
    found = ask("/api/v1/archive/", search="water", tag="River")
    assert ids(found) == [str(both.uuid)]


@BOTH
def test_pages_show_each_thing_once_when_all_came_at_the_same_moment(url):
    group = GroupFactory(is_public=True)
    model = {"/api/v1/archive/": MediaStore, "/api/v1/annotate/": Annotation}[url]
    make = {MediaStore: MediaStoreFactory, Annotation: AnnotationFactory}[model]
    made = [make(group=group) for _ in range(5)]
    model.objects.update(created_at=made[0].created_at)
    # A changed row moves in the table, so the order must be asked for
    made[0].save()
    seen, page = [], ask(url, page_size=2)
    seen += ids(page)
    while page["next"]:
        page = ask(page["next"])
        seen += ids(page)
    assert seen == [str(m.uuid) for m in made]
