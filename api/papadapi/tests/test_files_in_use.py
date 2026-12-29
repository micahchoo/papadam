"""An old file is erased only when no row of any model uses it any more."""

import uuid

import pytest
from django.core.files.base import ContentFile
from django.core.files.storage import default_storage
from django.db import connection, models
from django.test.utils import CaptureQueriesContext

from papadapi.archive.models import MediaStore
from papadapi.common.bin import erase_at_once, file_holders

pytestmark = pytest.mark.django_db

# From the models themselves, so that a new model or a new field is tried too
EVERY_FIELD = [(m, f) for m in file_holders() for f in m.file_fields()]
in_every_field = pytest.mark.parametrize(
    ("model", "field"), EVERY_FIELD, ids=[f"{m.__name__}.{f}" for m, f in EVERY_FIELD]
)


def row(model, **values):
    """A stored row of any model, with the rows that it cannot be without."""
    for f in model._meta.concrete_fields:
        if f.name in values or f.primary_key or f.null:
            continue
        if f.is_relation:
            values[f.name] = row(f.related_model)
        elif f.unique:
            values[f.name] = uuid.uuid4() if f.name == "uuid" else uuid.uuid4().hex
        elif not f.has_default() and isinstance(f, models.PositiveIntegerField):
            values[f.name] = 1
    # Not save(): it makes other files out of some
    return model._base_manager.bulk_create([model(**values)])[0]


@pytest.fixture
def erase(django_capture_on_commit_callbacks):
    def _erase(name):
        with django_capture_on_commit_callbacks(execute=True):
            erase_at_once(name)

    return _erase


def store(name):
    return default_storage.save(name, ContentFile(b"x"))


@in_every_field
def test_a_file_stays_while_a_row_uses_it(erase, model, field):
    name = store("shared/voice.m4a")
    user = row(model, **{field: name})
    erase(name)
    assert default_storage.exists(name)

    model._base_manager.filter(pk=user.pk).update(**{field: ""})
    erase(name)
    assert not default_storage.exists(name)


@in_every_field
def test_a_stream_stays_while_a_row_uses_its_playlist(erase, model, field):
    folder = f"stream/{uuid.uuid4()}/"
    playlist, part = store(f"{folder}main.m3u8"), store(f"{folder}0.ts")
    user = row(model, **{field: playlist})
    erase(folder)
    assert default_storage.exists(part)

    model._base_manager.filter(pk=user.pk).update(**{field: ""})
    erase(folder)
    assert not default_storage.exists(part)


@pytest.mark.parametrize(
    "model",
    [m for m in file_holders() if any(f.name == "is_delete" for f in m._meta.fields)],
    ids=lambda m: m.__name__,
)
def test_a_deleted_row_still_needs_its_file(erase, model):
    """It can come back, also when an administrator took it away."""
    name = store("shared/deleted.m4a")
    row(model, is_delete=True, **{model.file_fields()[0]: name})
    erase(name)
    assert default_storage.exists(name)


def test_a_name_that_only_looks_alike_keeps_nothing(erase):
    name = store("shared/a.m4a")
    row(MediaStore, upload=f"{name}.old", cover=f"x/{name}")
    erase(name)
    assert not default_storage.exists(name)


def test_a_model_without_files_keeps_nothing(erase, monkeypatch):
    model = EVERY_FIELD[-1][0]
    row(model)
    monkeypatch.setattr(model, "file_fields", list)
    name = store("shared/free.m4a")
    erase(name)
    assert not default_storage.exists(name)


def test_a_file_that_nobody_uses_takes_no_more_trips(erase):
    """A person waits for this, and most old files have no other user."""
    model, field = EVERY_FIELD[0]
    used, free = store("shared/used.m4a"), store("shared/free.m4a")
    row(model, **{field: used})
    with CaptureQueriesContext(connection) as at_the_first_look:
        erase(used)
    with CaptureQueriesContext(connection) as nowhere:
        erase(free)
    assert not default_storage.exists(free)
    assert len(nowhere) == len(at_the_first_look)
