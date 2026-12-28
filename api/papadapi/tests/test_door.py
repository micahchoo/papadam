"""The door in production, with the real Caddy and the real deploy/Caddyfile.

A second Caddy plays the services behind it. Needs Docker, as the checks on GitHub
and each computer that runs papadam have.
"""

import secrets
import shutil
import subprocess
import time
import urllib.error
import urllib.request
from pathlib import Path

import pytest
import yaml

DEPLOY = Path(__file__).parents[3] / "deploy"
BEHIND = """
{
	admin off
}
:8000 {
	root * /srv
	file_server
}
"""

pytestmark = pytest.mark.skipif(
    not DEPLOY.exists() or not shutil.which("docker"),
    reason="needs the whole repository, and Docker",
)


def docker(*args):
    done = subprocess.run(
        ["docker", *args], capture_output=True, text=True, timeout=120, check=False
    )
    assert done.returncode == 0, done.stderr
    return done.stdout + done.stderr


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


@pytest.fixture(scope="module")
def door(tmp_path_factory):
    folder = tmp_path_factory.mktemp("door")
    (folder / "Caddyfile").write_text(BEHIND)
    with (folder / "big").open("wb") as big:
        big.truncate(200_000_000)
    compose = yaml.safe_load((DEPLOY / "docker-compose.yml").read_text())
    image = compose["services"]["web"]["image"]
    name = f"papadam-test-door-{secrets.token_hex(4)}"
    behind = f"{name}-behind"
    docker("network", "create", name)
    try:
        docker(
            "run", "-d", "--name", behind, "--network", name, "--network-alias", "api",
            # Here nothing listens: a service that is down
            "--network-alias", "crdt",
            "-v", f"{folder}/Caddyfile:/etc/caddy/Caddyfile:ro",
            "-v", f"{folder}/big:/srv/api/v1/files/key/big:ro", image,
        )  # fmt: skip
        docker(
            "run", "-d", "--name", name, "--network", name, "-e", "DOMAIN=:80",
            "-p", "127.0.0.1::80",
            "-v", f"{DEPLOY}/Caddyfile:/etc/caddy/Caddyfile:ro", image,
        )  # fmt: skip
        door = Door(name)
        for _ in range(100):
            try:
                door.open("/api/").close()
                break
            except OSError:
                time.sleep(0.1)
        yield door
    finally:
        subprocess.run(
            ["docker", "rm", "-f", "-v", name, behind], capture_output=True, check=False
        )
        docker("network", "rm", name)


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
    # Enough to find the fault
    said = door.log_with('"status":502')
    assert ":1234" in said
    assert key not in said
