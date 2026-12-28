"""What other websites and apps get: a player, a podcast, a guided exhibit."""

import re
import subprocess
from fnmatch import fnmatchcase
from pathlib import Path
from xml.etree import ElementTree

import pytest
from django.core.files.base import ContentFile
from django.core.files.storage import default_storage
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import get_resolver
from rest_framework.test import APIClient

from papadapi.common.models import Membership
from papadapi.conftest import (
    AnnotationFactory,
    GroupFactory,
    MediaStoreFactory,
    UserFactory,
)
from papadapi.exhibit.models import Exhibit, ExhibitBlock

pytestmark = pytest.mark.django_db
SITE = "https://songs.example"


@pytest.fixture(autouse=True)
def _site(settings):
    settings.PUBLIC_APP_URL = SITE


@pytest.fixture
def group():
    return GroupFactory(is_public=True, name="Songs", description="<p>Of Hampi</p>")


@pytest.fixture
def rain(group):
    return MediaStoreFactory(
        group=group, name="Rain <b>", speaker="Asha", file_extension="audio/mpeg",
        upload=ContentFile(b"ID3 rain", "rain.mp3"), description="<p>A song</p>",
        orig_size=8,
    )  # fmt: skip


def note(media, **more):
    return AnnotationFactory(
        media_reference_id=str(media.uuid), group=media.group, **more
    )


# ── The player for another website ────────────────────────────────────────────


def embed(client, media):
    return client.get(f"/api/v1/embed/{media.uuid}/")


def test_another_site_can_show_a_recording_with_its_notes(client, rain):
    note(rain, annotation_text="Late", media_target="t=75.5,80")
    note(rain, annotation_text="<script>x</script>Early", media_target="t=5,8")
    r = embed(client, rain)
    page = r.content.decode()
    assert "X-Frame-Options" not in r
    assert "Rain &lt;b&gt;" in page
    assert "<script>x" not in page
    assert page.index("Early") < page.index("Late")
    assert 'data-at="75">▶ 1:15<' in page
    assert 'data-at="5">▶ 0:05<' in page
    assert f"{SITE}/groups/{rain.group.pk}/media/{rain.uuid}" in page


def test_no_other_page_can_be_framed(client):
    assert client.get("/api/v1/group/")["X-Frame-Options"] == "DENY"


@pytest.mark.parametrize("hide", ["recording", "group", "bin"])
def test_only_what_every_visitor_sees_goes_out(client, rain, hide):
    spoken = note(rain, annotation_type="audio")
    spoken.annotation_audio = ContentFile(b"voice", "v.m4a")
    spoken.save()
    addresses = [
        f"/api/v1/embed/{rain.uuid}/",
        f"/api/v1/embed/note/{spoken.uuid}/",
        f"/api/v1/open-file/{rain.uuid}/",
    ]
    assert [client.get(a).status_code for a in addresses] == [200, 200, 302]
    if hide == "group":
        rain.group.is_public = False
        rain.group.save()
    elif hide == "bin":
        rain.put_in_bin()
    else:
        rain.is_public = False
        rain.save()
    assert [client.get(a).status_code for a in addresses] == [404, 404, 404]


def test_the_warning_before_a_hard_story_goes_along(client, rain):
    rain.warning = "A death"
    rain.save()
    page = embed(client, rain).content.decode()
    assert page.index("A death") < page.index("<audio")


@pytest.mark.parametrize("target", ["", "t=nan,3", "t=,", "words", "t=-4,2"])
def test_a_note_without_a_moment_has_no_button(client, rain, target):
    note(rain, annotation_text="Whole", media_target=target)
    page = embed(client, rain).content.decode()
    assert "Whole" in page
    assert "data-at=" not in page


# ── Podcast ───────────────────────────────────────────────────────────────────


def feed(client, group):
    return client.get(f"/api/v1/group/{group.pk}/podcast.xml")


def test_a_public_collection_is_a_podcast(client, group, rain):
    MediaStoreFactory(group=group, name="closed", is_public=False)
    MediaStoreFactory(group=group, name="photo", file_extension="image/png")
    channel = ElementTree.fromstring(feed(client, group).content).find("channel")
    assert channel.findtext("title") == "Songs"
    assert channel.findtext("description") == "Of Hampi"
    [item] = channel.findall("item")
    assert item.findtext("title") == "Rain <b>"
    assert item.findtext("guid") == str(rain.uuid)
    file = item.find("enclosure").attrib
    assert (file["type"], file["length"]) == ("audio/mpeg", "8")
    # The address in the feed lives for ever, the one behind it does not
    sent = client.get(file["url"].removeprefix(SITE))
    assert sent.status_code == 302
    assert sent["Location"] == rain.upload.url


def test_a_letter_that_xml_forbids_does_not_break_the_feed(client, group, rain):
    rain.name = "Rain \x0b\x1f song"
    rain.save()
    item = ElementTree.fromstring(feed(client, group).content).find("channel/item")
    assert item.findtext("title") == "Rain  song"


def test_a_closed_collection_is_no_podcast(client, group):
    group.is_public = False
    group.save()
    assert feed(client, group).status_code == 404


# ── The voice of a guide ──────────────────────────────────────────────────────


@pytest.fixture
def exhibit(group, rain):
    author = UserFactory()
    group.users.add(author, through_defaults={"role": Membership.Role.CONTRIBUTOR})
    made = Exhibit.objects.create(title="Monsoon", group=group, created_by=author)
    ExhibitBlock.objects.create(exhibit=made, media_uuid=rain.uuid)
    return made


@pytest.fixture
def voice(tmp_path):
    path = tmp_path / "v.webm"
    tone = ["-f", "lavfi", "-i", "sine=duration=2", "-c:a", "libopus"]
    subprocess.run(["ffmpeg", "-v", "error", *tone, str(path)], check=True, timeout=30)
    return lambda: SimpleUploadedFile("v.webm", path.read_bytes(), "video/webm")


def as_person(person):
    client = APIClient()
    client.force_authenticate(person)
    return client


def test_a_guide_speaks_for_the_whole_and_for_each_step(client, exhibit, voice):
    author = as_person(exhibit.created_by)
    base = f"/api/v1/exhibit/{exhibit.uuid}/"
    step = exhibit.blocks.get()
    assert author.post(f"{base}story/", {"story": voice()}).status_code == 200
    r = author.post(f"{base}blocks/{step.pk}/story/", {"story": voice()})
    assert r.data["story"]
    seen = client.get(base).json()
    assert seen["story"]
    assert seen["blocks"][0]["story"] == r.data["story"]
    assert author.delete(f"{base}story/").data["story"] == ""


def test_the_old_voice_is_erased(exhibit, voice, django_capture_on_commit_callbacks):
    author = as_person(exhibit.created_by)
    url = f"/api/v1/exhibit/{exhibit.uuid}/story/"
    author.post(url, {"story": voice()})
    exhibit.refresh_from_db()
    first = exhibit.story.name
    with django_capture_on_commit_callbacks(execute=True):
        author.post(url, {"story": voice()})
    exhibit.refresh_from_db()
    assert not default_storage.exists(first)
    second = exhibit.story.name
    assert default_storage.exists(second)
    with django_capture_on_commit_callbacks(execute=True):
        exhibit.delete()
    assert not default_storage.exists(second)


def test_others_cannot_speak_in_an_exhibit(exhibit, voice):
    url = f"/api/v1/exhibit/{exhibit.uuid}/story/"
    assert as_person(UserFactory()).post(url, {"story": voice()}).status_code == 403
    letter = SimpleUploadedFile("a.txt", b"words", "audio/mpeg")
    author = as_person(exhibit.created_by)
    assert author.post(url, {"story": letter}).status_code == 400
    assert author.post(url).status_code == 400


def test_the_words_below_a_step_can_be_changed(exhibit):
    step = exhibit.blocks.get()
    url = f"/api/v1/exhibit/{exhibit.uuid}/blocks/{step.pk}/"
    r = as_person(exhibit.created_by).patch(url, {"caption": "Listen"}, format="json")
    assert r.data["caption"] == "Listen"
    assert as_person(UserFactory()).patch(url, {"caption": "x"}).status_code == 403


# ── The door in production ────────────────────────────────────────────────────


def test_the_door_sends_every_server_address_to_the_server():
    """Else it works here and gives a page in production, as the card login did."""
    door = Path(__file__).parents[3] / "deploy" / "Caddyfile"
    if not door.exists():
        pytest.skip("only the server is here")
    line = re.search(r"@api path (.+)", door.read_text())
    ways = line[1].split()

    def addresses(patterns, before=""):
        for p in patterns:
            here = before + str(p.pattern).lstrip("^")
            if hasattr(p, "url_patterns"):
                yield from addresses(p.url_patterns, here)
            elif "format>" not in here:  # nobody asks for /users.json
                yield "/" + here

    # Lists of addresses for developers, and pages that the app replaced
    unused = ("/", "/auth/", "/api-auth*")
    lost = [
        a
        for a in addresses(get_resolver().url_patterns)
        if not any(fnmatchcase(a, way) for way in (*ways, *unused))
    ]
    assert lost == []


def test_a_visitor_cannot_choose_the_address_that_the_limits_count():
    """Found with a real Caddy: "X-Forwarded-For: <anything>" gave a new limit."""
    door = (Path(__file__).parents[3] / "deploy" / "Caddyfile").read_text()
    assert "trusted_proxies_strict" in door
    api = door[door.index("reverse_proxy api:8000") :]
    assert api.split("}")[0].count("header_up X-Forwarded-For {client_ip") == 1
