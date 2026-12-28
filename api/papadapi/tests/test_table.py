"""Names, dates and tags of many recordings from one table."""

import csv
import io

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from rest_framework.test import APIClient

from papadapi.common.models import Membership
from papadapi.common.serializers import TagsSerializer
from papadapi.conftest import GroupFactory, MediaStoreFactory, TagFactory, UserFactory

pytestmark = pytest.mark.django_db

ROLES = Membership.Role


@pytest.fixture
def group():
    return GroupFactory()


@pytest.fixture
def join(group):
    def _join(role=ROLES.KEEPER):
        person = UserFactory()
        group.users.add(person, through_defaults={"role": role})
        client = APIClient()
        client.force_authenticate(person)
        client.person = person
        return client

    return _join


@pytest.fixture
def song(group):
    song = MediaStoreFactory(
        group=group, name="REC_001", orig_name="REC_001.mp3", description="<p>Old</p>"
    )
    song.tags.add(TagFactory(name="rain"))
    return song


def send(client, group, table, store=True):
    data = table if isinstance(table, bytes) else table.encode()
    form = {"file": SimpleUploadedFile("t.csv", data), "store": store}
    return client.post(f"/api/v1/group/{group.pk}/table/", form)


def tags(media):
    return {t["name"] for t in TagsSerializer(media.tags, many=True).data}


def test_the_table_comes_back_filled_in(group, join, song):
    keeper = join()
    got = keeper.get(f"/api/v1/group/{group.pk}/table/")
    [row] = csv.DictReader(io.StringIO(got.content.decode("utf-8-sig")))
    assert (row["File"], row["Description"], row["Tags"]) == (
        "REC_001.mp3", "Old", "rain",
    )  # fmt: skip
    assert send(keeper, group, got.content.decode()).data["changed"] == []

    row |= {"Name": "बारिश", "When it was": "1974", "Tags": "Rain, song"}
    out = io.StringIO()
    table = csv.DictWriter(out, row)
    table.writeheader()
    table.writerow(row)
    seen = send(keeper, group, out.getvalue(), store=False).data
    [change] = seen["changed"]
    assert {c["what"] for c in change["changes"]} == {"Name", "When it was", "Tags"}
    song.refresh_from_db()
    assert song.name == "REC_001", "a look must not store anything"

    assert send(keeper, group, out.getvalue()).data["stored"] is True
    song.refresh_from_db()
    assert (song.name, song.happened) == ("बारिश", "1974")
    assert song.description == "<p>Old</p>", "what did not change stays as it was"
    assert tags(song) == {"rain", "song"}


@pytest.mark.parametrize(
    "table",
    [
        "file name;Title;Date\nREC_001.mp3;Rain;12-05-1974\n",
        "File\tName\tWhen\nREC_001.mp3\tRain\t5/12/1974\n".replace("5/12", "12/5"),
        "File,Name,When it was\r\nREC_001.mp3,Rain,1974-05-12\r\n\r\n",
        "File,Name,When it was\nREC_001.mp3,Rain,05/13/1974\n".replace("13", "12")
        .replace("05/12", "12/05"),
    ],
)
@pytest.mark.parametrize("coding", ["utf-8", "utf-8-sig", "utf-16", "cp1252"])
def test_reads_what_table_programs_write(group, join, song, table, coding):
    r = send(join(), group, table.encode(coding))
    assert r.data["problems"] == []
    song.refresh_from_db()
    assert (song.name, song.happened) == ("Rain", "1974-05-12")
    assert tags(song) == {"rain"}, "no column and an empty cell change nothing"


@pytest.mark.parametrize(
    ("row", "problem"),
    [
        ("Nobody.mp3,x,,", "not_found"),
        ("Twin.mp3,x,,", "double"),
        ("REC_001.mp3,x,next year,", "bad_date"),
        ("REC_001.mp3,x,May-74,", "bad_date"),
        ("REC_001.mp3," + "x" * 301 + ",,", "too_long"),
        ("REC_001.mp3,x,," + "t" * 101, "too_long"),
    ],
)
def test_a_wrong_row_is_named_and_the_others_are_stored(
    group, join, song, row, problem
):
    for _ in range(2):
        MediaStoreFactory(group=group, orig_name="Twin.mp3", name="twin")
    good = MediaStoreFactory(group=group, orig_name="good.mp3")
    table = f"File,Name,Date,Tags\n{row}\ngood.mp3,Good,,\ngood.mp3,Again,,\n"
    r = send(join(), group, table)
    assert [(p["row"], p["problem"]) for p in r.data["problems"]] == [
        (2, problem),
        (4, "twice"),
    ]
    song.refresh_from_db()
    good.refresh_from_db()
    assert (song.name, good.name) == ("REC_001", "Good")


def test_each_person_changes_only_what_they_may(group, join, song):
    helper = join(ROLES.CONTRIBUTOR)
    mine = MediaStoreFactory(
        group=group, orig_name="mine.mp3", created_by=helper.person
    )
    elsewhere = MediaStoreFactory(orig_name="else.mp3")
    table = (
        "Recording,File,Name\n"
        f"{song.uuid},,Taken\n{mine.uuid},,Mine\n{elsewhere.uuid},,Stolen\n"
    )
    r = send(helper, group, table)
    assert [p["problem"] for p in r.data["problems"]] == ["not_yours", "not_found"]
    for media, name in ((song, "REC_001"), (mine, "Mine"), (elsewhere, elsewhere.name)):
        media.refresh_from_db()
        assert media.name == name
    listener = join(ROLES.LISTENER)
    assert send(listener, group, table).status_code == 403
    assert listener.get(f"/api/v1/group/{group.pk}/table/").status_code == 403


@pytest.mark.parametrize("junk", ["", "hello", "a,b\n1,2\n", "\x00\x01\x02"])
def test_what_is_no_table_is_refused(group, join, junk):
    r = send(join(), group, junk or " ")
    assert (r.status_code, str(r.data["file"])) == (400, "not_a_table")


def test_a_formula_does_not_run_and_comes_back_as_it_was(group, join, song):
    song.name = "=HYPERLINK(1)"
    song.save()
    keeper = join()
    got = keeper.get(f"/api/v1/group/{group.pk}/table/").content.decode()
    assert "'=HYPERLINK" in got
    assert send(keeper, group, got).data["changed"] == []
