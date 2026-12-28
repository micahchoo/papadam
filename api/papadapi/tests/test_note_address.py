"""A note belongs to its recording, however the client writes the address."""

from importlib import import_module
from types import SimpleNamespace

import pytest
from django.apps import apps
from django.db import connection
from django.test import Client
from rest_framework.test import APIClient

from papadapi.annotate.models import Annotation
from papadapi.conftest import (
    AnnotationFactory,
    GroupFactory,
    MediaStoreFactory,
    UserFactory,
)

pytestmark = pytest.mark.django_db

A = "/api/v1"
FORMS = {
    "bare": str,
    "uppercase": lambda uuid: str(uuid).upper(),
    "full address": "http://old.site/api/v1/archive/{}/".format,
}


@pytest.fixture
def me():
    return UserFactory()


@pytest.fixture
def keeper(me):
    client = APIClient()
    client.force_authenticate(me)
    return client


@pytest.fixture
def song(me):
    group = GroupFactory(is_public=True)
    group.users.add(me, through_defaults={"role": "keeper"})
    return MediaStoreFactory(group=group, created_by=me)


@pytest.fixture(params=list(FORMS.values()), ids=list(FORMS))
def posted(request, song, keeper):
    r = keeper.post(
        f"{A}/annotate/",
        {"media_reference_id": request.param(song.uuid), "annotation_text": "Rain"},
    )
    assert r.status_code == 201
    return r.data


def test_it_is_shown_under_its_recording(posted, song, keeper):
    assert posted["media_reference_id"] == str(song.uuid)
    shown = keeper.get(f"{A}/annotate/search/{song.uuid}/").data
    assert [n["uuid"] for n in shown] == [posted["uuid"]]


def test_it_can_be_exported(posted, keeper):
    r = keeper.post(f"{A}/export/", {"type": "annotation", "id": posted["uuid"]})
    assert r.status_code == 200


def test_it_closes_and_opens_with_its_recording(posted, song, keeper):
    def seen_by_a_stranger():
        found = APIClient().get(f"{A}/annotate/?group={song.group_id}").data["results"]
        return [n["uuid"] for n in found]

    assert seen_by_a_stranger() == [posted["uuid"]]
    keeper.patch(f"{A}/archive/{song.uuid}/", {"is_public": "false"})
    assert seen_by_a_stranger() == []
    keeper.patch(f"{A}/archive/{song.uuid}/", {"is_public": "true"})
    assert seen_by_a_stranger() == [posted["uuid"]]


def test_it_goes_to_the_bin_and_comes_back_with_its_recording(posted, song, keeper):
    def opens():
        return keeper.get(f"{A}/annotate/{posted['uuid']}/").status_code

    keeper.delete(f"{A}/archive/{song.uuid}/")
    assert opens() == 404
    keeper.post(f"{A}/archive/{song.uuid}/restore/")
    assert opens() == 200


def old_note(song, address):
    """As it was stored before: save() now writes the bare uuid."""
    note = AnnotationFactory(media_reference_id=str(song.uuid), group=song.group)
    Annotation.objects.filter(pk=note.pk).update(media_reference_id=address)
    return note


def run_the_migration():
    migration = import_module("papadapi.annotate.migrations.0026_bare_uuid")
    # Not a real editor: on SQLite that one refuses to start inside a test
    editor = SimpleNamespace(connection=connection)
    migration.shorten(apps, editor)
    migration.follow(apps, editor)


@pytest.mark.parametrize("form", FORMS.values(), ids=list(FORMS))
def test_an_old_note_comes_back_under_its_recording(form, song, keeper):
    note = old_note(song, form(song.uuid))
    other = MediaStoreFactory()
    two = old_note(song, f"http://old.site/{song.uuid}/?next={other.uuid}")
    before = Annotation.objects.filter(pk=note.pk).values().get()
    run_the_migration()
    shown = keeper.get(f"{A}/annotate/search/{song.uuid}/").data
    assert {n["uuid"] for n in shown} == {str(note.uuid), str(two.uuid)}
    # Nothing else of the note changes, not even its time
    after = Annotation.objects.filter(pk=note.pk).values().get()
    assert after == {**before, "media_reference_id": str(song.uuid)}


@pytest.mark.parametrize(
    "junk", ["", "http://old.site/gone/", "0123456789abcdef" * 2, "é" * 500]
)
def test_an_old_note_without_a_uuid_is_left_alone(junk, song):
    note = old_note(song, junk)
    run_the_migration()
    note.refresh_from_db()
    assert note.media_reference_id == junk


def by_admin(action, item):
    client = Client()
    client.force_login(UserFactory(is_staff=True, is_superuser=True))
    r = client.post(
        f"/nimda/{item._meta.app_label}/{item._meta.model_name}/",
        {"action": action, "_selected_action": [item.pk]},
    )
    assert r.status_code == 302


def change(client, song, **fields):
    assert client.patch(f"{A}/archive/{song.uuid}/", fields).status_code == 200


# How a recording goes out of sight, and how it comes back
HIDDEN = {
    "closed": (
        lambda client, song: change(client, song, is_public="false"),
        lambda client, song: change(client, song, is_public="true"),
    ),
    "in the bin": (
        lambda client, song: client.delete(f"{A}/archive/{song.uuid}/"),
        lambda client, song: client.post(f"{A}/archive/{song.uuid}/restore/"),
    ),
    "withheld": (
        lambda _, song: by_admin("admin_withhold_media", song),
        lambda _, song: by_admin("admin_unblock_media", song),
    ),
}


def seen_by_a_visitor(song):
    found = APIClient().get(f"{A}/annotate/?group={song.group_id}").data["results"]
    return {n["uuid"] for n in found}


@pytest.mark.parametrize("form", list(FORMS.values()), ids=list(FORMS))
@pytest.mark.parametrize("state", list(HIDDEN.values()), ids=list(HIDDEN))
def test_an_old_note_follows_a_recording_that_was_hidden_before(
    state, form, song, keeper
):
    hide, show = state
    removed, withheld = (old_note(song, form(song.uuid)) for _ in range(2))
    keeper.delete(f"{A}/annotate/{removed.uuid}/")
    by_admin("admin_withhold_annotation", withheld)
    hide(keeper, song)
    # The recording went out of sight and the old note did not
    note = old_note(song, form(song.uuid))
    Annotation.objects.filter(pk=note.pk).update(is_public=True)
    kept = Annotation.objects.filter(pk__in=[removed.pk, withheld.pk])
    before = list(kept.order_by("pk").values_list("is_delete", "delete_at"))
    assert all(is_delete for is_delete, _ in before)
    assert seen_by_a_visitor(song) == {str(note.uuid)}

    run_the_migration()
    assert seen_by_a_visitor(song) == set()
    assert list(kept.order_by("pk").values_list("is_delete", "delete_at")) == before

    show(keeper, song)
    assert seen_by_a_visitor(song) == {str(note.uuid)}


@pytest.mark.parametrize("form", list(FORMS.values()), ids=list(FORMS))
def test_an_old_note_on_an_open_recording_stays_as_it_is(form, song):
    note, private = (old_note(song, form(song.uuid)) for _ in range(2))
    Annotation.objects.filter(pk=private.pk).update(is_public=False)
    run_the_migration()
    assert seen_by_a_visitor(song) == {str(note.uuid)}


@pytest.mark.parametrize("form", list(FORMS.values()), ids=list(FORMS))
def test_a_removed_note_that_comes_back_alone_stays_out_of_sight(form, song, keeper):
    removed, withheld = (old_note(song, form(song.uuid)) for _ in range(2))
    keeper.delete(f"{A}/annotate/{removed.uuid}/")
    by_admin("admin_withhold_annotation", withheld)
    change(keeper, song, is_public="false")
    both = Annotation.objects.filter(pk__in=[removed.pk, withheld.pk])
    # The old search did not find them, so they kept their public mark
    both.update(is_public=True, media_reference_id=form(song.uuid))
    marks = ("is_delete", "delete_at", "is_instance_admin_withheld")
    before = list(both.order_by("pk").values_list(*marks))

    run_the_migration()
    assert list(both.order_by("pk").values_list(*marks)) == before

    r = keeper.post(f"{A}/annotate/{removed.uuid}/restore/")
    assert r.status_code == 200
    by_admin("admin_unblock_annotation", withheld)
    assert not both.filter(is_delete=True).exists()
    assert seen_by_a_visitor(song) == set()
    change(keeper, song, is_public="true")
    assert seen_by_a_visitor(song) == {str(removed.uuid), str(withheld.uuid)}
