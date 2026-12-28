"""The box with its own Wi-Fi. Each program that changes a computer is false here."""

import os
import shutil
import subprocess
from pathlib import Path

import pytest

SCRIPT = Path(__file__).parents[3] / "scripts" / "village-box.sh"
NMCLI = """#!/usr/bin/env bash
echo "$*" >> "$FAKE/nmcli"
case "$*" in
  *"RUNNING general") echo running ;;
  *"DEVICE,TYPE device") printf 'eth0:ethernet\\nwlan0:wifi\\nwlan1:wifi\\n' ;;
  *"PROPERTIES.AP device show wlan1") echo "$CAN" ;;
  *"PROPERTIES.AP device show wlan0") echo no ;;
  *"GENERAL.CONNECTION device show"*) echo "$OTHER" ;;
esac
"""
ANSWERS = {
    "WIFI_NAME": "Our songs", "WIFI_PASSWORD": "rain and song",
    "WIFI_COUNTRY": "IN", "SITE_NAME": "Songs", "ADMIN_PASSWORD": "x" * 12,
}  # fmt: skip


@pytest.fixture
def box(tmp_path):
    if not SCRIPT.exists():
        pytest.skip("needs the whole repository")
    fake = tmp_path / "bin"
    for folder in (fake, tmp_path / "scripts", tmp_path / "deploy"):
        folder.mkdir()
    shutil.copy(SCRIPT, tmp_path / "scripts")
    programs = {fake / "nmcli": NMCLI}
    for name in ("iw", "raspi-config", "systemctl"):
        programs[fake / name] = f'#!/bin/sh\necho "{name} $*" >> "$FAKE/other"\n'
    programs[tmp_path / "scripts" / "deploy-setup.sh"] = (
        '#!/bin/sh\necho "$WHERE $DOMAIN $HTTP_PORT" >> "$FAKE/setup"\n'
    )
    for path, text in programs.items():
        path.write_text(text)
        path.chmod(0o755)

    def run(*args, typed="", **more):
        env = {
            **os.environ, **ANSWERS, "CAN": "yes", "OTHER": "", "FAKE": str(tmp_path),
            "PATH": f"{fake}:{os.environ['PATH']}", **more,
        }  # fmt: skip
        done = subprocess.run(
            ["bash", str(tmp_path / "scripts" / "village-box.sh"), *args],
            env=env, input=typed, capture_output=True, text=True, check=False,
        )  # fmt: skip
        return done.returncode, done.stdout + done.stderr

    run.lines = lambda name: (
        (tmp_path / name).read_text().splitlines()
        if (tmp_path / name).exists() else []
    )  # fmt: skip
    run.settings = tmp_path / "deploy" / "service_config.env"
    return run


def made(box):
    return [line for line in box.lines("nmcli") if line.startswith("connection add")]


def test_the_archive_comes_first_and_then_the_wifi(box):
    code, said = box()
    assert code == 0, said
    assert box.lines("setup") == ["home 10.42.0.1 80"]
    [add] = made(box)
    # The first Wi-Fi part cannot be a station
    assert "ifname wlan1" in add
    assert "ssid Our songs" in add
    assert "http://10.42.0.1" in said


@pytest.mark.parametrize(
    ("change", "word"),
    [
        ({"WIFI_PASSWORD": "short"}, "8 to 63"),
        ({"WIFI_PASSWORD": "गीत गीत गीत"}, "8 to 63"),
        ({"WIFI_NAME": "गीत " * 9}, "too long"),
        ({"WIFI_COUNTRY": "India"}, "Two capital letters"),
        ({"CAN": "no"}, "no Wi-Fi part"),
    ],
)
def test_a_wrong_answer_changes_nothing(box, change, word):
    code, said = box(**change)
    assert code == 1
    assert word in said
    assert not made(box)
    assert not box.lines("setup")


def test_it_asks_before_it_takes_the_wifi_that_is_in_use(box):
    code, _ = box(OTHER="Home", typed="\n")
    assert code == 1
    assert not made(box)
    code, _ = box(OTHER="Home", typed="yes\n")
    assert code == 0


def test_an_archive_with_another_address_stays_as_it_is(box):
    box.settings.write_text("PUBLIC_API_URL=https://songs.example.org\n")
    code, said = box()
    assert code == 1
    assert "Nothing was changed" in said
    assert not box.lines("setup")
    box.settings.write_text("PUBLIC_API_URL=http://10.42.0.1\n")
    assert box()[0] == 0
