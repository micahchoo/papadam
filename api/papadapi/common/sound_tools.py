"""New versions of a sound: with less noise, with a hidden voice, or a short part.

The numbers come from tests with speech: see tests/test_sound_tools.py.
"""

from __future__ import annotations

import re
import subprocess
from typing import TYPE_CHECKING

from papadapi.common.ffmpeg import ConversionError, output_of

if TYPE_CHECKING:
    from collections.abc import Iterable

_HOUR = 3600
# Nothing about the phone, the place or the person goes along
_SPEECH = ["-map_metadata", "-1", "-c:a", "aac", "-b:a", "96k", "-ac", "1"]
_WEB = ["-movflags", "+faststart"]

# Wind is below 90 Hz. Hum is 50 Hz and its doubles; voices do not miss them.
_NO_RUMBLE = (
    "highpass=f=90,highpass=f=90,"
    "bandreject=f=100:width_type=h:w=6,bandreject=f=150:width_type=h:w=6"
)
# Lower and longer throat, then every wave set to the same phase. The second
# step takes the melody of the voice away: nobody can compute it back, which a
# lower voice alone would allow.
_ROBOT = (
    "aformat=channel_layouts=mono,aresample=22050,"
    "asetrate=17640,aresample=22050,atempo=1.25,"
    "afftfilt=real='hypot(re,im)*cos(0)':imag='hypot(re,im)*sin(0)'"
    ":win_size=512:overlap=0.75"
)


def _noise_level(path: str) -> float:
    """How loud the quietest moment is, in dB below the loudest possible sound."""
    look = f"{_NO_RUMBLE},astats=length=0.2:measure_perchannel=none"
    command = ["ffmpeg", "-nostdin", "-v", "info", "-i", path, "-vn", "-af", look]
    said = subprocess.run(  # noqa: S603 — a fixed program, and paths of our own
        [*command, "-f", "null", "-"],
        capture_output=True, text=True, timeout=_HOUR, check=False,
    ).stderr  # fmt: skip
    found = re.search(r"RMS trough dB: (-?[\d.]+)", said)
    # Silence has no number. Then there is no noise to take away.
    return float(found[1]) if found else -80.0


def clean(path: str, out: str) -> None:
    """Less wind and hum. A quiet voice stays: the noise is measured first."""
    level = min(max(_noise_level(path) + 5, -80), -20)
    sound = f"{_NO_RUMBLE},afftdn=nr=12:nf={level:.0f}"
    _make(path, out, ["-af", sound])


def disguise(path: str, out: str) -> None:
    """Nobody can know the voice again. The words, and any names, stay."""
    _make(path, out, ["-af", _ROBOT])


def _make(path: str, out: str, how: list[str]) -> None:
    command = ["ffmpeg", "-nostdin", "-v", "error", "-y", "-i", path]
    sound = ["-vn", "-map", "0:a:0", *how, *_SPEECH, *_WEB]
    output_of([*command, *sound, out], timeout=_HOUR)


# As loud as a radio station wants it (EBU R 128), and a breath between two
_ON_AIR = "loudnorm=I=-23:TP=-2:LRA=11,aresample=48000,apad=pad_dur=1"


def join(paths: Iterable[str], folder: str, out: str) -> None:
    """One MP3 file for a radio station; each part is equally loud.

    *paths* can be a generator: it needs only one original on the disk at a time.
    """
    command = ["ffmpeg", "-nostdin", "-v", "error", "-y"]
    parts = []
    for number, path in enumerate(paths):
        part = f"{number}.flac"
        how = ["-vn", "-map", "0:a:0", "-af", _ON_AIR, "-ac", "2", "-sample_fmt", "s16"]
        output_of([*command, "-i", path, *how, f"{folder}/{part}"], timeout=_HOUR)
        parts.append(part)
    with open(f"{folder}/parts.txt", "w") as table:
        table.writelines(f"file '{part}'\n" for part in parts)
    source = ["-f", "concat", "-i", f"{folder}/parts.txt", "-map_metadata", "-1"]
    output_of([*command, *source, "-c:a", "libmp3lame", "-b:a", "192k", out], _HOUR)


# At most 480 on the short side, and even, which the codec needs
_SMALL = (
    "scale=w='if(gt(iw,ih),-2,min(480,iw))':h='if(gt(iw,ih),min(480,ih),-2)',"
    "scale=trunc(iw/2)*2:trunc(ih/2)*2"
)


def short_part(url: str, start: float, length: float, out: str, *, video: bool) -> None:
    """A small file that every phone and every chat app can play."""
    streams = ["-vn", "-map", "0:a:0"]
    if video:
        streams = ["-map", "0:v:0", "-map", "0:a:0?", "-vf", _SMALL, "-c:v", "libx264"]
        streams += ["-preset", "veryfast", "-crf", "26", "-pix_fmt", "yuv420p"]
    place = ["-ss", str(start), "-t", str(length)]
    command = ["ffmpeg", "-nostdin", "-v", "error", "-y", *place, "-i", url]
    output_of([*command, *streams, *_SPEECH, *_WEB, out], timeout=100)
    # A start after the end gives a file without any sound in it
    show = ["-show_entries", "format=duration", "-of", "csv=p=0"]
    made = output_of(["ffprobe", "-v", "error", *show, out]).strip()
    if not re.fullmatch(r"[\d.]+", made) or float(made) <= 0:
        raise ConversionError("Nothing is left.")
