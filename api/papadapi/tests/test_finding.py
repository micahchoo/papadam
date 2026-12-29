"""Find a word that somebody said, see similar recordings, add one from a link."""

import http.server
import threading
from functools import partial

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.utils import timezone
from rest_framework.test import APIClient

from papadapi.archive import from_link
from papadapi.archive.models import MediaStore
from papadapi.archive.words import index_stored
from papadapi.common.models import Membership
from papadapi.conftest import GroupFactory, MediaStoreFactory, TagFactory, UserFactory

pytestmark = pytest.mark.django_db
ARCHIVE = "/api/v1/archive/"

VTT = """WEBVTT

NOTE made by a machine

1
00:01.000 --> 00:04.500 align:start
<v Asha>The <i>river</i> came
at night

01:00:02.000 --> 01:00:05.000
మేము &amp; the goats ran
"""
SRT = "1\r\n00:00:01,000 --> 00:00:04,500\r\nThe river came\r\nat night\r\n"


def client_for(person=None):
    client = APIClient()
    if person:
        client.force_authenticate(person)
    return client


@pytest.fixture
def group():
    return GroupFactory(is_public=True)


@pytest.fixture
def keeper(group):
    person = UserFactory()
    group.users.add(person, through_defaults={"role": Membership.Role.KEEPER})
    return person


@pytest.fixture
def flood(group, keeper):
    return MediaStoreFactory(group=group, created_by=keeper, name="Flood")


def words(media, person, **sent):
    kind = "multipart" if "file" in sent else "json"
    url = f"{ARCHIVE}{media.uuid}/words/"
    return client_for(person).put(url, sent, format=kind)


def upload(content):
    raw = content if isinstance(content, bytes) else content.encode()
    return SimpleUploadedFile("w.vtt", raw)


def found(word, person=None):
    r = client_for(person).get(ARCHIVE, {"search": word})
    return [(x["name"], [s["start"] for s in x["said"]]) for x in r.data["results"]]


LINES = [
    {"start": 0.1, "end": 2, "text": "We came"},
    {"start": 3602.123, "end": 3604.5, "text": "The river rose"},
    {"start": 9, "end": 11, "text": "we ran"},
]


# ── Words ─────────────────────────────────────────────────────────────────────


def test_a_word_of_a_file_is_found_at_its_second(flood, keeper):
    r = words(flood, keeper, file=upload(VTT))
    assert r.data == [
        {"start": 1.0, "end": 4.5, "text": "The river came at night"},
        {"start": 3602.0, "end": 3605.0, "text": "మేము & the goats ran"},
    ]
    assert found("RIVER") == [("Flood", [1.0])]
    assert found("మేము") == [("Flood", [3602.0])]
    assert found("Flood") == [("Flood", [])]
    assert found("camel") == []


def test_srt_is_read_as_well(flood, keeper):
    r = words(flood, keeper, file=upload(SRT))
    assert r.data == [{"start": 1.0, "end": 4.5, "text": "The river came at night"}]


@pytest.mark.parametrize("content", ["", "a letter", b"\xff\xfe\x00\x01", "WEBVTT\n"])
def test_a_file_without_words_changes_nothing(flood, keeper, content):
    words(flood, keeper, file=upload(VTT))
    assert words(flood, keeper, file=upload(content or " ")).status_code == 400
    assert found("river")


def test_what_a_person_types_comes_back_the_same_from_the_stored_file(flood, keeper):
    typed = [
        {"start": 5, "end": 8.25, "text": "a --> b <i>not a tag</i> &amp;"},
        {"start": 0, "end": 2, "text": "first"},
    ]
    r = words(flood, keeper, lines=typed)
    assert r.data == [typed[1], typed[0]]
    flood.refresh_from_db()
    index_stored(flood)
    stored = client_for().get(f"{ARCHIVE}{flood.uuid}/words/").data
    assert stored == [typed[1], typed[0]]


def change_line(media, person, was, line):
    url = f"{ARCHIVE}{media.uuid}/words/"
    return client_for(person).patch(url, {"was": was, "line": line}, format="json")


def test_two_people_correct_different_lines_and_both_corrections_stay(flood, keeper):
    came, ran, rose = words(flood, keeper, lines=LINES).data
    change_line(flood, keeper, came, {**came, "text": "Asha came"})
    # This page still shows the lines of before
    change_line(flood, keeper, ran, None)
    now = change_line(flood, keeper, None, {"start": 6, "end": 8, "text": "night"})
    assert [n["text"] for n in now.data] == ["Asha came", "night", rose["text"]]
    assert found("asha") == [("Flood", [0.1])]


def test_a_line_that_somebody_else_changed_is_not_overwritten(flood, keeper):
    came, *_ = words(flood, keeper, lines=LINES).data
    first = change_line(flood, keeper, came, {**came, "text": "Asha came"}).data
    late = {**came, "text": "Ravi came"}
    for was, line in ((came, late), (came, None), (None, late)):
        assert change_line(flood, keeper, was, line).status_code == 409
    url = f"{ARCHIVE}{flood.uuid}/words/"
    assert client_for().get(url).data == first
    again = change_line(flood, keeper, first[0], late)
    assert again.data == [late, *first[1:]]


def test_only_a_whole_line_is_taken_and_only_from_who_may_change_it(flood, keeper):
    came, *_ = words(flood, keeper, lines=LINES).data
    for bad in ({"start": 3}, "words", {**came, "end": -1}, []):
        assert change_line(flood, keeper, came, bad).status_code == 400
        assert change_line(flood, keeper, bad, came).status_code == 400
    assert change_line(flood, UserFactory(), came, None).status_code == 403
    assert change_line(flood, None, came, None).status_code == 401


def test_no_lines_take_the_words_away(flood, keeper):
    words(flood, keeper, file=upload(VTT))
    assert words(flood, keeper, lines=[]).data == []
    assert found("river") == []
    flood.refresh_from_db()
    assert flood.transcript_name == ""


@pytest.mark.parametrize(
    "line",
    [
        {"start": 3, "end": 2, "text": "x"},
        {"start": -1, "end": 2, "text": "x"},
        {"start": 0, "end": True, "text": "x"},
        {"start": 0, "end": 2, "text": "  "},
        {"start": 0, "end": 2},
        "words",
    ],
)
def test_a_senseless_line_is_refused(flood, keeper, line):
    assert words(flood, keeper, lines=[line]).status_code == 400


def test_the_words_of_a_closed_recording_stay_closed(flood, keeper):
    words(flood, keeper, file=upload(VTT))
    MediaStore.objects.filter(pk=flood.pk).update(is_public=False)
    stranger = UserFactory()
    assert found("river", stranger) == found("river") == []
    assert client_for(stranger).get(f"{ARCHIVE}{flood.uuid}/words/").status_code == 404
    assert found("river", keeper)


def test_only_who_may_change_the_recording_writes_its_words(flood, group):
    listener = UserFactory()
    group.users.add(listener, through_defaults={"role": Membership.Role.LISTENER})
    assert words(flood, listener, lines=[]).status_code == 403
    assert words(flood, None, lines=[]).status_code in (401, 403)


def test_a_copy_can_be_searched_too(flood, keeper):
    words(flood, keeper, file=upload(VTT))
    other = GroupFactory(is_public=True)
    other.users.add(keeper, through_defaults={"role": Membership.Role.KEEPER})
    r = client_for(keeper).put(
        f"{ARCHIVE}copy/{flood.uuid}/",
        {"from_group": flood.group.pk, "to_group": other.pk},
        format="json",
    )
    assert r.status_code == 200, r.data
    assert len(found("river")) == 2


# ── Similar ───────────────────────────────────────────────────────────────────


def similar(media, person=None):
    r = client_for(person).get(f"{ARCHIVE}{media.uuid}/similar/")
    return [x["name"] for x in r.data]


def test_the_same_speaker_comes_before_the_same_tag_and_year(group):
    rain, song = TagFactory(name="rain"), TagFactory(name="song")

    def make(name, *tags, **fields):
        media = MediaStoreFactory(group=group, name=name, **fields)
        media.tags.set(tags)
        return media

    one = make("one", rain, song, speaker="Asha", happened="1974-05")
    make("a year", happened="1974")
    make("two tags", rain, song)
    make("one tag", rain)
    make("speaker", speaker="asha")
    make("nothing", TagFactory(name="cow"), speaker="Ravi", happened="1975")
    make("closed", rain, song, speaker="Asha", is_public=False)
    assert similar(one) == ["speaker", "two tags", "one tag", "a year"]


def test_a_recording_without_tags_still_finds_its_speaker_and_year(group):
    one = MediaStoreFactory(group=group, speaker="Asha", happened="1974-05")
    MediaStoreFactory(group=group, name="a year", happened="1974")
    MediaStoreFactory(group=group, name="speaker", speaker="asha")
    MediaStoreFactory(group=group, name="nothing", speaker="Ravi", happened="1975")
    assert similar(one) == ["speaker", "a year"]


def test_recordings_of_the_same_moment_keep_one_order(group):
    one = MediaStoreFactory(group=group, speaker="Asha")
    for name in ("first", "second", "third"):
        MediaStoreFactory(group=group, name=name, speaker="Asha")
    MediaStore.objects.update(created_at=timezone.now())
    assert similar(one) == ["third", "second", "first"]


def test_a_bare_recording_is_similar_to_nothing(group):
    bare = MediaStoreFactory(group=group, speaker="", happened="")
    MediaStoreFactory(group=group, speaker="", happened="")
    assert similar(bare) == []


# ── From a link ───────────────────────────────────────────────────────────────


@pytest.fixture
def jobs(monkeypatch):
    queued = []
    monkeypatch.setattr(from_link, "enqueue", lambda *job: queued.append(job) or "job")
    monkeypatch.setattr(from_link, "start_conversion", lambda media: None)
    return queued


@pytest.fixture
def site(tmp_path, monkeypatch):
    """A server on this computer, that counts as a public one"""
    (tmp_path / "old song.mp3").write_bytes(b"ID3 a song")
    (tmp_path / "page.html").write_text("<p>a page</p>")
    (tmp_path / "x.svg").write_text("<svg/>")

    class Server(http.server.SimpleHTTPRequestHandler):
        def do_GET(self):
            if self.path.startswith("/go?"):
                self.send_response(302)
                self.send_header("Location", self.path[4:])
                self.end_headers()
            else:
                super().do_GET()

        def log_message(self, *args):
            pass

    server = http.server.ThreadingHTTPServer(
        ("127.0.0.1", 0), partial(Server, directory=tmp_path)
    )
    threading.Thread(target=server.serve_forever, daemon=True).start()
    port = server.server_address[1]
    real = from_link.public_number

    def number(host, wanted):
        return "127.0.0.1" if host == "songs.example" else real(host, wanted)

    monkeypatch.setattr(from_link, "public_number", number)
    monkeypatch.setattr(from_link, "_PORTS", {port})
    yield f"http://songs.example:{port}"
    server.shutdown()


def ask(group, person, url, **more):
    return client_for(person).post(
        "/api/v1/from-link/", {"url": url, "group": group.pk, **more}
    )


def test_a_file_from_a_link_becomes_a_recording(group, keeper, jobs, site):
    r = ask(group, keeper, f"{site}/go?/old%20song.mp3")
    assert r.status_code == 202, r.data
    [(_, *job)] = jobs
    from_link.fetch_link(*job)
    media = MediaStore.objects.get(uuid=r.data["uuid"])
    assert (media.name, media.file_extension) == ("old song", "audio/mpeg")
    assert media.upload.read() == b"ID3 a song"
    assert media.created_by == keeper
    assert site in media.description


@pytest.mark.parametrize(
    ("path", "code"),
    [
        ("/page.html", "no_recording"),
        ("/x.svg", "no_recording"),
        ("/nothing.mp3", "unreachable"),
        ("/go?http://127.0.0.1/a.mp3", "not_public"),
        ("/go?file:///etc/passwd", "no_address"),
    ],
)
def test_the_person_hears_at_once_why_it_cannot_be(
    group, keeper, jobs, site, path, code
):
    r = ask(group, keeper, site + path)
    assert (r.status_code, r.data["code"]) == (422, code)
    assert jobs == []


@pytest.mark.parametrize(
    "url",
    [
        "http://127.0.0.1:8000/a.mp3",
        "http://localhost/a.mp3",
        "http://10.0.0.5/a.mp3",
        "http://192.168.1.1/a.mp3",
        "http://169.254.169.254/latest/a.mp3",
        "http://[::1]/a.mp3",
        "http://[::ffff:127.0.0.1]/a.mp3",
        "http://0.0.0.0/a.mp3",
        "http://2130706433/a.mp3",
        "http://me:secret@93.184.216.34/a.mp3",
        "http://93.184.216.34:6379/a.mp3",
    ],
)
def test_an_address_inside_is_never_opened(group, keeper, jobs, monkeypatch, url):
    def never(*args, **more):
        raise AssertionError("it connected")

    monkeypatch.setattr(from_link.socket, "create_connection", never)
    assert ask(group, keeper, url).data == {"code": "not_public"}


def test_a_file_that_is_too_large_leaves_nothing(
    group, keeper, jobs, site, monkeypatch
):
    ask(group, keeper, f"{site}/old%20song.mp3", name="Big")
    monkeypatch.setattr(from_link, "LARGEST", 5)
    with pytest.raises(from_link.LinkError):
        from_link.fetch_link(*jobs[0][1:])
    assert not MediaStore.objects.exists()


def test_who_may_not_add_cannot_add_from_a_link(group, keeper, jobs, site):
    url = f"{site}/old%20song.mp3"
    assert ask(group, UserFactory(), url).status_code == 403
    ask(group, keeper, url)
    Membership.objects.filter(user=keeper).delete()
    with pytest.raises(from_link.LinkError):
        from_link.fetch_link(*jobs[0][1:])
