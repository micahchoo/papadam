"""More archives on one computer. Docker is false here; the scripts are real."""

import os
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).parents[3]
DOCKER = """#!/usr/bin/env bash
echo "${COMPOSE_ENV_FILES:-first} $*" >> "$FAKE"
case "$*" in
  "volume inspect"*) exit 1 ;;
  *"admins"*) echo admins 0 ;;
  *"up -d"*) [ "${COMPOSE_ENV_FILES:-first}" != "${BROKEN:-}" ] ;;
esac
"""


@pytest.fixture
def host(tmp_path):
    if not (ROOT / "scripts").exists():
        pytest.skip("needs the whole repository")
    for folder in ("bin", "scripts", "deploy/doors"):
        (tmp_path / folder).mkdir(parents=True)
    for name in ("archives.sh", "deploy-setup.sh"):
        shutil.copy(ROOT / "scripts" / name, tmp_path / "scripts")
    docker = tmp_path / "bin" / "docker"
    docker.write_text(DOCKER)
    docker.chmod(0o755)
    return Host(tmp_path)


class Host:
    def __init__(self, root):
        self.root, self.deploy = root, root / "deploy"
        self.first("songs.example.org", "https://songs.example.org")

    def first(self, domain, public):
        (self.deploy / "service_config.env").write_text(
            f"HTTP_PORT=80\nDOMAIN={domain}\n"
            f"PUBLIC_API_URL={public}\nSITE_NAME='Songs'\n"
        )

    def run(self, *args, script="archives.sh", **more):
        env = {
            **os.environ, "PATH": f"{self.root / 'bin'}:{os.environ['PATH']}",
            "FAKE": str(self.root / "asked"), "ADMIN_PASSWORD": "x" * 12, **more,
        }  # fmt: skip
        env.pop("COMPOSE_PROJECT_NAME", None)
        done = subprocess.run(
            ["bash", str(self.root / "scripts" / script), *args], env=env,
            stdin=subprocess.DEVNULL, capture_output=True, text=True, check=False,
        )  # fmt: skip
        return done.returncode, done.stdout + done.stderr

    def add(self, name, **more):
        more = {"DOMAIN": f"{name}.example.org", "SITE_NAME": name, **more}
        return self.run("add", name, **more)

    def settings(self, name):
        text = (self.deploy / "archives" / name / "service_config.env").read_text()
        return dict(line.split("=", 1) for line in text.splitlines() if "=" in line)

    def believed(self, settings):
        lines = settings.read_text().splitlines()
        return [x[16:] for x in lines if x.startswith("TRUSTED_PROXIES=")]

    def door(self, name):
        path = self.deploy / "doors" / f"{name}.caddy"
        return path.read_text() if path.exists() else None

    @property
    def asked(self):
        return (self.root / "asked").read_text().splitlines()


def test_each_archive_has_everything_of_its_own(host):
    for name in ("river", "hill"):
        code, said = host.add(name)
        assert code == 0, said
        assert f"https://{name}.example.org" in said
    river, hill = host.settings("river"), host.settings("hill")
    same = {k for k in river if "PASSWORD" in k or "SECRET" in k or "KEY" in k}
    assert len(same) > 3
    for key in same | {"COMPOSE_PROJECT_NAME", "CONTAINER_PREFIX", "SETTINGS_FILE"}:
        assert river[key] != hill[key], key
    assert "river.example.org {" in host.door("river")
    assert "papadam-river-web:80" in host.door("river")
    # Every program of it was started with its own settings
    started = [line for line in host.asked if " up -d" in line]
    assert [line.split()[0] for line in started] == [
        "archives/river/service_config.env", "archives/hill/service_config.env",
    ]  # fmt: skip


def test_the_first_archive_stays_as_it_is(host):
    before = (host.deploy / "service_config.env").read_text()
    host.add("river")
    assert (host.deploy / "service_config.env").read_text() == before
    assert not (host.deploy / ".env").exists()


def test_behind_another_web_server_the_door_speaks_http(host):
    host.first(":80", "https://songs.example.org")
    host.add("river")
    assert "\nhttp://river.example.org {" in host.door("river")


@pytest.mark.parametrize("name", ["", "River", "../up", "a b", "-x", "x" * 40])
def test_a_strange_name_makes_nothing(host, name):
    code, _ = host.run("add", name, DOMAIN="a.example.org")
    assert code == 1
    assert not (host.deploy / "archives").exists()


def test_two_archives_never_have_one_address(host):
    assert host.run("add", "copy", DOMAIN="songs.example.org")[0] == 1
    host.add("river")
    assert host.run("add", "copy", DOMAIN="river.example.org")[0] == 1
    assert host.door("copy") is None


def test_an_archive_that_does_not_start_gets_no_door(host):
    code, _ = host.add("river", BROKEN="archives/river/service_config.env")
    assert code == 1
    assert host.door("river") is None
    # Again, and the passwords of the first time stay
    secret = host.settings("river")["POSTGRES_PASSWORD"]
    assert host.add("river")[0] == 0
    assert host.settings("river")["POSTGRES_PASSWORD"] == secret


def test_a_stopped_archive_keeps_its_things_and_an_update_leaves_it_alone(host):
    host.add("river")
    host.add("hill")
    assert host.run("stop", "river")[0] == 0
    assert "closed" in host.door("river")
    assert "river, stopped" in host.run()[1]
    (host.root / "asked").unlink()
    code, said = host.run(script="deploy-setup.sh")
    assert code == 0, said
    started = [line.split()[0] for line in host.asked if " up -d" in line]
    assert started == ["first", "archives/hill/service_config.env"]
    assert host.add("river")[0] == 0
    assert "reverse_proxy" in host.door("river")


def test_an_archive_at_home_cannot_have_a_second_address(host):
    host.first(":80", "http://10.42.0.1")
    assert host.add("river")[0] == 1


HOME, PROXY = "http://10.42.0.1", "https://songs.example.org"


@pytest.mark.parametrize(
    ("kind", "believed"), [("internet", ""), ("home", ""), ("proxy", "private_ranges")]
)
def test_only_an_archive_behind_another_web_server_believes_one(host, kind, believed):
    settings = host.deploy / "service_config.env"
    settings.unlink()
    code, said = host.run(
        script="deploy-setup.sh", WHERE=kind, DOMAIN="songs.example.org",
        SITE_NAME="Songs", HTTP_PORT="59871",
    )  # fmt: skip
    if kind == "internet" and "Port 80 is in use" in said:
        pytest.skip("port 80 is in use here")
    assert code == 0, said
    assert host.believed(settings) == [believed]


@pytest.mark.parametrize(
    ("domain", "public", "believed"),
    [
        ("songs.example.org", PROXY, ""),
        (":80", HOME, ""),
        (":80", PROXY, "private_ranges"),
    ],
)
def test_an_update_finds_out_what_an_older_archive_is(host, domain, public, believed):
    host.first(domain, public)
    settings = host.deploy / "service_config.env"
    for _ in range(2):
        code, said = host.run(script="deploy-setup.sh")
        assert code == 0, said
        assert host.believed(settings) == [believed]


def test_an_update_keeps_the_web_server_that_the_owner_named(host):
    host.first(":80", PROXY)
    settings = host.deploy / "service_config.env"
    with settings.open("a") as f:
        f.write("TRUSTED_PROXIES=192.0.2.7\n")
    host.run(script="deploy-setup.sh")
    assert host.believed(settings) == ["192.0.2.7"]


def test_one_more_archive_believes_the_door_of_the_first(host):
    host.add("river")
    assert host.settings("river")["TRUSTED_PROXIES"] == "private_ranges"
