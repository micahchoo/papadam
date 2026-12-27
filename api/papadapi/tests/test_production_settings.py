"""The production settings must load and answer. No other test uses them."""

import os
import subprocess
import sys
from pathlib import Path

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


def test_the_server_starts_and_answers_only_to_its_own_names():
    clean = {k: v for k, v in os.environ.items() if not k.startswith("DJANGO_")}
    done = subprocess.run(
        [sys.executable, "-c", ASK],
        cwd=ROOT,
        env={**clean, **SETTINGS},
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert done.stdout.split()[-4:] == ["200", "200", "200", "400"], done.stderr[-2000:]
