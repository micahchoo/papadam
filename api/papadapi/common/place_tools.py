"""Blank the place in a video or in the photo of an iPhone.

Only the bytes that hold the place change, and the file keeps its length. So there is no
new compression, and a film of two hours takes no longer than a short one.

Not found here: the track of a sports camera that writes the place each second.
"""

from __future__ import annotations

import re
import struct
from typing import TYPE_CHECKING, BinaryIO

if TYPE_CHECKING:
    from collections.abc import Iterator

# The part with the details is a few MB, also in a long film. Larger is not one of ours.
_MOST = 64 * 1024 * 1024
_FOLDERS = {b"moov", b"trak", b"udta"}
# +12.9716+077.5946+920.0/
_PLACE = re.compile(rb"[+-]\d{1,3}\.\d+[+-]\d{1,3}\.\d+(?:[+-]\d+(?:\.\d+)?)?")
_PHOTOS = {b"heic", b"heix", b"heim", b"heis", b"mif1", b"msf1", b"avif"}
_GPS = 0x8825
_SIZES = {1: 1, 2: 1, 3: 2, 4: 4, 5: 8, 6: 1, 7: 1, 8: 2, 9: 4, 10: 8, 11: 4, 12: 8}

# Where in the file, and the new bytes
Change = tuple[int, bytes]


def place_changes(file: BinaryIO) -> list[Change]:
    """What to write over; empty when the file holds no place that we can find."""
    file.seek(0)
    start = file.read(12)
    # An old film of an Apple computer starts with another part
    if start[4:8] not in (b"ftyp", b"moov", b"mdat", b"wide", b"free", b"skip"):
        return []
    if start[4:8] == b"ftyp" and start[8:12] in _PHOTOS:
        file.seek(0)
        return _in_photo(file.read(_MOST))
    changes = []
    for at, size in _top_parts(file):
        file.seek(at)
        part = bytearray(file.read(size))
        clean = bytearray(part)
        _blank_film(clean, 0, len(clean))
        if clean != part:
            changes.append((at, bytes(clean)))
    return changes


def _top_parts(file: BinaryIO) -> Iterator[tuple[int, int]]:
    end = file.seek(0, 2)
    at = 0
    while at + 8 <= end:
        file.seek(at)
        head = file.read(16)
        size, kind = struct.unpack(">I4s", head[:8])
        if size == 1 and len(head) == 16:
            size = struct.unpack(">Q", head[8:])[0]
        elif size == 0:
            size = end - at
        if size < 8 or at + size > end:
            return
        if kind == b"moov" and size <= _MOST:
            yield at, size
        at += size


def _blank_film(data: bytearray, start: int, end: int) -> None:
    """Parts lie in parts: each has its size, its kind, and then what it holds."""
    at = start
    while at + 8 <= end:
        size, kind = struct.unpack(">I4s", data[at : at + 8])
        if size < 8 or at + size > end:
            return
        inside = at + 8
        if kind in _FOLDERS:
            _blank_film(data, inside, at + size)
        elif kind in (b"\xa9xyz", b"loci"):
            data[at + 4 : inside] = b"free"  # a player skips it
            data[inside : at + size] = bytes(size - 8)
        elif kind == b"meta":
            data[inside : at + size] = _PLACE.sub(
                lambda m: re.sub(rb"\d", b"0", m[0]), bytes(data[inside : at + size])
            )
        at += size


def _in_photo(data: bytes) -> list[Change]:
    changes = []
    for found in re.finditer(rb"Exif\x00\x00(?=II\*\x00|MM\x00\*)", data):
        changes += _in_details(data, found.end())
    return changes


def _in_details(data: bytes, start: int) -> list[Change]:
    """The details of a photo are lists; one entry of the first points to the place."""
    order = "<" if data[start : start + 2] == b"II" else ">"

    def number(at: int, kind: str) -> int:
        return int(struct.unpack_from(order + kind, data, start + at)[0])

    def entries(at: int) -> Iterator[tuple[int, int]]:
        for n in range(number(at, "H")):
            yield number(at + 2 + 12 * n, "H"), at + 2 + 12 * n

    changes: list[Change] = []
    try:
        for tag, entry in entries(number(4, "I")):
            if tag != _GPS:
                continue
            place = number(entry + 8, "I")
            for _, one in entries(place):
                length = _SIZES.get(number(one + 2, "H"), 1) * number(one + 4, "I")
                value = start + number(one + 8, "I")
                if length > 4 and value + length <= len(data):
                    changes.append((value, bytes(length)))
            changes.append((start + place, bytes(2 + 12 * number(place, "H"))))
    except struct.error:  # cut off, or no such list
        return []
    return [(at, new) for at, new in changes if at + len(new) <= len(data)]
