"""Hide parts of a photo or a video for ever.

Each part becomes nine colours that run into each other. A finer blur keeps
enough of a face to know it again, above all in a video, where each picture
adds a little.
"""

from __future__ import annotations

import math
import os
import tempfile
from typing import NamedTuple

from PIL import Image, ImageOps

from papadapi.common.ffmpeg import ConversionError, output_of

_HOUR = 3600
MOST_AREAS = 30


class Area(NamedTuple):
    """A place in percent of the picture, and in a video from when until when."""

    x: float
    y: float
    w: float
    h: float
    start: float | None = None
    end: float | None = None

    def pixels(self, width: int, height: int) -> tuple[int, int, int, int]:
        """Left, top, width and height; rounded so that it never gets smaller."""
        left = min(math.floor(width * self.x / 100), width - 1)
        top = min(math.floor(height * self.y / 100), height - 1)
        right = min(max(math.ceil(width * (self.x + self.w) / 100), left + 1), width)
        low = min(max(math.ceil(height * (self.y + self.h) / 100), top + 1), height)
        return left, top, right - left, low - top


def read_areas(raw: object) -> list[Area] | None:
    """None when something is wrong: a face that stays visible is the worst case."""
    if not isinstance(raw, list) or not 0 < len(raw) <= MOST_AREAS:
        return None
    areas = []
    for row in raw:
        if not isinstance(row, dict):
            return None
        found = [_number(row.get(key)) for key in ("x", "y", "w", "h")]
        place = [n for n in found if n is not None]
        times = [row.get("start"), row.get("end")]
        start, end = (_number(t) for t in times)
        if len(place) != 4 or any(t is not None and _number(t) is None for t in times):
            return None
        area = Area(place[0], place[1], place[2], place[3], start, end)
        if area.w <= 0 or area.h <= 0 or area.x >= 100 or area.y >= 100:
            return None
        if start is not None and end is not None and end <= start:
            return None
        areas.append(area)
    return areas


def _number(value: object) -> float | None:
    if isinstance(value, bool) or not isinstance(value, int | float):
        return None
    return float(value) if math.isfinite(value) and 0 <= value < 10_000_000 else None


def hide_in_photo(path: str, areas: list[Area], out: str) -> None:
    """An upright JPEG without any details of the phone or the place."""
    try:
        with Image.open(path) as photo:
            made = ImageOps.exif_transpose(photo).convert("RGB")
    except (OSError, ValueError, SyntaxError, Image.DecompressionBombError) as exc:
        raise ConversionError("This is no photo.") from exc
    for area in areas:
        left, top, width, height = area.pixels(*made.size)
        part = made.crop((left, top, left + width, top + height))
        nine = part.resize((3, 3), Image.Resampling.BOX)
        made.paste(
            nine.resize((width, height), Image.Resampling.BILINEAR), (left, top)
        )
    # Not Image.info: a photo can carry a small copy of itself, with the face
    clean = Image.new("RGB", made.size)
    clean.paste(made)
    clean.save(out, "JPEG", quality=92)


def hide_in_video(path: str, areas: list[Area], out: str) -> None:
    width, height = _size(path)
    parts = [a.pixels(width, height) for a in areas]
    names = "".join(f"[p{i}]" for i in range(len(areas)))
    steps = [f"[0:v:0]split={len(areas) + 1}[v0]{names}"]
    for i, (area, (left, top, w, h)) in enumerate(zip(areas, parts, strict=True)):
        steps.append(
            f"[p{i}]crop={w}:{h}:{left}:{top}:exact=1,format=yuv444p,"
            f"scale=3:3:flags=area,scale={w}:{h}:flags=bilinear[b{i}]"
        )
        start, end = area.start or 0, area.end if area.end is not None else 1e9
        steps.append(
            f"[v{i}][b{i}]overlay={left}:{top}:format=yuv444:"
            f"enable='between(t,{start:f},{end:f})'[v{i + 1}]"
        )
    steps.append(f"[v{len(areas)}]scale=trunc(iw/2)*2:trunc(ih/2)*2[out]")
    video = ["-c:v", "libx264", "-preset", "veryfast", "-crf", "21"]
    output_of(
        [
            *("ffmpeg", "-nostdin", "-v", "error", "-y", "-i", path),
            *("-filter_complex", ";".join(steps), "-map", "[out]", "-map", "0:a:0?"),
            *(*video, "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "128k"),
            *("-map_metadata", "-1", "-map_chapters", "-1"),
            *("-movflags", "+faststart", out),
        ],
        timeout=3 * _HOUR,
    )


def _size(path: str) -> tuple[int, int]:
    """As people see it: a phone turns the picture with a note in the file."""
    with tempfile.TemporaryDirectory() as folder:
        first = os.path.join(folder, "first.png")
        look = ["ffmpeg", "-nostdin", "-v", "error", "-i", path, "-map", "0:v:0"]
        output_of([*look, "-frames:v", "1", first], timeout=100)
        with Image.open(first) as picture:
            return picture.size
