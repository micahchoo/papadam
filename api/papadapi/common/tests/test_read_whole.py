"""A small file comes from S3 with one question, and never damaged."""

import base64
import threading
import zlib
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest
from botocore.exceptions import BotoCoreError

from papadapi.common.storage import PrivateS3Storage

SONG = bytes(range(256)) * 400


class Bucket(BaseHTTPRequestHandler):
    """Answers like MinIO, over a line that may damage or cut what it sends."""

    asked: list[str]
    storage: PrivateS3Storage
    line = staticmethod(lambda song: song)

    def do_HEAD(self):
        self.asked.append(self.command)
        self.send_response(200)
        self.send_header("Content-Length", str(len(SONG)))
        self.send_header("ETag", '"a"')
        self.send_header("Last-Modified", "Mon, 28 Dec 2026 10:00:00 GMT")
        sum_ = base64.b64encode(zlib.crc32(SONG).to_bytes(4)).decode()
        self.send_header("x-amz-checksum-crc32", sum_)
        self.end_headers()

    def do_GET(self):
        self.do_HEAD()
        self.wfile.write(self.line(SONG))

    def log_message(self, *args):
        pass


@pytest.fixture
def bucket():
    class OneBucket(Bucket):
        asked = []

    server = HTTPServer(("127.0.0.1", 0), OneBucket)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    OneBucket.storage = PrivateS3Storage(
        bucket_name="b",
        access_key="k",
        secret_key="s",
        endpoint_url=f"http://127.0.0.1:{server.server_port}",
        addressing_style="path",
    )
    yield OneBucket
    server.shutdown()
    server.server_close()


def test_one_question_brings_the_whole_file(bucket):
    assert bucket.storage.read_whole("song") == SONG
    assert bucket.asked == ["GET"]


@pytest.mark.parametrize(
    "line",
    [lambda song: b"x" + song[1:], lambda song: song[:-1], lambda song: b""],
    ids=["one wrong byte", "one byte missing", "nothing"],
)
def test_a_damaged_answer_is_an_error(bucket, line):
    bucket.line = staticmethod(line)
    with pytest.raises(BotoCoreError):
        bucket.storage.read_whole("song")
