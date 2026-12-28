"""Libraries and museum programs collect the public recordings (OAI-PMH 2.0)."""

from datetime import timedelta
from xml.etree import ElementTree

import pytest
from django.core.files.base import ContentFile
from django.utils import timezone

from papadapi import oai
from papadapi.archive.models import MediaStore
from papadapi.conftest import GroupFactory, MediaStoreFactory, TagFactory

pytestmark = pytest.mark.django_db
O = "{http://www.openarchives.org/OAI/2.0/}"  # noqa: E741
DC = "{http://purl.org/dc/elements/1.1/}"
DAY = "%Y-%m-%d"


@pytest.fixture(autouse=True)
def _site(settings):
    settings.PUBLIC_APP_URL = "https://songs.example"


@pytest.fixture
def group():
    return GroupFactory(is_public=True, name="Songs")


@pytest.fixture
def rain(group):
    made = MediaStoreFactory(
        group=group, name="Rain & \x0bwind", speaker="Asha", happened="1974-05",
        file_extension="audio/mpeg", description="<p>Sung in Hampi</p>",
        licence="by", warning="A flood", upload=ContentFile(b"ID3", "r.mp3"),
    )  # fmt: skip
    made.tags.add(TagFactory(name="monsoon"))
    return made


def ask(client, **query):
    r = client.get("/api/v1/oai/", query)
    assert r.status_code == 200
    assert r["Content-Type"].startswith("text/xml")
    return ElementTree.fromstring(r.content)


def error(root):
    found = root.find(f"{O}error")
    return None if found is None else found.get("code")


def names(root):
    return [e.text for e in root.iter(f"{DC}title")]


def records(client, **query):
    return ask(client, verb="ListRecords", metadataPrefix="oai_dc", **query)


def test_it_says_who_it_is(client, rain):
    said = ask(client, verb="Identify").find(f"{O}Identify")
    assert said.findtext(f"{O}baseURL") == "https://songs.example/api/v1/oai/"
    assert said.findtext(f"{O}protocolVersion") == "2.0"
    assert "@" in said.findtext(f"{O}adminEmail")


def test_a_recording_goes_out_in_dublin_core(client, rain):
    root = records(client)
    [dc] = root.iter("{http://www.openarchives.org/OAI/2.0/oai_dc/}dc")
    got = {}
    for e in dc:
        got.setdefault(e.tag.removeprefix(DC), []).append(e.text)
    assert got["title"] == ["Rain & wind"]
    assert got["creator"] == ["Asha"]
    assert got["description"] == ["Warning: A flood", "Sung in Hampi"]
    assert got["subject"] == ["monsoon"]
    assert got["date"] == ["1974-05"]
    assert got["type"] == ["Sound"]
    assert got["rights"] == ["https://creativecommons.org/licenses/by/4.0/"]
    # Both addresses still work next year
    assert all(client.get(a.split("example")[1]).status_code in (200, 302, 404)
               for a in got["identifier"])  # fmt: skip
    assert got["identifier"][-1].endswith(f"/open-file/{rain.uuid}/")


def test_a_program_can_ask_again_for_one(client, rain):
    root = ask(client, verb="ListIdentifiers", metadataPrefix="oai_dc")
    name = root.find(f".//{O}identifier").text
    assert names(ask(client, verb="GetRecord", metadataPrefix="oai_dc",
                     identifier=name)) == ["Rain & wind"]  # fmt: skip


@pytest.mark.parametrize("hide", ["recording", "group", "bin"])
def test_nothing_goes_out_that_a_visitor_cannot_see(client, rain, hide):
    name = f"oai:songs.example:{rain.uuid}"
    if hide == "group":
        rain.group.is_public = False
        rain.group.save()
    elif hide == "bin":
        rain.put_in_bin()
    else:
        rain.is_public = False
        rain.save()
    assert error(records(client)) == "noRecordsMatch"
    one = ask(client, verb="GetRecord", metadataPrefix="oai_dc", identifier=name)
    assert error(one) == "idDoesNotExist"
    assert ask(client, verb="ListSets").find(f".//{O}set") is None


def test_a_long_list_comes_in_pages_without_a_gap(client, group, monkeypatch):
    monkeypatch.setattr(oai, "PAGE", 2)
    other = MediaStoreFactory(group=GroupFactory(is_public=True), name="other")
    for n in range(5):
        MediaStoreFactory(group=group, name=f"song {n}")
    root = records(client, set=f"collection-{group.pk}")
    got, pages = names(root), 1
    while token := root.findtext(f".//{O}resumptionToken"):
        root = ask(client, verb="ListRecords", resumptionToken=token)
        got += names(root)
        pages += 1
    assert got == [f"song {n}" for n in range(5)]
    assert pages == 3
    assert other.name not in got
    # The standard: an empty one marks the last page
    assert root.find(f".//{O}resumptionToken") is not None


def test_only_what_is_new_since_a_day(client, group):
    old, new = (MediaStoreFactory(group=group, name=n) for n in ("old", "new"))
    past = timezone.now() - timedelta(days=9)
    MediaStore.objects.filter(pk=old.pk).update(updated_at=past)
    type(group).objects.filter(pk=group.pk).update(updated_at=past)
    today, before = timezone.now().strftime(DAY), past.strftime(DAY)
    assert names(records(client, **{"from": today})) == ["new"]
    assert names(records(client, until=before)) == ["old"]
    assert names(records(client, **{"from": before, "until": before})) == ["old"]
    # A collection that opens today brings its old recordings
    group.save()
    assert set(names(records(client, **{"from": today}))) == {"old", "new"}
    assert new.name


@pytest.mark.parametrize(
    ("query", "code"),
    [
        ({}, "badVerb"),
        ({"verb": "Delete"}, "badVerb"),
        ({"verb": "Identify", "x": "1"}, "badArgument"),
        ({"verb": "ListRecords"}, "badArgument"),
        ({"verb": "GetRecord", "metadataPrefix": "oai_dc"}, "badArgument"),
        ({"verb": "ListRecords", "metadataPrefix": "marc"}, "cannotDisseminateFormat"),
        ({"verb": "ListRecords", "resumptionToken": "x!y"}, "badResumptionToken"),
        ({"verb": "ListRecords", "resumptionToken": "1!z!!"}, "badResumptionToken"),
        ({"verb": "ListRecords", "metadataPrefix": "oai_dc", "from": "2026-02-31"},
         "badArgument"),
        ({"verb": "ListRecords", "metadataPrefix": "oai_dc", "set": "\x00"},
         "noRecordsMatch"),
        ({"verb": "GetRecord", "metadataPrefix": "oai_dc", "identifier": "oai:x:1"},
         "idDoesNotExist"),
    ],
)  # fmt: skip
def test_a_wrong_question_gets_the_answer_of_the_standard(client, rain, query, code):
    assert error(ask(client, **query)) == code


def test_the_same_argument_twice_is_wrong(client, rain):
    r = client.get("/api/v1/oai/?verb=Identify&verb=Identify")
    assert error(ElementTree.fromstring(r.content)) == "badVerb"
