"""The backfill gives old annotations the collection of their media."""

import importlib

import pytest
from django.apps import apps

from papadapi.annotate.models import Annotation
from papadapi.conftest import AnnotationFactory, GroupFactory, MediaStoreFactory

fill_group = importlib.import_module(
    "papadapi.annotate.migrations.0015_fill_annotation_group"
).fill_group

pytestmark = pytest.mark.django_db


@pytest.mark.parametrize("form", ["{}", "http://host/api/v1/archive/{}/"])
@pytest.mark.parametrize("stored", ["nothing", "the wrong collection"])
def test_annotation_takes_the_collection_of_its_media(form: str, stored: str) -> None:
    media = MediaStoreFactory()
    old = None if stored == "nothing" else GroupFactory()
    note = AnnotationFactory(group=old)
    # update(), because save() fills in the bare uuid and the collection
    Annotation.objects.filter(pk=note.pk).update(
        media_reference_id=form.format(media.uuid), group=old
    )
    fill_group(apps, None)
    note.refresh_from_db()
    assert note.group == media.group


@pytest.mark.parametrize(
    "reference", ["", "not a media", "00000000-0000-0000-0000-000000000000"]
)
def test_annotation_of_an_unknown_media_is_left_alone(reference: str) -> None:
    group = GroupFactory()
    note = AnnotationFactory(media_reference_id=reference, group=group)
    fill_group(apps, None)
    note.refresh_from_db()
    assert note.group == group
