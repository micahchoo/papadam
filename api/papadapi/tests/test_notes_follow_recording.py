"""A note is seen only by who can open its recording, also in lists and sums."""

import ast
from datetime import timedelta
from importlib import import_module
from pathlib import Path

import pytest
from django.apps import apps
from django.test import Client
from django.utils import timezone
from rest_framework.test import APIClient

import papadapi
from papadapi.annotate.models import Annotation
from papadapi.common.bin import erase_due
from papadapi.common.models import NumbersLink
from papadapi.conftest import (
    AnnotationFactory,
    GroupFactory,
    MediaStoreFactory,
    TagFactory,
    UserFactory,
)

pytestmark = pytest.mark.django_db

A = "/api/v1"
WORD = "murmuration"


def client_for(person=None):
    client = APIClient()
    if person:
        client.force_authenticate(person)
    return client


@pytest.fixture
def keeper():
    return UserFactory()


@pytest.fixture
def song(keeper):
    group = GroupFactory(is_public=True)
    group.users.add(keeper, through_defaults={"role": "keeper"})
    return MediaStoreFactory(group=group, created_by=keeper)


# An old note holds the full address of its recording
@pytest.fixture(params=["{}", "http://old.site/api/v1/archive/{}/"])
def note(request, song):
    note = AnnotationFactory(
        media_reference_id=request.param.format(song.uuid),
        annotation_text=WORD,
        annotation_type="media_ref",
        media_ref_uuid=MediaStoreFactory(group=song.group).uuid,
        group=song.group,
        created_by=UserFactory(),
    )
    note.tags.add(TagFactory(name=WORD))
    return note


def by_admin(action, *items, page=""):
    """What an administrator does on the pages for administrators."""
    client = Client()
    client.force_login(UserFactory(is_staff=True, is_superuser=True))
    meta = items[0]._meta
    r = client.post(
        f"/nimda/{meta.app_label}/{meta.model_name}/{page}",
        {"action": action, "_selected_action": [item.pk for item in items]},
    )
    assert r.status_code == 302


def withhold(song, keeper):
    by_admin("admin_withhold_media", song)


def make_private(song, keeper):
    client = client_for(keeper)
    r = client.patch(f"{A}/archive/{song.uuid}/", {"is_public": "false"})
    assert r.status_code == 200


def open_later(song, keeper):
    day = timezone.localdate() + timedelta(days=9)
    client = client_for(keeper)
    r = client.patch(f"{A}/archive/{song.uuid}/", {"opens_on": day.isoformat()})
    assert r.status_code == 200


def put_in_bin(song, keeper):
    r = client_for(keeper).delete(f"{A}/archive/{song.uuid}/")
    assert r.status_code == 204


def places_that_show(note, client):
    """The lists where this person meets the note, and the sums that count it."""
    group = note.group_id
    lists = {
        "all notes": "annotate/",
        "of a collection": f"annotate/?group={group}",
        "search": f"annotate/?search={WORD}",
        "tag suggestions": "tags/",
        "tag graph": f"group/taggraph/{group}/",
        "links to a recording": f"media-relation/media-refs/{note.media_ref_uuid}/",
        "answers": f"media-relation/replies/{note.uuid}/",
        "news": "news/",
    }
    found = {
        name
        for name, path in lists.items()
        if WORD in client.get(f"{A}/{path}").content.decode()
    }
    if client.get(f"{A}/groupannotationstats/{group}/").data:
        found.add("statistics")
    return found


def can_open(note, client):
    return client.get(f"{A}/annotate/{note.uuid}/").status_code == 200


@pytest.mark.parametrize("hide", [withhold, make_private, open_later, put_in_bin])
def test_no_list_shows_a_note_that_does_not_open(note, song, keeper, hide):
    AnnotationFactory(
        media_reference_id=str(song.uuid),
        group=song.group,
        annotation_text=WORD,
        reply_to=note,
    )
    people = [client_for(), client_for(UserFactory()), client_for(keeper)]
    for client in people:
        assert can_open(note, client)
        assert len(places_that_show(note, client)) >= 8
    hide(song, keeper)
    for client in people:
        if can_open(note, client):
            assert places_that_show(note, client)
        else:
            assert places_that_show(note, client) == set()


def test_a_filter_on_the_page_of_the_administrator_changes_nothing(note, song):
    by_admin("admin_withhold_media", song, page="?is_delete__exact=0")
    assert places_that_show(note, client_for()) == set()
    page = "?is_instance_admin_withheld__exact=1"
    by_admin("admin_unblock_media", song, page=page)
    assert can_open(note, client_for())
    assert places_that_show(note, client_for())


def test_the_numbers_for_a_helper_do_not_count_it(note, song):
    link = NumbersLink.objects.create()
    withhold(song, None)
    assert client_for().get(f"{A}/numbers/{link.token}/").data["notes"] == 0


def test_the_notes_come_back_with_the_recording_but_not_those_removed_before(
    note, song
):
    def another(**more):
        return AnnotationFactory(
            media_reference_id=str(song.uuid), group=song.group, **more
        )

    withheld, binned = another(), another(created_by=song.created_by)
    by_admin("admin_withhold_annotation", withheld)
    client_for(song.created_by).delete(f"{A}/annotate/{binned.uuid}/")
    long_ago = another(is_delete=True)
    withhold(song, None)
    erase_due(timezone.now() + timedelta(days=999))
    by_admin("admin_unblock_media", song)
    shown = client_for().get(f"{A}/annotate/?group={song.group_id}").data["results"]
    assert [n["uuid"] for n in shown] == [str(note.uuid)]
    assert Annotation.objects.filter(pk=long_ago.pk, is_delete=True).exists()


def test_a_note_that_is_unblocked_waits_for_its_recording(note, song):
    by_admin("admin_withhold_annotation", note)
    withhold(song, None)
    by_admin("admin_unblock_annotation", note)
    assert places_that_show(note, client_for()) == set()
    by_admin("admin_unblock_media", song)
    assert can_open(note, client_for())
    assert places_that_show(note, client_for())


def test_a_note_that_is_unblocked_leaves_the_bin_with_its_recording(note, song):
    by_admin("admin_withhold_annotation", note)
    put_in_bin(song, song.created_by)
    by_admin("admin_unblock_annotation", note)
    assert places_that_show(note, client_for()) == set()
    client_for(song.created_by).post(f"{A}/archive/{song.uuid}/restore/")
    assert can_open(note, client_for())


def test_what_was_withheld_before_this_rule_is_put_right(note, song):
    other = MediaStoreFactory()
    kept = AnnotationFactory(
        media_reference_id=str(other.uuid), group=other.group
    )
    type(song).objects.filter(pk=song.pk).update(
        is_delete=True, is_instance_admin_withheld=True
    )
    heal = import_module("papadapi.annotate.migrations.0024_notes_of_withheld")
    heal.hide(apps, None)
    assert places_that_show(note, client_for()) == set()
    assert can_open(kept, client_for())
    by_admin("admin_unblock_media", song)
    assert can_open(note, client_for())


def bin_of(song, keeper):
    path = f"{A}/media-relation/bin/{song.group_id}/"
    found = client_for(keeper).get(path).data
    return {str(item["uuid"]) for kind in found.values() for item in kind}


def restore(kind, item, keeper):
    return client_for(keeper).post(f"{A}/{kind}/{item.uuid}/restore/").status_code


def test_only_an_administrator_brings_back_a_recording_withheld_in_the_bin(
    note, song, keeper
):
    put_in_bin(song, keeper)
    withhold(song, keeper)
    assert restore("archive", song, keeper) == 404
    assert restore("annotate", note, keeper) in (403, 404)
    assert bin_of(song, keeper) == set()
    # Nor does time erase what an administrator may still need
    erase_due(timezone.now() + timedelta(days=999))
    by_admin("admin_unblock_media", song)
    assert client_for().get(f"{A}/archive/{song.uuid}/").status_code == 200
    assert can_open(note, client_for())


def test_only_an_administrator_brings_back_a_note_withheld_in_the_bin(
    note, song, keeper
):
    client_for(keeper).delete(f"{A}/annotate/{note.uuid}/")
    by_admin("admin_withhold_annotation", note)
    assert restore("annotate", note, keeper) == 404
    assert bin_of(song, keeper) == set()
    erase_due(timezone.now() + timedelta(days=999))
    by_admin("admin_unblock_annotation", note)
    assert can_open(note, client_for())


@pytest.mark.parametrize("hide", [put_in_bin, withhold])
def test_a_note_withheld_after_its_recording_does_not_come_back_with_it(
    note, song, keeper, hide
):
    hide(song, keeper)
    by_admin("admin_withhold_annotation", note)
    if hide is put_in_bin:
        assert restore("archive", song, keeper) == 200
    else:
        by_admin("admin_unblock_media", song)
    assert client_for().get(f"{A}/archive/{song.uuid}/").status_code == 200
    assert not can_open(note, client_for())


def test_a_filter_on_the_page_does_not_leave_a_withheld_note_in_sight(note):
    page = "?is_instance_admin_withheld__exact=0"
    by_admin("admin_withhold_annotation", note, page=page)
    assert not can_open(note, client_for())


def test_what_was_withheld_in_the_bin_before_this_rule_is_put_right(
    note, song, keeper
):
    alone = AnnotationFactory(
        media_reference_id=str(song.uuid), group=song.group, created_by=keeper
    )
    put_in_bin(song, keeper)
    for item in (song, alone):
        type(item).objects.filter(pk=item.pk).update(is_instance_admin_withheld=True)
    heal = import_module("papadapi.annotate.migrations.0025_withheld_in_the_bin")
    heal.keep(apps, None)
    assert restore("archive", song, keeper) == 404
    erase_due(timezone.now() + timedelta(days=999))
    by_admin("admin_unblock_media", song)
    assert can_open(note, client_for())
    assert not can_open(alone, client_for())


# Each of these files takes the notes along by itself
_MAY_UPDATE = {"annotate/admin.py", "annotate/signals.py", "archive/admin.py"}


def test_no_other_code_hides_or_shows_with_update():
    """update() sends no signal, so the notes of a recording would stay in the lists.

    Use put_in_bin(), take_from_bin() or save(). Migrations and tests are free.
    """
    root = Path(papadapi.__file__).parent
    found = {
        file.relative_to(root).as_posix()
        for file in root.rglob("*.py")
        if not {"migrations", "tests", "test"} & set(file.relative_to(root).parts)
        for call in ast.walk(ast.parse(file.read_text()))
        if isinstance(call, ast.Call)
        and getattr(call.func, "attr", "") == "update"
        and {"is_delete", "is_public"} & {word.arg for word in call.keywords}
    }
    assert found == _MAY_UPDATE
