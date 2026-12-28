"""A recording, a note and the notes of a recording are found without reading the
whole table. In a large archive every page waited for that."""

from uuid import uuid4

import pytest
from django.db import connection

from papadapi.annotate.models import Annotation
from papadapi.archive.models import MediaStore

pytestmark = pytest.mark.django_db


@pytest.fixture
def _index_when_there_is_one():
    # Postgres reads a small table as a whole, also when it has an index
    if connection.vendor == "postgresql":
        with connection.cursor() as cursor:
            cursor.execute("SET LOCAL enable_seqscan = off")


@pytest.mark.usefixtures("_index_when_there_is_one")
@pytest.mark.parametrize(
    "found",
    [
        lambda: MediaStore.objects.filter(uuid=uuid4()),
        lambda: Annotation.objects.filter(uuid=uuid4()),
        lambda: Annotation.objects.filter(media_reference_id=str(uuid4())),
        lambda: Annotation.objects.filter(media_ref_uuid=uuid4()),
    ],
    ids=["recording", "note", "notes of a recording", "notes that point at it"],
)
def test_is_found_through_an_index(found):
    assert "index" in found().explain().lower()
