"""The production settings must load and answer. No other test uses them."""

import json
import os
import secrets
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).parents[2]
SETTINGS = {
    "DJANGO_SECRET_KEY": "x" * 50,
    "DB_URL": "postgres://a:b@127.0.0.1:1/c",
    "PAPAD_FILE_STORAGE_TYPE": "minio",
    "PAPAD_STORAGE_BUCKET_NAME": "x",
    "MINIO_ROOT_USER": "x",
    "MINIO_ROOT_PASSWORD": "x",
    "MINIO_S3_ENDPOINT_URL": "http://127.0.0.1:1",
    "PUBLIC_API_URL": "https://songs.example.test",
    "DJANGO_APP_ENV": "production",
}
ASK = """
import papadapi.wsgi
from django.test import Client
hosts = ["songs.example.test", "localhost:8000", "api:8000", "evil.example.test"]
print(*[Client().get("/healthcheck/", headers={"host": h}).status_code for h in hosts])
"""


# Through the real entrance: the test client of Django goes around the traces
ASK_WITH_SENTRY = """
import json, os, sentry_sdk
from sentry_sdk.transport import Transport
from wsgiref.util import setup_testing_defaults
sent = []
class Kept(Transport):
    def capture_envelope(self, envelope):
        sent.extend([i.type, i.payload.json] for i in envelope.items)
start = sentry_sdk.init
sentry_sdk.init = lambda **options: start(**options, transport=Kept)
from papadapi.wsgi import application
def get(path, **more):
    asked = {"HTTP_HOST": "songs.example.test", "PATH_INFO": path, **more}
    setup_testing_defaults(asked)
    status = []
    answer = application(asked, lambda line, *_: status.append(int(line[:3])))
    list(answer)
    answer.close()
    sentry_sdk.flush()
    events = [item for item in sent if item[0] != "sessions"]
    sent.clear()
    return status[0], events
secret = os.environ["SECRET"]
print(json.dumps([
    get("/healthcheck/"),
    # There is no database here, so this one ends in a fault
    get(f"/api/v1/guest/{secret}/", QUERY_STRING=f"t={secret}",
        HTTP_REFERER=f"https://songs.example.test/guest/{secret}"),
]))
"""


def ask(program, **more):
    clean = {k: v for k, v in os.environ.items() if not k.startswith("DJANGO_")}
    done = subprocess.run(
        [sys.executable, "-c", program],
        cwd=ROOT,
        env={**clean, **SETTINGS, **more},
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert done.returncode == 0, done.stderr[-2000:]
    return done.stdout


def test_the_server_starts_and_answers_only_to_its_own_names():
    assert ask(ASK).split()[-4:] == ["200", "200", "200", "400"]


def test_an_error_goes_to_sentry_without_a_secret():
    pytest.importorskip("sentry_sdk")  # an older .venv; the one of CI has it
    secret = secrets.token_urlsafe(16)
    said = ask(ASK_WITH_SENTRY, SENTRY_KEY="made-up@o1", SECRET=secret)
    works, breaks = json.loads(said.splitlines()[-1])
    assert works == [200, []]
    status, [[kind, event]] = breaks
    assert (status, kind) == (500, "event")
    # Enough to find the fault
    assert event["exception"]["values"][-1]["stacktrace"]["frames"]
    assert secret not in json.dumps(event)
