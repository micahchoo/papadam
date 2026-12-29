"""A stored file, also one that was made into a stream, as one file on the disk."""

from __future__ import annotations

import os
import shutil
import subprocess
import uuid
from contextlib import contextmanager, suppress
from tempfile import TemporaryDirectory
from typing import TYPE_CHECKING

from django.core.files.storage import default_storage

from papadapi.common.bin import file_holders
from papadapi.common.files import hls_folder

if TYPE_CHECKING:
    from collections.abc import Iterator


@contextmanager
def fetched(stored: str | None) -> Iterator[str]:
    """A stored file on the disk, for as long as the block runs."""
    if not stored:
        raise FileNotFoundError("This item has no stored file.")
    with TemporaryDirectory() as folder:
        if stored.endswith(".m3u8"):
            yield _join_stream(stored, folder)
        else:
            path = os.path.join(folder, os.path.basename(stored))
            _fetch(stored, path)
            yield path


def _fetch(stored: str, path: str) -> None:
    with default_storage.open(stored) as source, open(path, "wb") as target:
        shutil.copyfileobj(source, target)


def _join_stream(playlist: str, folder: str) -> str:
    """Join the pieces of a converted note into one file that plays anywhere."""
    stored = os.path.dirname(playlist)
    for name in default_storage.listdir(stored)[1]:
        _fetch(f"{stored}/{name}", os.path.join(folder, name))
    ending = ".mp4" if stored.startswith("annotate/video/") else ".m4a"
    path = os.path.join(folder, uuid.uuid4().hex + ending)
    subprocess.run(  # noqa: S603 — fixed program, and names that this app made
        ["ffmpeg", "-v", "error", "-i", os.path.basename(playlist), "-c", "copy", path],  # noqa: S607
        cwd=folder,
        check=True,
    )
    return path


def file_names(using: str = "default") -> set[str]:
    """Every file of the rows in a database, without the streams of recordings.

    Those can be made again from the recordings.
    """
    names: set[str] = set()
    for model in file_holders():
        for item in model._default_manager.using(using).iterator():
            names |= {n for n in item.named() if not n.startswith("stream/")}
    # The playlist stays in the answer when its folder is lost: else nobody misses it
    for folder in {found for name in names if (found := hls_folder(name))}:
        with suppress(FileNotFoundError):
            names |= {f"{folder}{part}" for part in default_storage.listdir(folder)[1]}
    return names
