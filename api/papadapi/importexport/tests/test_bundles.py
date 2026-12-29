"""Take a collection, a recording or a note out in a file, and bring it back."""

import io
import json
import shutil
import subprocess
import tarfile
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch

import pytest
from django.core.files.base import ContentFile
from django.core.files.storage import default_storage
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import OperationalError, connection, transaction
from django.test.utils import CaptureQueriesContext
from PIL import Image
from rest_framework.test import APIClient

from papadapi.annotate.models import Annotation
from papadapi.archive.models import MediaStore
from papadapi.archive.words import Line, lines_of, set_words
from papadapi.common.models import Group, Question, Tags
from papadapi.conftest import (
    AnnotationFactory,
    GroupFactory,
    MediaStoreFactory,
    TagFactory,
    UserFactory,
)
from papadapi.importexport.bundle import BundleReader
from papadapi.importexport.importing import Importer
from papadapi.importexport.models import IERequest
from papadapi.importexport.tasks import _export_sync, _import_sync

pytestmark = pytest.mark.django_db

SOUND = b"the sound of rain"


@pytest.fixture
def keeper():
    return UserFactory()


@pytest.fixture
def client(keeper):
    client = APIClient()
    client.force_authenticate(keeper)
    return client


@pytest.fixture
def songs(keeper):
    group = GroupFactory(
        name="Songs",
        description="Old ones",
        is_public=True,
        mark={"colour": 2, "shape": "star", "picture": ""},
    )
    group.users.add(keeper, through_defaults={"role": "keeper"})
    return group


@pytest.fixture
def rain(songs):
    """A recording with an answer, a tag, a picture note and a reply to it."""
    village = Question.objects.create(question="Village", question_type="text")
    songs.extra_group_questions.add(village)
    media = MediaStoreFactory(
        group=songs,
        name="Rain",
        is_public=False,
        upload=ContentFile(SOUND, "rain.mp3"),
        extra_group_response=[
            {
                "question_id": village.id,
                "question": "Village",
                "question_type": "text",
                "question_mandatory": False,
                "response": "Hampi",
            }
        ],
    )
    media.tags.add(Tags.objects.create(name="monsoon"))
    set_words(media, [Line(1.5, 3, "It rains & <pours>")])
    note = AnnotationFactory(
        media_reference_id=str(media.uuid),
        group=songs,
        annotation_text="Listen here",
        annotation_type="image",
        media_target="t=1,2&xywh=percent:10,20,5,5",
        names_person=True,
    )
    note.annotation_image = ContentFile(b"picture", "p.png")
    note.save()
    AnnotationFactory(
        media_reference_id=str(media.uuid),
        group=songs,
        annotation_text="I hear it",
        reply_to=note,
    )
    return media


def run_export(client, kind, target):
    with patch("papadapi.importexport.views.enqueue_after") as enqueue:
        r = client.post("/api/v1/export/", {"type": kind, "id": str(target)})
    assert r.status_code == 200, r.data
    _export_sync(enqueue.call_args.args[1])
    request = IERequest.objects.get(request_id=r.data["request_id"])
    assert (request.is_complete, request.is_authorized) == (True, True), request.detail
    with request.requested_file.open("rb") as f:
        return f.read()


def run_import(client, bundle, expect=200, **scope):
    with patch("papadapi.importexport.views.enqueue_after") as enqueue:
        r = client.post(
            "/api/v1/import/",
            {
                "upload": SimpleUploadedFile("b.tar", bundle),
                "ie_metadata": json.dumps(scope),
            },
            format="multipart",
        )
    assert r.status_code == expect, r.data
    if expect != 200:
        enqueue.assert_not_called()
        return None
    with patch("papadapi.importexport.tasks.enqueue_after"):
        _import_sync(enqueue.call_args.args[1])
    return IERequest.objects.get(request_id=r.data["request_id"])


def make_bundle(data, **files):
    out = io.BytesIO()
    with tarfile.open(fileobj=out, mode="w") as tar:
        for name, content in {"data.json": json.dumps(data).encode(), **files}.items():
            info = tarfile.TarInfo(name)
            info.size = len(content)
            tar.addfile(info, io.BytesIO(content))
    return out.getvalue()


def recording(**changes):
    return {
        "name": "n",
        "description": "",
        "tags": "",
        "media_file_name": "a.mp3",
        **changes,
    }


class TestRoundTrip:
    def test_a_collection_comes_back_whole(self, client, keeper, songs, rain):
        bundle = run_export(client, "group", songs.id)
        done = run_import(client, bundle, type="group", name="Songs again")
        assert (done.is_complete, done.is_authorized) == (True, True), done.detail

        group = Group.objects.get(name="Songs again")
        assert (group.description, group.is_public) == ("Old ones", True)
        assert group.mark == songs.mark != {}
        copy = MediaStore.objects.get(group=group)
        assert (copy.name, copy.is_public, copy.created_by) == ("Rain", False, keeper)
        assert [t.name for t in copy.tags.all()] == ["monsoon"]
        assert lines_of(copy) == lines_of(rain) != []
        with copy.upload.open("rb") as f:
            assert f.read() == SOUND
        assert copy.file_extension == "audio/mpeg"

        question = group.extra_group_questions.get()
        assert question not in songs.extra_group_questions.all()
        [answer] = copy.extra_group_response or []
        assert answer["question_id"] == question.id
        assert answer["response"] == "Hampi"

        notes = Annotation.objects.filter(media_reference_id=str(copy.uuid))
        note, reply = notes.order_by("id")
        assert note.annotation_type == "image"
        assert note.media_target == "t=1,2&xywh=percent:10,20,5,5"
        assert (note.names_person, reply.names_person) == (True, False)
        with note.annotation_image.open("rb") as f:
            assert f.read() == b"picture"
        assert reply.reply_to == note
        assert note.uuid not in {a.uuid for a in Annotation.objects.exclude(pk=note.pk)}

    def test_a_cover_comes_back_with_its_small_one(self, client, rain):
        photo = io.BytesIO()
        Image.effect_noise((1200, 900), 80).save(photo, "JPEG")
        rain.cover = ContentFile(photo.getvalue(), "cover.jpg")
        rain.save()
        bundle = run_export(client, "group", rain.group_id)
        run_import(client, bundle, type="group", name="Songs again")
        copy = MediaStore.objects.get(group__name="Songs again")
        assert 0 < copy.cover_small.size < copy.cover.size == rain.cover.size

    def test_a_recording_goes_into_another_collection(self, client, keeper, rain):
        target = GroupFactory()
        target.users.add(keeper)
        bundle = run_export(client, "archive", rain.uuid)
        done = run_import(client, bundle, type="archive", import_into_group=target.id)
        assert done.is_authorized, done.detail
        copy = MediaStore.objects.get(group=target)
        # The target does not ask this question, so the answer keeps no real id
        [answer] = copy.extra_group_response or []
        assert answer["response"] == "Hampi"
        assert answer["question_id"] < 0

    def test_a_note_goes_onto_another_recording(self, client, songs, rain):
        other = MediaStoreFactory(group=songs)
        note = Annotation.objects.get(annotation_text="Listen here")
        bundle = run_export(client, "annotation", note.uuid)
        done = run_import(
            client, bundle, type="annotation", import_for_media=str(other.uuid)
        )
        assert done.is_authorized, done.detail
        copy = Annotation.objects.get(media_reference_id=str(other.uuid))
        assert copy.annotation_text == "Listen here"

    def test_a_deleted_recording_stays_out(self, client, songs, rain):
        MediaStoreFactory(group=songs, name="Gone", is_delete=True)
        bundle = run_export(client, "group", songs.id)
        run_import(client, bundle, type="group", name="Again")
        assert [m.name for m in MediaStore.objects.filter(group__name="Again")] == [
            "Rain"
        ]

    @pytest.mark.skipif(not shutil.which("ffmpeg"), reason="needs ffmpeg")
    def test_a_spoken_note_leaves_as_one_playable_file(
        self, client, songs, rain, tmp_path
    ):
        make = "ffmpeg -v error -f lavfi -i sine=duration=3 -c:a aac -hls_time 1"
        subprocess.run(
            [*make.split(), "-f", "hls", "stream.m3u8"],
            cwd=tmp_path,
            check=True,
        )
        note = AnnotationFactory(
            media_reference_id=str(rain.uuid), group=songs, annotation_type="audio"
        )
        for part in tmp_path.iterdir():
            default_storage.save(
                f"annotate/audio/{note.pk}/{part.name}", ContentFile(part.read_bytes())
            )
        note.annotation_audio.name = f"annotate/audio/{note.pk}/stream.m3u8"
        note.save()
        bundle = run_export(client, "annotation", note.uuid)
        with tarfile.open(fileobj=io.BytesIO(bundle)) as tar:
            (name,) = (n for n in tar.getnames() if n.endswith(".m4a"))
            assert tar.getmember(name).size > 1000


class TestAttacks:
    @pytest.mark.parametrize("path", ["/etc/passwd", "../../../../etc/passwd"])
    def test_a_bundle_cannot_name_a_file_of_the_server(self, client, songs, path):
        data = {"archive": {"x": recording(media_file_name=path)}}
        done = run_import(
            client, make_bundle(data), type="archive", import_into_group=songs.id
        )
        assert (done.is_complete, done.is_authorized) == (True, False)
        assert not MediaStore.objects.exists()

    def test_a_link_inside_the_bundle_is_not_followed(self, client, songs):
        out = io.BytesIO(make_bundle({"archive": {"x": recording()}}))
        with tarfile.open(fileobj=out, mode="a") as tar:
            link = tarfile.TarInfo("a.mp3")
            link.type, link.linkname = tarfile.SYMTYPE, "/etc/passwd"
            tar.addfile(link)
        done = run_import(
            client, out.getvalue(), type="archive", import_into_group=songs.id
        )
        assert not done.is_authorized
        assert not MediaStore.objects.exists()

    def test_a_reply_cannot_attach_to_a_note_outside_the_bundle(self, client, songs):
        secret = AnnotationFactory(group=GroupFactory(is_public=False))
        notes = {"n": {"annotation_text": "hi", "reply_to": secret.pk}}
        data = {"archive": {"x": recording(annotations=notes)}}
        run_import(
            client,
            make_bundle(data, **{"a.mp3": SOUND}),
            type="archive",
            import_into_group=songs.id,
        )
        assert Annotation.objects.get(annotation_text="hi").reply_to is None

    @pytest.mark.parametrize("role", [None, "listener"])
    def test_who_cannot_add_cannot_import(self, client, keeper, rain, role):
        target = GroupFactory(is_public=True)
        if role:
            target.users.add(keeper, through_defaults={"role": role})
        bundle = make_bundle({"archive": {}})
        run_import(client, bundle, 403, type="archive", import_into_group=target.id)
        media = MediaStoreFactory(group=target)
        run_import(
            client, bundle, 403, type="annotation", import_for_media=str(media.uuid)
        )


class TestLinks:
    """A note can point at another recording."""

    @pytest.fixture
    def wind(self, songs, rain):
        wind = MediaStoreFactory(
            group=songs, name="Wind", upload=ContentFile(b"wind", "wind.mp3")
        )
        AnnotationFactory(
            media_reference_id=str(wind.uuid),
            group=songs,
            annotation_text="like the rain",
            annotation_type="media_ref",
            media_ref_uuid=rain.uuid,
        )
        return wind

    @pytest.mark.parametrize("order", [("rain", "wind"), ("wind", "rain")])
    def test_it_holds_when_each_recording_comes_in_its_own_file(
        self, client, keeper, rain, wind, order
    ):
        other = GroupFactory()
        other.users.add(keeper, through_defaults={"role": "contributor"})
        for name in order:
            target = {"rain": rain, "wind": wind}[name].uuid
            bundle = run_export(client, "archive", target)
            run_import(client, bundle, type="archive", import_into_group=other.id)
        link = Annotation.objects.get(group=other, annotation_type="media_ref")
        assert link.media_ref_uuid == other.mediastore_set.get(name="Rain").uuid

    def test_a_recording_without_an_identity_takes_no_link(self, client, songs, wind):
        Annotation.objects.update(media_ref_uuid=None)
        data = {"archive": {"no uuid": recording()}}
        done = run_import(
            client,
            make_bundle(data, **{"a.mp3": SOUND}),
            type="archive",
            import_into_group=songs.id,
        )
        assert done.is_authorized, done.detail
        assert not Annotation.objects.exclude(media_ref_uuid=None).exists()


class TestBadBundles:
    @pytest.mark.parametrize(
        "bundle",
        [
            b"",
            b"not a tar",
            make_bundle([]),
            make_bundle({"archive": 3}),
            make_bundle({"archive": {"x": {}}}),
            make_bundle({"archive": {"annotation": {"n": {"annotation_text": "a"}}}}),
        ],
    )
    def test_it_ends_with_a_reason_and_leaves_nothing(self, client, songs, bundle):
        done = run_import(client, bundle, type="archive", import_into_group=songs.id)
        assert (done.is_complete, done.is_authorized) == (True, False)
        assert done.detail == "bad_file"
        assert not MediaStore.objects.exists()

    def test_a_half_good_bundle_leaves_nothing(self, client, songs):
        data = {
            "group": {
                "group_name": "Half",
                "group_visibility": True,
                "group_description": "",
            },
            "archive": {"x": recording(), "y": recording(media_file_name="b.mp3")},
        }
        done = run_import(client, make_bundle(data, **{"a.mp3": SOUND}), type="group")
        assert done.detail == "bad_file"
        assert not Group.objects.filter(name="Half").exists()

    def test_a_bundle_from_the_old_version_still_opens(self, client, songs):
        notes = {"n": {"annotation_text": "a", "media_target": "t=0,1", "tags": "x,"}}
        data = {"archive": {"x": recording(tags="old,", annotations=notes)}}
        done = run_import(
            client,
            make_bundle(data, **{"a.mp3": SOUND}),
            type="archive",
            import_into_group=songs.id,
        )
        assert done.is_authorized, done.detail
        note = Annotation.objects.get()
        assert (note.annotation_type, note.tags.get().name) == ("text", "x")

    def test_a_note_of_an_unknown_kind_is_refused(self, client, songs):
        notes = {"n": {"annotation_text": "a", "annotation_type": "BOGUS"}}
        data = {"archive": {"x": recording(annotations=notes)}}
        done = run_import(
            client,
            make_bundle(data, **{"a.mp3": SOUND}),
            type="archive",
            import_into_group=songs.id,
        )
        assert done.detail == "bad_file"
        assert not Annotation.objects.exists()


@pytest.mark.parametrize(
    ("scope", "status"),
    [
        ({}, 400),
        ({"type": "everything"}, 400),
        ({"type": "archive"}, 400),
        ({"type": "archive", "import_into_group": "abc"}, 400),
        ({"type": "archive", "import_into_group": 999999}, 404),
        ({"type": "annotation", "import_for_media": "abc"}, 400),
    ],
)
def test_a_senseless_scope_is_refused_at_once(client, scope, status):
    run_import(client, make_bundle({"archive": {}}), status, **scope)


def test_the_newest_request_comes_first(client, songs):
    first = run_import(client, make_bundle([]), type="group")
    second = run_import(client, make_bundle([]), type="group")
    listed = client.get("/api/v1/myierequests/").data["results"]
    assert [r["request_id"] for r in listed] == [
        str(second.request_id),
        str(first.request_id),
    ]


FEW, MANY = 1, 5


def a_collection(keeper, recordings, notes):
    """Each recording and each note has a tag; each note answers the one before."""
    group = GroupFactory()
    group.users.add(keeper, through_defaults={"role": "keeper"})
    for _ in range(recordings):
        media = MediaStoreFactory(group=group, upload=ContentFile(SOUND, "rain.mp3"))
        media.tags.add(TagFactory())
        set_words(media, [Line(1, 2, "It rains")])
        before = None
        for _ in range(notes):
            before = AnnotationFactory(
                media_reference_id=str(media.uuid), group=group, reply_to=before
            )
            before.tags.add(TagFactory())
    return group


def trips_to_export(client, group):
    """Also checks that the notes have their own tags and parents."""
    with CaptureQueriesContext(connection) as asked:
        bundle = run_export(client, "group", group.id)
    archive = BundleReader(io.BytesIO(bundle)).data["archive"]
    for media in MediaStore.objects.filter(group=group):
        row = archive.pop(str(media.uuid))
        assert row["tags"] == media.tags.get().name
        assert row["words"] == lines_of(media)
        assert {
            key: (note["tags"], note["reply_to"])
            for key, note in row["annotations"].items()
        } == {
            str(n.uuid): (n.tags.get().name, n.reply_to and str(n.reply_to.uuid))
            for n in Annotation.objects.filter(media_reference_id=str(media.uuid))
        }
    assert archive == {}
    return len(asked)


def test_more_notes_take_no_more_trips_to_export(client, keeper):
    # The first note already has a tag; from the second on there is a parent
    few = trips_to_export(client, a_collection(keeper, 1, FEW))
    many = trips_to_export(client, a_collection(keeper, 1, MANY))
    assert many == few


def test_a_recording_takes_one_trip_to_export_for_its_notes_only(client, keeper):
    few = trips_to_export(client, a_collection(keeper, FEW, 0))
    many = trips_to_export(client, a_collection(keeper, MANY, 0))
    assert many - few <= MANY - FEW


def tags_of(item):
    return sorted(tag.name for tag in item.tags.all())


def count_of(client, name):
    tags = client.get("/api/v1/tags/").data
    [count] = [tag["count"] for tag in tags if tag["name"] == name]
    return count


class TestTags:
    def bring(self, client, songs, *rows):
        data = {"archive": {str(n): row for n, row in enumerate(rows)}}
        done = run_import(
            client,
            make_bundle(data, **{"a.mp3": SOUND}),
            type="archive",
            import_into_group=songs.id,
        )
        assert done.is_authorized, done.detail

    def test_each_item_gets_its_own_tags_and_each_tag_its_count(self, client, songs):
        MediaStoreFactory(group=songs).tags.add(Tags.objects.create(name="rain"))
        notes = {
            "a": {"annotation_text": "first", "tags": "rain,river"},
            "b": {"annotation_text": "answer", "tags": "", "reply_to": "a"},
        }
        self.bring(
            client,
            songs,
            recording(name="one", tags="Rain, rain ,,song", annotations=notes),
            recording(name="two", tags="song"),
            recording(name="three"),
        )
        got = {m.name: tags_of(m) for m in MediaStore.objects.filter(orig_name="a.mp3")}
        assert got == {"one": ["rain", "song"], "two": ["song"], "three": []}
        first, answer = Annotation.objects.order_by("id")
        assert (tags_of(first), tags_of(answer)) == (["rain", "river"], [])
        assert answer.reply_to == first
        assert {name: count_of(client, name) for name in ("rain", "song", "river")} == {
            "rain": 3,
            "song": 2,
            "river": 1,
        }

    def test_a_note_alone_brings_its_tags_and_they_are_counted(
        self, client, songs, rain
    ):
        note = Annotation.objects.get(annotation_text="Listen here")
        note.tags.add(Tags.objects.get(name="monsoon"))
        bundle = run_export(client, "annotation", note.uuid)
        other = MediaStoreFactory(group=songs)
        run_import(client, bundle, type="annotation", import_for_media=str(other.uuid))
        copy = Annotation.objects.get(media_reference_id=str(other.uuid))
        assert tags_of(copy) == ["monsoon"]
        assert count_of(client, "monsoon") == 3

    def test_a_tag_that_is_too_long_is_cut_and_the_rest_arrives(self, client, songs):
        """As a long name is. One of these letters becomes two when it is small."""
        long, grows = "a" * 99 + " bc", "\u0130" * 100
        self.bring(client, songs, recording(tags=f"{long},{grows},rain"))
        self.bring(client, songs, recording(tags=long, name="again"))
        first, again = MediaStore.objects.order_by("id")
        assert tags_of(again) == ["a" * 99]
        assert {"a" * 99, "rain"} < set(tags_of(first))
        assert len(tags_of(first)) == 3

    def test_tags_take_as_many_trips_for_many_items_as_for_few(self, client, songs):
        def trips(items, tags):
            note = {"annotation_text": "x", "tags": tags}
            row = recording(tags=tags, annotations={"n": note})
            with CaptureQueriesContext(connection) as made:
                self.bring(client, songs, *[row] * items)
            return len(made)

        trips(1, "warm")
        few = trips(2, "a,b") - trips(2, "")
        assert trips(6, "c,d,e,f") - trips(6, "") == few


@pytest.mark.skipif(
    connection.vendor != "postgresql", reason="SQLite does not lock single rows"
)
@pytest.mark.django_db(transaction=True)
class TestOthersCanWork:
    """While an import copies files, which can take hours."""

    @pytest.fixture
    def during(self, keeper, songs):
        """Do something on a second connection in the middle of an import."""

        def run(work):
            row = recording(tags="rain", annotations={"n": {"annotation_text": "x"}})
            last = {**row, "media_file_name": "last.mp3"}
            files = {"a.mp3": SOUND, "last.mp3": SOUND}
            bundle = make_bundle({"archive": {"x": row, "y": last}}, **files)
            result = []

            def elsewhere():
                try:
                    with connection.cursor() as cursor:
                        cursor.execute("SET lock_timeout = '1s'")
                    return work()
                finally:
                    connection.close()

            class Slow(BundleReader):
                def open(self, name):
                    if name == "last.mp3":
                        with ThreadPoolExecutor(1) as pool:
                            result.append(pool.submit(elsewhere).result())
                    return super().open(name)

            with transaction.atomic():
                Importer(Slow(io.BytesIO(bundle)), keeper).recordings_into(songs)
            return result[0]

        return run

    def test_an_upload_with_the_same_tag_does_not_wait(self, client, songs, during):
        def upload():
            sent = {
                "name": "New",
                "group": songs.pk,
                "tags": "rain",
                "upload": SimpleUploadedFile("n.mp3", SOUND, "audio/mpeg"),
            }
            return client.post("/api/v1/archive/", sent, format="multipart")

        Tags.objects.create(name="rain")
        assert during(upload).status_code == 200
        assert count_of(client, "rain") == 3

    def test_joining_tags_does_not_wait(self, client, songs, during):
        tag = Tags.objects.create(name="songs")

        def join():
            url = f"/api/v1/group/{songs.pk}/merge-tags/"
            return client.post(url, {"tags": [tag.pk], "name": "song"})

        assert during(join).status_code == 200

    def test_a_second_import_into_the_collection_waits(self, keeper, songs, during):
        def second():
            empty = BundleReader(io.BytesIO(make_bundle({"archive": {}})))
            with pytest.raises(OperationalError, match="lock timeout"), (
                transaction.atomic()
            ):
                Importer(empty, keeper).recordings_into(songs)
            return True

        assert during(second)
