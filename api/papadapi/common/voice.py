"""A short voice that a person records, as a small file that plays everywhere."""

from __future__ import annotations

import os
import subprocess
from contextlib import contextmanager
from datetime import timedelta
from tempfile import TemporaryDirectory
from typing import TYPE_CHECKING

from django.core.files import File
from django.db import transaction
from django.utils import timezone

from papadapi.common.bin import erase_files
from papadapi.common.ffmpeg import ConversionError
from papadapi.common.sound_tools import short_part

if TYPE_CHECKING:
    from collections.abc import Iterator

    from django.core.files.uploadedfile import UploadedFile

_MOST_BYTES = 30 * 1024 * 1024


class NoVoiceError(Exception):
    """There is no sound in it, or it is too large."""


@contextmanager
def small_voice(sent: UploadedFile | None, longest: int) -> Iterator[File]:
    kind = (sent and sent.content_type) or ""
    # The type of a recorded voice can be video/webm, so ffmpeg decides
    fits = kind.startswith(("audio/", "video/"))
    if not sent or not fits or (sent.size or 0) > _MOST_BYTES:
        raise NoVoiceError
    with TemporaryDirectory() as folder:
        path, out = os.path.join(folder, "in"), os.path.join(folder, "out.m4a")
        with open(path, "wb") as target:
            for piece in sent.chunks():
                target.write(piece)
        try:
            short_part(path, 0, longest, out, video=False)
        except (ConversionError, subprocess.TimeoutExpired) as exc:
            raise NoVoiceError from exc
        with open(out, "rb") as made:
            yield File(made, name="voice.m4a")


def erase_voice(name: str | None) -> None:
    if name:
        # At once, also a file of today: it is the voice of a person
        soon = timezone.now() + timedelta(days=2)
        transaction.on_commit(lambda: erase_files({name}, soon))
