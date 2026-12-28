"""The upload of a converted recording, one file for each ten seconds."""

from unittest.mock import patch

import pytest
from asgiref.sync import async_to_sync
from structlog.testing import capture_logs

from papadapi.common.storage import upload_hls_folder


class Store:
    def __init__(self, refuses=""):
        self.refuses, self.kept = refuses, set()

    def fput_object(self, bucket, name, path):
        if self.refuses and name.endswith(self.refuses):
            raise OSError("the store is full")
        self.kept.add(name)


@pytest.fixture
def upload(tmp_path, settings):
    settings.AWS_S3_ENDPOINT_URL = "http://store:9000"
    settings.AWS_ACCESS_KEY_ID = settings.AWS_SECRET_ACCESS_KEY = "x"
    settings.AWS_STORAGE_BUCKET_NAME = "x"

    def run(count, store, lines):
        for number in range(count):
            (tmp_path / f"{number}.ts").write_text("x")
        with (
            capture_logs() as written,
            patch("papadapi.common.storage.minio_client", return_value=store),
        ):
            try:
                async_to_sync(upload_hls_folder)(str(tmp_path), "stream/a/")
            finally:
                lines += written

    return run


def test_a_long_recording_writes_as_many_lines_as_a_short_one(upload):
    short: list[dict] = []
    long: list[dict] = []
    upload(2, Store(), short)
    upload(30, Store(), long)
    assert len(short) == len(long) == 1
    assert (long[0]["prefix"], long[0]["files"]) == ("stream/a/", 30)


def test_a_failed_upload_names_the_file(upload):
    lines: list[dict] = []
    with pytest.raises(OSError, match="full"):
        upload(5, Store(refuses="3.ts"), lines)
    assert [line["remote"] for line in lines] == ["stream/a/3.ts"]
    assert lines[0]["log_level"] == "error"
