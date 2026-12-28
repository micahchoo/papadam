"""Cut the start and the end off a file before it becomes a recording."""

from __future__ import annotations

import math
import os
import subprocess
import tempfile
from typing import TYPE_CHECKING

from django.core.files.uploadedfile import TemporaryUploadedFile
from rest_framework.exceptions import ValidationError

from papadapi.common.ffmpeg import ConversionError, cut

if TYPE_CHECKING:
    from django.core.files.uploadedfile import UploadedFile


def _seconds(value: object) -> float | None:
    if value in (None, ""):
        return None
    try:
        seconds = float(str(value))
    except ValueError:
        seconds = math.nan
    if not math.isfinite(seconds) or seconds < 0:
        raise ValidationError({"cut": "A cut is a number of seconds."})
    return seconds


def cut_file(file: UploadedFile, start: object, end: object) -> UploadedFile:
    """The same kind of file, with only the part between *start* and *end*."""
    first, last = _seconds(start), _seconds(end)
    if last is not None and last <= (first or 0):
        raise ValidationError({"cut": "The end is before the start."})
    ending = os.path.splitext(file.name or "")[1][:10]
    with tempfile.TemporaryDirectory() as folder:
        whole, part = f"{folder}/whole{ending}", f"{folder}/part{ending}"
        with open(whole, "wb") as out:
            out.writelines(file.chunks())
        try:
            cut(whole, first, last, part)
        except (ConversionError, OSError, subprocess.TimeoutExpired) as exc:
            raise ValidationError({"cut": "This file cannot be cut."}) from exc
        size = os.path.getsize(part)
        result = TemporaryUploadedFile(file.name or "", file.content_type, size, None)
        with open(part, "rb") as made:
            for piece in iter(lambda: made.read(1 << 20), b""):
                result.write(piece)
    result.seek(0)
    return result
