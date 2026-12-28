"""Take the place out of a photo or a video before it is stored, and more of a photo.

A phone writes into each photo where it was taken. Whoever can open the photo
can read that, and find the house of the person who told a story.
"""

from __future__ import annotations

import io
import shutil
from typing import TYPE_CHECKING, BinaryIO, cast

from django.core.files.base import ContentFile
from django.core.files.uploadedfile import TemporaryUploadedFile
from PIL import Image, ImageOps

from papadapi.common.place_tools import place_changes

if TYPE_CHECKING:
    from collections.abc import Callable

    from django.core.files import File

    from papadapi.common.place_tools import Change

_WIDEST = 1200
# A list shows a photo at most 80 wide, and a good phone has 3 points for each
_SQUARE = 240
_ORIENTATION = 0x0112
# What a program needs to show the picture correctly. Nothing else stays.
_NEEDED = ("icc_profile", "transparency", "gamma", "dpi")
_HARMLESS = {
    *_NEEDED, "jfif", "jfif_version", "jfif_unit", "jfif_density", "progressive",
    "progression", "adobe", "adobe_transform", "interlace", "aspect", "srgb",
    "loop", "background", "timestamp", "duration", "chromaticity",
}  # fmt: skip


def without_place(file: File) -> File:
    """Return *file*, or a copy without its place when a photo or a video has one.

    Of most photos the other details go as well, such as the phone.
    """
    try:
        file.seek(0)
        with Image.open(file) as photo:
            clean = _clean(photo)
    except (OSError, ValueError, SyntaxError, Image.DecompressionBombError):
        clean = None  # not a photo, or a broken one
    if clean:
        return ContentFile(clean, file.name)
    changes = place_changes(cast("BinaryIO", file))
    file.seek(0)
    return _changed(file, changes) if changes else file


def _changed(file: File, changes: list[Change]) -> File:
    """In a copy: the file can be one that we may only read."""
    copy = TemporaryUploadedFile(file.name or "", None, file.size, None)
    shutil.copyfileobj(file, copy)
    for at, new in changes:
        copy.seek(at)
        copy.write(new)
    copy.flush()
    copy.seek(0)
    return copy


def small_photo(file: File, widest: int = _WIDEST) -> bytes | None:
    """An upright JPEG of at most 1200 points with no details; None if it is no photo.

    WhatsApp leaves out a picture of more than about 600 KB.
    """

    def fit(photo: Image.Image) -> Image.Image:
        photo.thumbnail((widest, widest))
        return photo

    return _jpeg(file, fit)


def square_photo(file: File) -> bytes | None:
    """The middle of a photo, for a list; None if it is no photo."""

    def cut(photo: Image.Image) -> Image.Image:
        side = min(_SQUARE, *photo.size)
        return ImageOps.fit(photo, (side, side))

    return _jpeg(file, cut)


def _jpeg(file: File, change: Callable[[Image.Image], Image.Image]) -> bytes | None:
    """Upright and with no details."""
    out = io.BytesIO()
    try:
        file.seek(0)
        with Image.open(file) as photo:
            upright = ImageOps.exif_transpose(photo).convert("RGB")
            change(upright).save(out, "JPEG", quality=80)
    except (OSError, ValueError, SyntaxError, Image.DecompressionBombError):
        return None
    return out.getvalue()


def _clean(photo: Image.Image) -> bytes | None:
    kind = photo.format
    if kind not in ("JPEG", "MPO", "PNG", "WEBP") or (
        kind != "MPO" and getattr(photo, "is_animated", False)
    ):
        return None
    photo.load()  # the text of a PNG can come after the picture
    turned = photo.getexif().get(_ORIENTATION, 1)
    if kind != "MPO" and not set(photo.info) - _HARMLESS:
        return None
    photo.info = {k: v for k, v in photo.info.items() if k in _NEEDED}
    options: dict[str, object] = {}
    if turned != 1:
        exif = Image.Exif()
        exif[_ORIENTATION] = turned
        options["exif"] = exif.tobytes()
    if kind == "JPEG":
        options["quality"] = "keep"  # the same compression again: no visible loss
    elif kind == "MPO":  # a photo with a second one inside, which goes too
        kind, options["quality"] = "JPEG", 95
    elif kind == "WEBP":
        options["quality"] = 95
    if "icc_profile" in photo.info:
        options["icc_profile"] = photo.info["icc_profile"]
    out = io.BytesIO()
    photo.save(out, kind, **options)
    return out.getvalue()
