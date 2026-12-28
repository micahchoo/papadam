"""Take the place and the phone out of a photo before it is stored.

A phone writes into each photo where it was taken. Whoever can open the photo
can read that, and find the house of the person who told a story.
"""

from __future__ import annotations

import io
from typing import TYPE_CHECKING

from django.core.files.base import ContentFile
from PIL import Image, ImageOps

if TYPE_CHECKING:
    from django.core.files import File

_WIDEST = 1200
_ORIENTATION = 0x0112
# What a program needs to show the picture correctly. Nothing else stays.
_NEEDED = ("icc_profile", "transparency", "gamma", "dpi")
_HARMLESS = {
    *_NEEDED, "jfif", "jfif_version", "jfif_unit", "jfif_density", "progressive",
    "progression", "adobe", "adobe_transform", "interlace", "aspect", "srgb",
    "loop", "background", "timestamp", "duration", "chromaticity",
}  # fmt: skip


def without_place(file: File) -> File:
    """Return *file*, or a copy without its details when it is a photo with some."""
    try:
        file.seek(0)
        with Image.open(file) as photo:
            clean = _clean(photo)
    except (OSError, ValueError, SyntaxError, Image.DecompressionBombError):
        clean = None  # not a photo, or a broken one
    file.seek(0)
    return ContentFile(clean, file.name) if clean else file


def small_photo(file: File, widest: int = _WIDEST) -> bytes | None:
    """An upright JPEG of at most 1200 points with no details; None if it is no photo.

    WhatsApp leaves out a picture of more than about 600 KB.
    """
    out = io.BytesIO()
    try:
        file.seek(0)
        with Image.open(file) as photo:
            small = ImageOps.exif_transpose(photo).convert("RGB")
            small.thumbnail((widest, widest))
            small.save(out, "JPEG", quality=80)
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
