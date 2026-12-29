"""
common/storage.py — shared MinIO/S3 helpers.

Extracted from archive/tasks.py when the third consumer (transcript view) appeared.
Import from here rather than duplicating in each app.
"""

from __future__ import annotations

import asyncio
import os
from contextlib import closing
from typing import TYPE_CHECKING
from urllib.parse import quote, urlparse

import structlog as _structlog
from botocore.auth import S3SigV4Auth
from botocore.awsrequest import AWSRequest
from botocore.credentials import Credentials
from django.conf import settings
from django.core.files.storage import Storage
from minio import Minio
from minio.error import S3Error as _S3Error
from storages.backends.s3 import S3Storage

if TYPE_CHECKING:
    from collections.abc import Iterator

    from django.db.models.fields.files import FieldFile

_CHUNK = 256 * 1024


class LinkedStorage(Storage):
    """Mixin: ``url()`` gives an expiring link that the app itself serves."""

    def url(self, name: str | None, *args: object, **kwargs: object) -> str:
        from papadapi.common.files import file_link  # files needs default_storage

        return file_link(name or "")

    def internal_url(self, name: str) -> str:
        """An address for ffmpeg on the server. Never send it to a browser."""
        return self.url(name)

    def stream(self, name: str, start: int, end: int) -> Iterator[bytes]:
        """Yield the bytes from *start* to *end*, both included."""
        with self.open(name) as f:
            f.seek(start)
            left = end - start + 1
            while left > 0 and (chunk := f.read(min(_CHUNK, left))):
                left -= len(chunk)
                yield chunk

    def read_whole(self, name: str) -> bytes:
        """A small file at once. For a large one use ``stream``."""
        with self.open(name) as f:
            data: bytes = f.read()
        return data


class PrivateS3Storage(LinkedStorage, S3Storage):
    """MinIO or S3 with a bucket that nobody can read directly."""

    def internal_url(self, name: str) -> str:
        url: str = self.connection.meta.client.generate_presigned_url(
            "get_object",
            Params={"Bucket": self.bucket_name, "Key": name},
            ExpiresIn=6 * 60 * 60,  # a long video can take hours to convert
        )
        return url

    def signed_request(self, method: str, name: str) -> tuple[str, dict[str, str]]:
        """The path of a file in the storage, and headers that open only that file.

        They work for this method and for 15 minutes. The host is part of what is
        signed, so whoever sends them must call the storage by the same name.
        """
        path = f"/{self.bucket_name}/{quote(name, safe='/~')}"
        asked = AWSRequest(method, f"{self.endpoint_url.rstrip('/')}{path}")
        key = Credentials(self.access_key, self.secret_key)
        S3SigV4Auth(key, "s3", self.region_name or "us-east-1").add_auth(asked)
        return path, dict(asked.headers.items())

    def stream(self, name: str, start: int, end: int) -> Iterator[bytes]:
        # S3File.open would first copy the whole object to local disk.
        body = self.connection.meta.client.get_object(
            Bucket=self.bucket_name, Key=name, Range=f"bytes={start}-{end}"
        )["Body"]
        try:
            yield from body.iter_chunks(_CHUNK)
        finally:
            body.close()

    def read_whole(self, name: str) -> bytes:
        # S3File.open asks two times about the file before it reads. The
        # checksum turns a damaged answer into an error; with a Range there is none.
        answer = self.connection.meta.client.get_object(
            Bucket=self.bucket_name, Key=name
        )
        # Not "with": that gives the raw answer, which nobody checks
        with closing(answer["Body"]) as body:
            data: bytes = body.read()
        return data


def internal_url(field: FieldFile) -> str:
    url: str = field.storage.internal_url(field.name)  # type: ignore[attr-defined]  # TYPE_DEBT: LinkedStorage method
    return url


def minio_client(endpoint: str, access_key: str, secret_key: str) -> Minio:
    """Return a path-style MinIO client (no TLS)."""
    return Minio(endpoint, access_key=access_key, secret_key=secret_key, secure=False)


def extract_minio_domain(url: str) -> str:
    """Return the bare MinIO host from an endpoint URL.

    Virtual-hosted-style MinIO puts the bucket name as a subdomain
    (e.g. ``mybucket.minio:9000``).  Path-style (the default) needs no stripping.
    Using ``removeprefix`` avoids ``str.strip()``'s character-set semantics, which
    would silently corrupt hostnames whose characters overlap the bucket name.
    """
    if not url.startswith(("http://", "https://")):
        url = "http://" + url
    netloc = urlparse(url).netloc
    if netloc.startswith("www."):
        netloc = netloc[4:]
    bucket: str = getattr(settings, "AWS_STORAGE_BUCKET_NAME", "")
    if bucket and netloc.startswith(f"{bucket}."):
        return netloc.removeprefix(f"{bucket}.")
    return netloc

_log = _structlog.get_logger(__name__)


async def upload_hls_folder(folder: str, remote_prefix: str) -> None:
    """Upload every file in *folder* to MinIO under *remote_prefix*.

    Removes local files after upload.

    ``fput_object`` is idempotent (overwrites), so we skip the former
    ``stat_object`` existence check — it was a TOCTOU race with no benefit.
    """
    client = minio_client(
        extract_minio_domain(settings.AWS_S3_ENDPOINT_URL),
        settings.AWS_ACCESS_KEY_ID,
        settings.AWS_SECRET_ACCESS_KEY,
    )
    bucket: str = settings.AWS_STORAGE_BUCKET_NAME

    def _upload() -> None:
        count = 0
        for root, _, files in os.walk(folder):
            for fname in files:
                local_path = os.path.join(root, fname)
                remote_path = remote_prefix + fname
                try:
                    client.fput_object(bucket, remote_path, local_path)
                except Exception as exc:
                    _log.error("hls_upload_failed", remote=remote_path, error=str(exc))
                    raise
                os.remove(local_path)
                count += 1
        # One line for all: an hour of video has more than a thousand files
        _log.info("hls_uploaded", prefix=remote_prefix, files=count)

    await asyncio.to_thread(_upload)


def delete_minio_object(key: str) -> None:
    """Delete a single object from the configured bucket.

    Logs but swallows S3Error so a missing or already-deleted object does not
    propagate as an exception — the caller's HLS files are already uploaded and
    the field already updated; failing here should not roll back that success.
    """
    from django.conf import settings  # local to avoid circular at module load

    client = minio_client(
        extract_minio_domain(settings.AWS_S3_ENDPOINT_URL),
        settings.AWS_ACCESS_KEY_ID,
        settings.AWS_SECRET_ACCESS_KEY,
    )
    bucket: str = getattr(settings, "AWS_STORAGE_BUCKET_NAME", "")
    try:
        client.remove_object(bucket, key)
        _log.info("minio_raw_deleted", key=key)
    except _S3Error as exc:
        _log.warning("minio_raw_delete_failed", key=key, error=str(exc))
