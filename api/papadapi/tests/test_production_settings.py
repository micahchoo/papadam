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


# Each job says which connection it got. The second is as the first; then the
# database ends that one, as a restart does.
JOBS_AND_A_RESTART = """
import asyncio, json
from papadapi.worker import WorkerSettings
from asgiref.sync import sync_to_async
from django.db import connection
def ask(question, *values):
    with connection.cursor() as cursor:
        cursor.execute(question, values)
        return cursor.fetchone()[0]
async def job():
    await WorkerSettings.on_job_start({})
    return await sync_to_async(ask)("SELECT pg_backend_pid()")
async def main():
    first, second = await job(), await job()
    await asyncio.to_thread(ask, "SELECT pg_terminate_backend(%s, 5000)", second)
    print(json.dumps([first, second, await job()]))
asyncio.run(main())
"""


@pytest.mark.skipif(
    not os.environ.get("TEST_DATABASE_URL"), reason="only Postgres ends connections"
)
def test_the_worker_goes_on_after_a_restart_of_the_database():
    said = ask(JOBS_AND_A_RESTART, DB_URL=os.environ["TEST_DATABASE_URL"])
    first, second, after = json.loads(said.splitlines()[-1])
    assert first == second
    assert after != second


# The same for the jobs that have a thread of their own
THREADS_AND_A_RESTART = """
import asyncio, json
from papadapi import worker
from papadapi.importexport import sync, tasks
from django.db import connection
used = []
def ask(question, *values):
    with connection.cursor() as cursor:
        cursor.execute(question, values)
        return cursor.fetchone()[0]
def work(*args):
    used.append(ask("SELECT pg_backend_pid()"))
tasks._export_sync = tasks._import_sync = sync._sync_one = sync._sync_all = work
async def main():
    jobs = [(worker.export_request_task, 1), (worker.import_request_task, 1),
            (worker.sync_task, 1), (worker.sync_hourly,)]
    for job, *args in jobs:
        for _ in "12":
            await job({}, *args)
            await asyncio.sleep(0.1)  # so that the next one gets the same thread
            end = "SELECT count(pg_terminate_backend(%s, 5000))"
            await worker.sync_to_async(ask)(end, used[-1])
asyncio.run(main())
print(len(used))
"""


@pytest.mark.skipif(
    not os.environ.get("TEST_DATABASE_URL"), reason="only Postgres ends connections"
)
def test_export_import_and_sync_go_on_after_a_restart_of_the_database():
    said = ask(THREADS_AND_A_RESTART, DB_URL=os.environ["TEST_DATABASE_URL"])
    assert said.split()[-1] == "8"
