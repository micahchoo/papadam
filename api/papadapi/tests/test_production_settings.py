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
import asyncio, json, os, sentry_sdk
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
    return status[0], events()
def events():
    sentry_sdk.flush()
    found = [item for item in sent if item[0] != "sessions"]
    sent.clear()
    return found
def in_the_background(message):
    async def broken_task(ctx, message):
        raise OSError("the network is away")
    class Settings:
        functions = [broken_task]
        redis_pool = object()
    async def work():
        from arq import worker
        made = worker.create_worker(Settings, handle_signals=False)
        [job] = made.functions.values()
        ctx = {"job_id": "1", "job_try": 1, "enqueue_time": None}
        await job.coroutine(ctx, message)
    try:
        asyncio.run(work())
    except OSError:
        return "failed", events()
secret = os.environ["SECRET"]
# There is no database here, so the person of the token is made up
from papadapi.users.models import User
from rest_framework_simplejwt.authentication import JWTAuthentication
from rest_framework_simplejwt.tokens import AccessToken
person = User(
    pk="00000000-0000-4000-8000-000000000007", username="asha-of-the-river",
    first_name="Ashalata", last_name="Riverbank", email="asha@village.example.test",
)
JWTAuthentication.get_user = lambda self, token: person
print(json.dumps([
    get("/healthcheck/"),
    # There is no database here, so this one ends in a fault
    get(f"/api/v1/guest/{secret}/", QUERY_STRING=f"t={secret}",
        HTTP_REFERER=f"https://songs.example.test/guest/{secret}"),
    get("/api/v1/archive/", REMOTE_ADDR="203.0.113.77",
        HTTP_X_FORWARDED_FOR="203.0.113.77",
        HTTP_AUTHORIZATION=f"Bearer {AccessToken.for_user(person)}"),
    in_the_background({"from": "919876543210", "text": "asha sings"}),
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


def test_an_error_goes_to_sentry_without_a_secret_or_a_person():
    pytest.importorskip("sentry_sdk")  # an older .venv; the one of CI has it
    secret = secrets.token_urlsafe(16)
    said = ask(ASK_WITH_SENTRY, SENTRY_KEY="made-up@o1", SECRET=secret)
    works, *breaks = json.loads(said.splitlines()[-1])
    assert works == [200, []]
    assert [status for status, _ in breaks] == [500, 500, "failed"]
    for _, [[kind, event]] in breaks:
        assert kind == "event"
        # Enough to find the fault
        assert event["exception"]["values"][-1]["stacktrace"]["frames"]
        sent = json.dumps(event).lower()
        personal = ("asha", "riverbank", "203.0.113.77", "8000-000000000007", "98765")
        assert [word for word in (secret.lower(), *personal) if word in sent] == []
