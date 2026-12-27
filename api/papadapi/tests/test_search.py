"""One word finds recordings and notes, whichever field holds it."""

import pytest
from rest_framework.test import APIClient

from papadapi.common.models import Tags
from papadapi.conftest import AnnotationFactory, GroupFactory, MediaStoreFactory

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
