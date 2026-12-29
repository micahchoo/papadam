"""An update with one click: the wish on the site, and the script that reads it."""

import os
import shutil
import subprocess
from pathlib import Path

import pytest
from rest_framework.test import APIClient

from papadapi.common.management.commands.backup import LOST_FILES
from papadapi.conftest import UserFactory

SCRIPT = Path(__file__).parents[3] / "scripts" / "update.sh"

# ── The site ─────────────────────────────────────────────────────────────────


class Store:
    """As much of Redis as the site needs here"""

    def __init__(self):
        self.told, self.keys = {}, {}

    def __enter__(self):
        return self

    def __exit__(self, *args):
        pass

    def hgetall(self, key):
        return self.told

    def get(self, key):
        return self.keys.get(key)

    def exists(self, key):
        return key in self.keys

    def set(self, key, value, ex):
        self.keys[key] = value


@pytest.fixture
def store(monkeypatch):
    store = Store()
    monkeypatch.setattr("papadapi.update._store", lambda: store)
    return store


@pytest.fixture
def admin(db):
    client = APIClient()
    client.force_authenticate(UserFactory(is_superuser=True))
    return client


def wish(client, what="update"):
    return client.post("/api/v1/update/", {"wish": what}, format="json")


def test_the_wish_waits_for_the_script(store, admin):
    store.keys["papadam:update:alive"] = "yes"
    store.told = {"state": "done", "count": "2", "news": "a map\nstories", "at": "7"}
    seen = admin.get("/api/v1/update/").data
    assert (seen["ready"], seen["count"]) == (True, 2)
    assert seen["news"] == ["a map", "stories"]
    answer = wish(admin)
    assert answer.status_code == 202
    assert answer.data["wish"] == "update"
    assert store.keys["papadam:update:wish"] == "update"


def test_no_wish_when_nobody_reads_it_or_an_update_runs(store, admin):
    assert wish(admin).status_code == 409
    store.keys["papadam:update:alive"] = "yes"
    store.told = {"state": "updating"}
    assert wish(admin).status_code == 409
    assert "papadam:update:wish" not in store.keys


def test_only_known_wishes_and_only_from_an_administrator(store, admin):
    store.keys["papadam:update:alive"] = "yes"
    assert wish(admin, "rm -rf /").status_code == 400
    person = APIClient()
    assert wish(person).status_code == 401
    person.force_authenticate(UserFactory())
    assert wish(person).status_code == 403
    assert person.get("/api/v1/update/").status_code == 403


# ── The script, with a real git and a false docker ───────────────────────────

DOCKER = """#!/usr/bin/env bash
KEY=papadam:update
echo "$*" >> "$FAKE/docker"
[ -z "${COMPOSE_ENV_FILES:-}" ] ||
  basename "$(dirname "$COMPOSE_ENV_FILES")" >> "$FAKE/settings"
case "$*" in
  *GETDEL*) cat "$FAKE/wish" 2> /dev/null; rm -f "$FAKE/wish" ;;
  *"HGET $KEY state"*) cat "$FAKE/state" 2> /dev/null ;;
  *"HSET $KEY state"*) echo "$9" | tee "$FAKE/state" >> "$FAKE/states" ;;
  *"python manage-prod.py backup"*)
    archive=$(basename "$(dirname "${COMPOSE_ENV_FILES:-first/x}")")
    exit "$(cat "$FAKE/backup-of-$archive" 2> /dev/null || echo 0)" ;;
esac
"""
# The new program starts only when it is not broken
SETUP = """#!/usr/bin/env bash
cd "$(dirname "$0")/.."
echo "$(cat program)" >> "$FAKE/started"
[ "$(cat program)" != broken ]
"""


class Site:
    def __init__(self, root):
        self.root, self.fake = root, root / "fake"
        self.there, self.here = root / "there", root / "here"
        (root / "bin").mkdir()
        self.fake.mkdir()
        self.write(root / "bin" / "docker", DOCKER)
        self.env = {
            **os.environ, "PATH": f"{root / 'bin'}:{os.environ['PATH']}",
            "FAKE": str(self.fake), "HOME": str(root),
            "GIT_CONFIG_GLOBAL": "/dev/null",
        }  # fmt: skip
        for folder in ("scripts", "deploy"):
            (self.there / folder).mkdir(parents=True)
        shutil.copy(SCRIPT, self.there / "scripts" / "update.sh")
        self.write(self.there / "scripts" / "deploy-setup.sh", SETUP)
        (self.there / "deploy" / "keep").touch()
        self.run("git", "init", "-q", "-b", "main", cwd=self.there)
        self.publish("feat: first", program="one")
        self.run("git", "clone", "-q", str(self.there), str(self.here), cwd=root)

    @staticmethod
    def write(path, text):
        path.write_text(text)
        path.chmod(0o755)

    def run(self, *args, cwd=None, check=True):
        return subprocess.run(
            args, cwd=cwd or self.here, env=self.env, check=check,
            capture_output=True, text=True,
        )  # fmt: skip

    def publish(self, message, **files):
        for name, text in files.items():
            path = self.there / name.replace("__", "/")
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text)
        self.run("git", "add", "-A", cwd=self.there)
        self.run(
            "git", "-c", "user.name=a", "-c", "user.email=a@example.org",
            "commit", "-q", "--allow-empty", "-m", message, cwd=self.there,
        )  # fmt: skip

    def update(self, *args):
        return self.run("bash", "scripts/update.sh", *args, check=False)

    def lines(self, name):
        path = self.fake / name
        return path.read_text().splitlines() if path.exists() else []

    @property
    def program(self):
        return (self.here / "program").read_text()


@pytest.fixture
def site(tmp_path):
    if not SCRIPT.exists() or not shutil.which("git") or not shutil.which("flock"):
        pytest.skip("needs the whole repository, git and flock")
    return Site(tmp_path)


def test_a_backup_comes_before_the_new_version(site):
    site.publish("feat: a map", program="two")
    assert site.update().returncode == 0
    assert site.program == "two"
    assert site.lines("states") == ["backup", "updating", "done"]
    assert site.lines("started") == ["two"]


@pytest.fixture
def river(site):
    """A second archive on the same computer."""
    folder = site.here / "deploy" / "archives" / "river"
    folder.mkdir(parents=True)
    (folder / "service_config.env").touch()


@pytest.mark.parametrize("archive", ["first", "river"])
def test_lost_files_do_not_keep_the_new_version_away(site, river, archive):
    site.publish("feat: a map", program="two")
    (site.fake / f"backup-of-{archive}").write_text(str(LOST_FILES))
    done = site.update()
    assert done.returncode == 0
    assert site.program == "two"
    assert site.lines("states") == ["backup", "updating", "done"]
    assert "lost" in done.stdout


# 1: any other failure. 137: no memory. 126: the container does not run it
@pytest.mark.parametrize("ending", [1, 2, 126, 137])
@pytest.mark.parametrize("archive", ["first", "river"])
def test_without_a_backup_nothing_changes(site, river, archive, ending):
    site.publish("feat: a map", program="two")
    (site.fake / f"backup-of-{archive}").write_text(str(ending))
    assert site.update().returncode == 1
    assert site.program == "one"
    assert site.lines("states")[-1] == "backup_failed"
    assert site.lines("started") == []


def test_each_archive_on_the_computer_gets_a_backup_first(site):
    for name in ("river", "hill"):
        folder = site.here / "deploy" / "archives" / name
        folder.mkdir(parents=True)
        (folder / "service_config.env").touch()
    (site.here / "deploy" / "archives" / "hill" / "stopped").touch()
    site.publish("feat: a map", program="two")
    assert site.update().returncode == 0
    asked = site.lines("docker")
    backups = [line for line in asked if line.endswith("manage-prod.py backup")]
    assert len(backups) == 2, "the first archive and the river; the hill is stopped"
    assert site.lines("settings") == ["river"]


def test_a_new_version_that_does_not_start_gives_way_to_the_old_one(site):
    site.publish("feat: bad", program="broken")
    assert site.update().returncode == 1
    assert site.program == "one"
    assert site.lines("started") == ["broken", "one"]
    assert site.lines("states")[-1] == "went_back"


def test_old_programs_never_run_on_a_changed_database(site):
    site.publish("feat: bad", program="broken", api__app__migrations__0002="x")
    assert site.update().returncode == 1
    assert site.lines("started") == ["broken"]
    assert site.lines("states")[-1] == "failed"


def test_programs_that_someone_changed_here_stay(site):
    site.publish("feat: a map", program="two")
    (site.here / "program").write_text("my own")
    assert site.update().returncode == 1
    assert site.program == "my own"
    assert site.lines("states") == ["changed_here"]


def test_no_way_to_the_new_version(site):
    site.there.rename(site.root / "gone")
    assert site.update().returncode == 1
    assert site.lines("states") == ["no_network"]


def test_each_minute_it_does_what_was_wished_and_only_once(site):
    site.publish("feat: a map", program="two")
    site.publish("chore: tidy")
    site.publish('fix(api): "quotes" and $(signs)')
    site.update("--each-minute")
    [told] = [line for line in site.lines("docker") if " looked " in line]
    assert "count 3" in told
    assert "a map" not in told.split("news")[0]
    assert '"quotes" and $(signs)' in site.fake.joinpath("docker").read_text()
    assert "tidy" not in site.fake.joinpath("docker").read_text()
    assert site.program == "one", "looking is not updating"
    (site.fake / "wish").write_text("update")
    site.update("--each-minute")
    site.update("--each-minute")
    assert site.lines("started") == ["two"]


def test_an_update_that_was_cut_off_says_so(site):
    (site.fake / "state").write_text("updating")
    site.update("--each-minute")
    assert site.lines("states") == ["failed"]


def test_the_button_is_one_line_that_can_go_away(site):
    table = site.fake / "crontab"
    table.write_text("0 1 * * * something else\n")
    site.write(
        site.root / "bin" / "crontab",
        '#!/bin/sh\n[ "$1" = -l ] && exec cat "$FAKE/crontab"\n'
        'cat > "$FAKE/new" && mv "$FAKE/new" "$FAKE/crontab"\n',
    )
    site.update("--button")
    site.update("--button")
    lines = site.lines("crontab")
    assert lines[0] == "0 1 * * * something else"
    assert len(lines) == 2
    subprocess.run(
        ["/bin/sh", "-c", lines[1].removeprefix("* * * * * ")],
        env=site.env, cwd="/", check=True,
    )  # fmt: skip
    assert any("alive" in line for line in site.lines("docker"))
    site.update("--no-button")
    assert site.lines("crontab") == lines[:1]
