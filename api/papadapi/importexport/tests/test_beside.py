"""Words, recipes and promises go along when a collection is taken out."""

import io
from datetime import date
from types import SimpleNamespace

import pytest
from django.core.files.base import ContentFile
from django.utils import timezone
from PIL import Image
from rest_framework.test import APIClient

from papadapi.common.models import Group
from papadapi.conftest import GroupFactory, UserFactory
from papadapi.importexport.tests.test_bundles import (
    make_bundle,
    run_export,
    run_import,
)
from papadapi.importexport.tests.test_folders import record, table, take_out
from papadapi.things.models import Thing, ToDo

pytestmark = pytest.mark.django_db
NAME = "7a0f3a52-6f2c-4d7e-9f51-3f6a53a5f0aa"


def photo():
    out = io.BytesIO()
    Image.new("RGB", (8, 8), "red").save(out, "JPEG")
    return ContentFile(out.getvalue(), "p.jpg")


@pytest.fixture
def full():
    """A collection with a recording, a recipe about it, and a promise in it."""
    keeper = UserFactory()
    group = GroupFactory(name="Songs", is_public=True)
    group.users.add(keeper, through_defaults={"role": "keeper"})
    rain = record(group, "Rain")
    recipe = Thing.objects.create(
        group=group, kind="recipe", name="Ragi mudde", text="ragi", is_public=False,
        picture=photo(), voice=ContentFile(b"voice", "v.m4a"),
    )  # fmt: skip
    recipe.links.create(recording=rain)
    recipe.steps.create(order=0, text="Boil water", picture=photo())
    recipe.steps.create(order=1, text="Stir", voice=ContentFile(b"stir", "s.m4a"))
    ToDo.objects.create(
        group=group, kind="promise", text="Repair the pump", who="Ravi",
        due=date(2027, 1, 5), recording=rain, at=12.5,
        done_at=timezone.now(), done_text="New rope", done_picture=photo(),
    )  # fmt: skip
    Thing.objects.create(group=group, kind="word", name="Binned", is_delete=True)
    client = APIClient()
    client.force_authenticate(keeper)
    return SimpleNamespace(group=group, keeper=keeper, client=client, rain=rain)


def test_a_new_collection_has_all_of_it(full):
    bundle = run_export(full.client, "group", full.group.pk)
    run_import(full.client, bundle, type="group")
    made = Group.objects.exclude(pk=full.group.pk).get()
    [recipe] = Thing.objects.filter(group=made)
    assert (recipe.name, recipe.kind, recipe.is_public) == (
        "Ragi mudde", "recipe", False,
    )  # fmt: skip
    assert recipe.picture
    assert recipe.voice.read() == b"voice"
    first, second = recipe.steps.all()
    assert (first.text, second.text) == ("Boil water", "Stir")
    assert first.picture
    assert second.voice.read() == b"stir"
    # It leads to the new copy of the recording, not to the old one
    [told] = recipe.recordings.all()
    assert (told.name, told.group) == ("Rain", made)
    [promise] = ToDo.objects.filter(group=made)
    assert (promise.who, promise.due, promise.at) == ("Ravi", date(2027, 1, 5), 12.5)
    assert promise.recording == told
    assert promise.done_at
    assert promise.done_picture


def test_the_stick_brings_each_only_once_and_nothing_that_was_erased(full):
    bundle = run_export(full.client, "group", full.group.pk)
    Thing.objects.get(name="Ragi mudde").delete()
    ToDo.objects.get().put_in_bin()
    job = run_import(full.client, bundle, type="auto")
    assert job.is_authorized, job.detail
    assert job.ie_metadata["new_beside"] == 0
    assert not Thing.objects.filter(name="Ragi mudde").exists()
    assert ToDo.objects.get().is_delete


def test_the_folders_have_tables_of_them(full):
    files = take_out(full.keeper, id=full.group.pk)
    [recipe] = table(files, "things.csv")
    assert (recipe["Name"], recipe["Recordings"]) == ("Ragi mudde", "Rain")
    assert "2. Stir" in recipe["Steps"]
    assert len(recipe["Files"].split("; ")) == 4
    assert all(name in files for name in recipe["Files"].split("; "))
    [promise] = table(files, "to do.csv")
    assert (promise["Who"], promise["Until"]) == ("Ravi", "2027-01-05")
    assert promise["What was done"] == "New rope"


def bring(client, **more):
    data = {"group": {"group_name": "Made"}, "archive": {}, **more}
    files = {"evil.html": b"<script>", "no.jpg": b"no photo"}
    return run_import(client, make_bundle(data, **files), type="group")


def test_strange_values_become_harmless(full):
    thing = {
        "kind": "bomb", "name": "x" * 999, "voice": "evil.html", "picture": "no.jpg",
        "recordings": ["nonsense", None, str(full.rain.uuid)], "steps": ["a", {}],
    }  # fmt: skip
    to_do = {"kind": 1, "due": "2027-02-31", "at": -5, "done_at": "yes", "recording": 3}
    job = bring(full.client, things={NAME: thing, "no id": {}}, to_do={NAME: to_do})
    assert job.is_authorized, job.detail
    made = Thing.objects.get(group__name="Made")
    assert (made.kind, len(made.name), made.is_public) == ("object", 200, False)
    assert not made.voice
    assert not made.picture
    # A recording of another collection is not tied to it
    assert not made.recordings.exists()
    item = ToDo.objects.get(group__name="Made")
    assert (item.due, item.at, item.done_at, item.recording) == (None,) * 4


@pytest.mark.parametrize("wrong", [[], "x", {NAME: "x"}])
def test_a_broken_bundle_makes_nothing(full, wrong):
    if wrong == []:
        wrong = [1]
    assert not bring(full.client, things=wrong).is_authorized
    assert not Group.objects.filter(name="Made").exists()
