"""The door in production, with the real Caddy and the real deploy/Caddyfile.

Behind it are the real MinIO, and a second Caddy that plays the other services. It
gives the answers of Django, which come from Django itself. Needs Docker. A test is
skipped when the image that it needs is not here and cannot be fetched.
"""

import secrets
import shutil
import subprocess
import time
import urllib.error
import urllib.request
from pathlib import Path

import boto3
import pytest
import yaml
from botocore.exceptions import BotoCoreError, ClientError
from django.test import Client, override_settings

from papadapi.common.files import file_link
from papadapi.common.storage import PrivateS3Storage

DEPLOY = Path(__file__).parents[3] / "deploy"
COMPOSE = DEPLOY / "docker-compose.yml"
SERVICES = yaml.safe_load(COMPOSE.read_text())["services"] if COMPOSE.exists() else {}
DOOR_IMAGE = SERVICES.get("web", {}).get("image")
STORAGE_IMAGE = SERVICES.get("minio", {}).get("image")
BEHIND = """
{
	admin off
}
:8000 {
	%s
	handle /api/v1/who/ {
		respond "{header.X-Forwarded-For} {header.X-Forwarded-Proto}"
	}
	handle /api/v1/group/ {
		respond "The door says: {header.X-Files-From}"
	}
	handle {
		root * /srv
		file_server
	}
}
"""
STORAGE = "http://minio:9000"
USER, PASSWORD = "papadam", secrets.token_hex(8)
SONG = bytes(range(256)) * 4
NAME = "archive/100% 'our' {song} a+b #1? பாடல்.mp3"

pytestmark = pytest.mark.skipif(
    not SERVICES or not shutil.which("docker"),
    reason="needs the whole repository, and Docker",
)


def docker(*args):
    done = subprocess.run(
        ["docker", *args], capture_output=True, text=True, timeout=120, check=False
    )
    assert done.returncode == 0, done.stderr
    return done.stdout + done.stderr


def needs(image):
    """An image can disappear from its public server; that is no fault of the door."""
    for look in (["image", "inspect"], ["pull", "--quiet"]):
        done = subprocess.run(
            ["docker", *look, image], capture_output=True, text=True, timeout=120,
            check=False,
        )  # fmt: skip
        if done.returncode == 0:
            return
    pytest.skip(f"cannot fetch {image}: {done.stderr.strip()[-200:]}")


def answer_of_django(name, password=PASSWORD, **headers):
    """What the door gets from Django for a file, which may be gone."""
    storage = PrivateS3Storage(
        endpoint_url=STORAGE, bucket_name="papadam",
        access_key=USER, secret_key=password,
    )  # fmt: skip
    # The bucket is not up yet: only for a part does Django need it, for the size
    if "Range" in headers:
        storage.size = lambda _: len(SONG)
    with (
        pytest.MonkeyPatch.context() as change,
        override_settings(FILES_THROUGH_PROXY=True, AWS_S3_ENDPOINT_URL=STORAGE),
    ):
        change.setattr("papadapi.common.files.default_storage", storage)
        return Client().get(
            file_link(name), headers={"X-Files-From": STORAGE, **headers}
        )


def played(place, answer):
    """That answer, as a part of the second Caddy."""
    lines = [f'header {k} "{v}"' for k, v in answer.items() if k != "Content-Length"]
    lines.append(f"respond {answer.status_code}")
    return "\n".join([f"handle /api/v1/files/{place} {{", *lines, "}"])


class Door:
    def __init__(self, name):
        self.name = name
        self.site = "http://" + docker("port", name, "80").split()[0]

    def open(self, path, **headers):
        asked = urllib.request.Request(self.site + path, headers=headers)
        try:
            return urllib.request.urlopen(asked, timeout=10)
        except urllib.error.HTTPError as error:
            return error

    def log_with(self, words):
        """The whole log, as soon as these words are in it."""
        for _ in range(50):
            if words in (said := docker("logs", self.name)):
                return said
            time.sleep(0.1)
        raise AssertionError(f"{words} is not in the log:\n{said}")


def wait_for(ready):
    for _ in range(200):
        try:
            return ready()
        except (OSError, BotoCoreError, ClientError):
            time.sleep(0.1)
    raise AssertionError("It did not start.")


@pytest.fixture(scope="module")
def door(tmp_path_factory):
    needs(DOOR_IMAGE)
    folder = tmp_path_factory.mktemp("door")
    answers = {
        "song": answer_of_django(NAME),
        "part": answer_of_django(NAME, Range="bytes=100-299"),
        "page": answer_of_django("archive/a.html"),
        "gone": answer_of_django("archive/gone.mp3"),
        "refused": answer_of_django(NAME, password="another"),
    }
    parts = [played(place, answer) for place, answer in answers.items()]
    (folder / "Caddyfile").write_text(BEHIND % "\n".join(parts))
    with (folder / "big").open("wb") as big:
        big.truncate(200_000_000)
    name = f"papadam-test-door-{secrets.token_hex(4)}"
    behind = f"{name}-behind"
    docker("network", "create", name)
    try:
        docker(
            "run", "-d", "--name", behind, "--network", name, "--network-alias", "api",
            # Here nothing listens: a service that is down
            "--network-alias", "crdt",
            "-v", f"{folder}/Caddyfile:/etc/caddy/Caddyfile:ro",
            "-v", f"{folder}/big:/srv/api/v1/files/key/big:ro", DOOR_IMAGE,
        )  # fmt: skip
        docker(
            "run", "-d", "--name", name, "--network", name, "-e", "DOMAIN=:80",
            "-p", "127.0.0.1::80",
            "-v", f"{DEPLOY}/Caddyfile:/etc/caddy/Caddyfile:ro", DOOR_IMAGE,
        )  # fmt: skip
        door = Door(name)
        wait_for(lambda: door.open("/api/").close())
        yield door
    finally:
        everything = ["docker", "rm", "-f", "-v", name, behind]
        subprocess.run(everything, capture_output=True, check=False)
        docker("network", "rm", name)


@pytest.fixture(scope="module")
def files(door):
    """The door, with the storage behind it and two files in that."""
    needs(STORAGE_IMAGE)
    storage = f"{door.name}-storage"
    try:
        docker(
            "run", "-d", "--name", storage, "--network", door.name,
            "--network-alias", "minio", "-p", "127.0.0.1::9000",
            "-e", f"MINIO_ROOT_USER={USER}", "-e", f"MINIO_ROOT_PASSWORD={PASSWORD}",
            STORAGE_IMAGE, "server", "/data",
        )  # fmt: skip
        client = boto3.client(
            "s3", aws_access_key_id=USER, aws_secret_access_key=PASSWORD,
            endpoint_url="http://" + docker("port", storage, "9000").split()[0],
            region_name="us-east-1",
        )  # fmt: skip
        wait_for(lambda: client.create_bucket(Bucket="papadam"))
        for file in (NAME, "archive/a.html"):
            # The storage calls every file a page: Django knows better
            client.put_object(
                Bucket="papadam", Key=file, Body=SONG, ContentType="text/html"
            )
        yield door
    finally:
        everything = ["docker", "rm", "-f", "-v", storage]
        subprocess.run(everything, capture_output=True, check=False)


def test_a_download_that_stops_does_not_put_its_link_in_the_log(door):
    key = secrets.token_urlsafe(16)
    with door.open(f"/api/v1/files/key/big?t={key}", Referer=f"{door.site}/{key}") as r:
        assert r.status == 200
        r.read(1000)
    said = door.log_with("api:8000")
    assert key not in said
    assert "/files/" not in said


def test_a_service_that_is_down_does_not_put_a_key_in_the_log(door):
    key = secrets.token_urlsafe(16)
    asked = f"/ws/some-recording?token={key}"
    assert door.open(asked, Referer=f"{door.site}/guest/{key}").status == 502
    said = door.log_with(":1234")
    assert key not in said
    # Enough to find the fault
    assert '"status":502' in next(x for x in said.splitlines() if ":1234" in x)


def test_a_file_comes_from_the_storage_with_what_django_says_about_it(files):
    with files.open("/api/v1/files/song") as r:
        assert (r.status, r.read()) == (200, SONG)
        assert r.headers.get_all("Content-Type") == ["audio/mpeg"]
        assert r.headers.get_all("Content-Length") == [str(len(SONG))]
        assert r.headers.get_all("Accept-Ranges") == ["bytes"]
        assert r.headers.get_all("Cache-Control") == ["private, max-age=3600"]
    with files.open("/api/v1/files/part") as r:
        assert (r.status, r.read()) == (206, SONG[100:300])
        assert r.headers["Content-Range"] == f"bytes 100-299/{len(SONG)}"
    with files.open("/api/v1/files/page") as r:
        assert r.headers.get_all("Content-Type") == ["application/octet-stream"]
        assert r.headers["Content-Disposition"] == "attachment"


@pytest.mark.parametrize("place", ["song", "gone", "refused"])
def test_a_visitor_never_sees_the_key_or_the_storage(files, place):
    # With an Origin, MinIO answers that every site may read the file
    with files.open(f"/api/v1/files/{place}", Origin="https://evil.example.test") as r:
        said = f"{r.headers}{r.read() if place != 'song' else ''}".lower()
    for word in ("x-file", "x-amz", "aws4", "etag", "papadam", "minio", "allow-origin"):
        assert word not in said


def test_what_a_visitor_sends_does_not_reach_the_storage(files):
    own = {
        "Authorization": "Bearer x", "Range": "bytes=0-1", "If-None-Match": "*",
        "X-Amz-Date": "1", "X-Amz-Security-Token": "x",
        "X-File-Path": "/papadam/archive/a.html", "X-File-Range": "bytes=0-1",
    }  # fmt: skip
    with files.open("/api/v1/files/song?versionId=x&prefix=", **own) as r:
        assert (r.status, r.read()) == (200, SONG)


def test_a_file_that_the_storage_does_not_give_is_a_short_answer(files):
    for place, status, words in (("gone", 404, b"Not found."), ("refused", 502, b"")):
        with files.open(f"/api/v1/files/{place}") as r:
            assert (r.status, r.read()) == (status, words)
            # Else the browser would keep the fault for an hour
            assert r.headers["Cache-Control"] is None
    # Enough to find the fault
    files.log_with("The storage refused a file")


def test_only_the_door_can_ask_for_a_key(door):
    with door.open("/api/v1/group/", **{"X-Files-From": STORAGE}) as r:
        assert r.read() == b"The door says: "


@pytest.fixture
def door_that_believes(door):
    """One more door before the same services, with another setting."""
    made = []

    def start(believed):
        name = f"{door.name}-{len(made)}"
        made.append(name)
        docker(
            "run", "-d", "--name", name, "--network", door.name, "-e", "DOMAIN=:80",
            "-e", f"TRUSTED_PROXIES={believed}", "-p", "127.0.0.1::80",
            "-v", f"{DEPLOY}/Caddyfile:/etc/caddy/Caddyfile:ro", DOOR_IMAGE,
        )  # fmt: skip
        other = Door(name)
        wait_for(lambda: other.open("/api/").close())
        return other

    yield start
    if made:
        subprocess.run(
            ["docker", "rm", "-f", "-v", *made], capture_output=True, check=False
        )


def counted(door, says):
    """The address that the limits count, for a visitor who says this."""
    sent = {"X-Forwarded-For": says, "X-Forwarded-Proto": "https"}
    with door.open("/api/v1/who/", **sent) as r:
        return r.read().decode().split()


def test_a_visitor_of_a_village_box_cannot_invent_an_address(door_that_believes):
    # This test, too, comes from a private address, as a phone in the Wi-Fi of the box
    box = door_that_believes("")
    seen = {tuple(counted(box, f"6.6.6.{i}")) for i in range(5)}
    assert len(seen) == 1
    assert not str(seen).count("6.6.6.")


def test_behind_another_web_server_each_visitor_counts_alone(door_that_believes):
    behind = door_that_believes("private_ranges")
    assert counted(behind, "8.8.8.8") == ["8.8.8.8", "https"]
    assert counted(behind, "9.9.9.9") == ["9.9.9.9", "https"]
    # What the visitor wrote stands before what the web server added
    assert counted(behind, "6.6.6.6, 8.8.8.8") == ["8.8.8.8", "https"]
