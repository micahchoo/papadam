"""What a deployed archive writes down: enough to find a fault, and no secret."""

import logging
import os
import re
import secrets
import signal
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request
from datetime import timedelta
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

import pytest
import yaml
from django.urls import get_resolver
from django.urls.converters import IntConverter, UUIDConverter
from gunicorn.config import Config

from papadapi.access_log import AccessLog, safe_address
from papadapi.tests.test_production_settings import SETTINGS

API = Path(__file__).parents[2]
COMPOSE = sorted((API.parent / "deploy").glob("docker-compose*.yml"))


def ask(url, **headers):
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers=headers)) as r:
            return r.status
    except urllib.error.HTTPError as error:
        return error.code


@pytest.fixture
def server(tmp_path):
    """The real startup.sh; only the work on the database before it is left out."""
    python = tmp_path / "python"
    python.write_text("#!/bin/sh\n")
    python.chmod(0o755)
    with socket.socket() as free:
        free.bind(("127.0.0.1", 0))
        port = free.getsockname()[1]
    clean = {k: v for k, v in os.environ.items() if not k.startswith("DJANGO_")}
    path = f"{tmp_path}:{Path(sys.executable).parent}:{os.environ['PATH']}"
    log = tmp_path / "log"
    with log.open("w") as out:
        process = subprocess.Popen(
            ["bash", "startup.sh"],
            cwd=API,
            env={**clean, **SETTINGS, "PATH": path, "PORT": str(port)},
            stdout=out,
            stderr=subprocess.STDOUT,
        )

    def stop():
        process.send_signal(signal.SIGTERM)
        process.wait(20)
        return log.read_text()

    site = f"http://localhost:{port}"
    try:
        for _ in range(300):
            try:
                ask(f"{site}/healthcheck/")
                break
            except OSError:
                assert process.poll() is None, log.read_text()[-2000:]
                time.sleep(0.1)
        yield site, stop
    finally:
        if process.poll() is None:
            process.kill()
            process.wait()


def test_the_log_shows_each_request_but_no_secret(server):
    site, stop = server
    secret = secrets.token_urlsafe(16)
    refused = ask(f"{site}/api/v1/files/99-{secret}/stream/a.ts")
    # There is no database here, so this one ends in a fault with its own lines
    broken = ask(f"{site}/api/v1/guest/{secret}/", Referer=f"{site}/guest/{secret}")
    ask(f"{site}/api/v1/whatsapp/?hub.verify_token={secret}")
    ask(f"{site}/api/v1/guest/{secret}/no/such/page")
    log = stop()

    assert secret not in log
    assert re.search(rf'"GET /api/v1/files/<token>/<name> .*" {refused} .*\d+ms', log)
    assert re.search(rf'"GET /api/v1/guest/<token>/ .*" {broken} .*\d+ms', log)
    assert broken == 500
    assert "Internal Server Error: /api/v1/guest/<token>/" in log


def addresses(resolver, start=""):
    """Every address of the site, with a new secret in each open place."""
    for key in resolver.reverse_dict:
        for shapes, _, _, converters in resolver.reverse_dict.getlist(key):
            for shape, names in shapes:
                values = {name: secrets.token_urlsafe(16) for name in names}
                for name, converter in converters.items():
                    if isinstance(converter, IntConverter):
                        values[name] = "7"
                    elif isinstance(converter, UUIDConverter):
                        values[name] = str(uuid4())
                hidden = [
                    v for n, v in values.items()
                    if not isinstance(converters.get(n), IntConverter | UUIDConverter)
                ]  # fmt: skip
                yield "/" + start + shape % values, hidden
    for prefix, inner in resolver.namespace_dict.values():
        yield from addresses(inner, start + prefix)


def test_no_address_of_the_site_puts_a_secret_in_the_log():
    asked = [(a, hidden) for a, hidden in addresses(get_resolver()) if hidden]
    assert any(a.startswith("/api/v1/guest/") for a, _ in asked)
    assert any(a.startswith("/nimda/") for a, _ in asked)
    shown = {
        a: safe_address(end)
        for a, hidden in asked
        for end in (a, a.rstrip("/"), a + "more/")
        if any(secret in safe_address(end) for secret in hidden)
    }
    assert shown == {}


def test_the_log_still_says_which_recording_and_which_collection():
    recording = f"/api/v1/archive/{uuid4()}/words/"
    assert safe_address(recording) == recording
    assert safe_address("/api/v1/group/12/map/") == "/api/v1/group/12/map/"


@pytest.mark.parametrize("path", ["", "/", "//", "/a\nb", "/api/v1/guest/a\nb/"])
def test_a_strange_address_makes_no_second_line(path):
    assert "\n" not in safe_address(path)


@pytest.fixture
def written():
    """The log as gunicorn uses it, and the lines that it wrote."""
    log, lines = AccessLog(Config()), []
    keep = logging.Handler()
    keep.emit = lambda record: lines.append(keep.format(record))
    for part in (log.access_log, log.error_log):
        part.addHandler(keep)
    log.cfg.set("accesslog", "-")
    log.setup(log.cfg)
    yield log, lines
    for part in (log.access_log, log.error_log):
        part.handlers.clear()


def test_a_health_check_is_in_the_log_only_when_it_fails(written):
    log, lines = written
    request = {
        "REQUEST_METHOD": "GET", "PATH_INFO": "/healthcheck/",
        "RAW_URI": "/healthcheck/", "SERVER_PROTOCOL": "HTTP/1.1",
    }  # fmt: skip
    for status in ("200 OK", "503 Service Unavailable"):
        answer = SimpleNamespace(status=status, sent=0, headers=[])
        log.access(answer, [], request, timedelta(milliseconds=3))
    assert len(lines) == 1
    assert '"GET /healthcheck/ HTTP/1.1" 503' in lines[0]


def test_a_file_that_breaks_before_its_first_byte_does_not_show_its_link(written):
    log, lines = written
    secret = secrets.token_urlsafe(16)
    link = f"/api/v1/files/{secret}/a%20b.mp3?t=1"
    log.exception("Error handling request %s %s", "GET", link)
    assert "GET /api/v1/files/<token>/<name>" in lines[0]
    assert secret not in lines[0]


@pytest.mark.skipif(not COMPOSE, reason="needs the whole repository")
def test_the_log_of_every_deployed_service_has_an_end():
    names = ("docker-compose.yml", "docker-compose.portainer.yml")
    for file in (f for f in COMPOSE if f.name in names):
        for name, service in yaml.safe_load(file.read_text())["services"].items():
            limits = service.get("logging", {}).get("options", {})
            assert {"max-size", "max-file"} <= limits.keys(), f"{file.name}: {name}"
