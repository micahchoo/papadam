"""Turns any sound or video that ffmpeg can read into HLS streams."""

from __future__ import annotations

import asyncio
import json
import os
import re
import subprocess
from array import array
from dataclasses import dataclass
from itertools import pairwise
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Sequence

_AUDIO_RATES = (64_000, 128_000, 256_000)
# Short side of the picture, and the bit rate for it
_VIDEO_SIZES = ((240, "250k"), (360, "800k"), (480, "1400k"), (720, "2800k"))
# For this side and below, every phone of the last fifteen years can keep up
_OLD_PHONE = 240


MAIN_PLAYLIST = "main.m3u8"


class ConversionError(Exception):
    """The file cannot be read or converted."""


@dataclass(frozen=True)
class Source:
    has_video: bool
    has_audio: bool
    short_side: int
    # None when the file does not say: a browser that records does not know it
    audio_rate: int | None


def _reason(stderr: bytes) -> str:
    """The end of what ffmpeg said. It names its source, and the signed link to a
    file is a key: half of one, after the cut, would still show the signature."""
    said = re.sub(r"https?://\S+", "<link>", stderr.decode(errors="replace"))
    return said.strip()[-500:]


async def probe(url: str) -> Source:
    process = await asyncio.create_subprocess_exec(
        "ffprobe", "-v", "error",
        "-show_entries", "stream=codec_type,width,height,bit_rate",
        "-of", "json", url,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )
    stdout, stderr = await process.communicate()
    if process.returncode != 0:
        raise ConversionError(_reason(stderr))
    streams = json.loads(stdout).get("streams", [])
    video = next((s for s in streams if s.get("codec_type") == "video"), None)
    audio = next((s for s in streams if s.get("codec_type") == "audio"), None)
    rate = str((audio or {}).get("bit_rate", ""))
    return Source(
        has_video=video is not None,
        has_audio=audio is not None,
        short_side=min(video["width"], video["height"]) if video else 0,
        audio_rate=int(rate) if rate.isdigit() else None,
    )


def output_of(command: list[str], timeout: int = 300) -> str:
    done = subprocess.run(  # noqa: S603 — a fixed program, and paths of our own
        command, capture_output=True, timeout=timeout, check=False
    )
    if done.returncode != 0:
        raise ConversionError(_reason(done.stderr))
    return done.stdout.decode()


def cut(path: str, start: float | None, end: float | None, out: str) -> None:
    """Copy the part from *start* to *end* to *out*, without a loss of quality."""
    show = ["-select_streams", "V", "-show_entries", "stream=index", "-of", "csv=p=0"]
    has_video = bool(output_of(["ffprobe", "-v", "error", *show, path]).strip())
    place = [
        *(["-ss", str(start)] if start else []),
        *(["-to", str(end)] if end else []),
    ]
    # Before -i, the copy begins at the last full picture: a moment early, but it
    # shows. After -i it is exact, which sound allows: each packet stands alone.
    source = [*place, "-i", path] if has_video else ["-i", path, *place]
    streams = ["-map", "0:V?", "-map", "0:a?", "-c", "copy"]
    output_of(["ffmpeg", "-v", "error", "-y", *source, *streams, out])
    if not os.path.getsize(out):
        raise ConversionError("Nothing is left.")


def _audio_rates(source: Source) -> list[int]:
    """Never more than the original has, but always one: speech from an old
    phone has far less than the lowest rate."""
    if source.audio_rate is None:
        return list(_AUDIO_RATES[:2])
    fitting = [rate for rate in _AUDIO_RATES if rate <= source.audio_rate]
    return fitting or [_AUDIO_RATES[0]]


def _scale(short_side: int) -> str:
    """Keep the shape of the picture, also of a phone that was held upright.
    -2 is "the matching even number", which the codec needs."""
    return f"scale=w='if(gt(iw,ih),-2,{short_side})':h='if(gt(iw,ih),{short_side},-2)'"


async def _run(url: str, outputs: Sequence[str]) -> None:
    process = await asyncio.create_subprocess_exec(
        "ffmpeg", "-nostdin", "-v", "error", "-y", "-i", url, *outputs,
        stderr=asyncio.subprocess.PIPE,
    )
    try:
        _, stderr = await process.communicate()
    finally:
        # Its job was stopped or had no more time: nobody waits for the result
        if process.returncode is None:
            process.kill()
            await process.wait()
    if process.returncode != 0:
        raise subprocess.CalledProcessError(
            process.returncode or 1, "ffmpeg", stderr=_reason(stderr)
        )


async def sound_shape(url: str, bars: int = 200) -> list[int]:
    """How loud each part is, from 0 to 100. Empty when the file has no sound."""
    rate, window = 4000, 200  # one look in each twentieth of a second
    process = await asyncio.create_subprocess_exec(
        "ffmpeg", "-nostdin", "-v", "error", "-i", url,
        "-map", "0:a:0?", "-ac", "1", "-ar", str(rate), "-f", "s16le", "-",
        stdout=asyncio.subprocess.PIPE,
        # Not a pipe: a full one that nobody reads would stop the program
        stderr=asyncio.subprocess.DEVNULL,
    )  # fmt: skip
    assert process.stdout is not None
    peaks: list[int] = []
    more = True
    while more:
        try:
            part = await process.stdout.readexactly(window * 2)
        except asyncio.IncompleteReadError as end:
            part, more = end.partial[: len(end.partial) // 2 * 2], False
        if part:
            samples = array("h", part)
            peaks.append(max(max(samples), -min(samples)))
    code = await process.wait()
    if code != 0 and not peaks and (await probe(url)).has_audio:
        raise subprocess.CalledProcessError(code, "ffmpeg")
    if not peaks:
        return []
    bars = min(bars, len(peaks))
    loudest = max(peaks) or 1
    edges = [i * len(peaks) // bars for i in range(bars + 1)]
    return [
        max(peaks[a:b]) * 100 // loudest
        for a, b in pairwise(edges)
    ]


def _hls(playlist: str) -> list[str]:
    return ["-hls_time", "10", "-hls_list_size", "0", "-f", "hls", playlist]


def _write_main(folder: str, streams: list[tuple[str, int, str]]) -> None:
    """List all streams in one playlist: the player takes what the network allows.

    Each stream is its playlist, its bits per second, and more about it."""
    lines = ["#EXTM3U", "#EXT-X-VERSION:3"]
    for playlist, bandwidth, more in streams:
        # The packets around the sound and the picture need about a tenth more
        lines.append(f"#EXT-X-STREAM-INF:BANDWIDTH={bandwidth * 11 // 10}{more}")
        lines.append(playlist)
    with open(os.path.join(folder, MAIN_PLAYLIST), "w") as main:
        main.write("\n".join(lines) + "\n")


def _audio_output(rate: int) -> list[str]:
    return ["-vn", "-c:a", "aac", "-b:a", f"{rate // 1000}k"]


def _video_output(short_side: int, rate: str) -> list[str]:
    """*rate* is the most that a busy picture may use. A quiet one needs less."""
    small = short_side <= _OLD_PHONE
    # "baseline" is the simplest way to store a picture: a weak chip can draw it
    simple = ["-profile:v", "baseline", "-level", "3.0", "-fpsmax", "25"]
    return [
        "-vf", _scale(short_side - short_side % 2),
        *(simple if small else []),
        # Old phones cannot show the 10-bit colours of new ones
        "-c:v", "libx264", "-pix_fmt", "yuv420p",
        "-crf", "23", "-maxrate", rate, "-bufsize", f"{2 * int(rate.rstrip('k'))}k",
        # The same cuts in every size, so that the player can change between them
        "-sc_threshold", "0", "-force_key_frames", "expr:gte(t,n_forced*2)",
        "-c:a", "aac", "-b:a", "64k" if small else "128k",
    ]  # fmt: skip


async def audio_streams(url: str, folder: str) -> None:
    """Write stream_<rate>.m3u8 into *folder* for each rate that makes sense."""
    source = await probe(url)
    if not source.has_audio:
        raise ConversionError("no sound in this file")
    outputs: list[str] = []
    streams: list[tuple[str, int, str]] = []
    for rate in _audio_rates(source):
        playlist = f"stream_{rate // 1000}k.m3u8"
        outputs += [*_audio_output(rate), *_hls(os.path.join(folder, playlist))]
        streams.append((playlist, rate, ',CODECS="mp4a.40.2"'))
    await _run(url, outputs)
    _write_main(folder, streams)


async def video_streams(url: str, folder: str) -> None:
    """Write stream_<rate>.m3u8 into *folder* for each size up to the original."""
    source = await probe(url)
    if not source.has_video:
        raise ConversionError("no picture in this file")
    sizes = [size for size in _VIDEO_SIZES if size[0] <= source.short_side]
    outputs: list[str] = []
    streams: list[tuple[str, int, str]] = []
    for short_side, rate in sizes or [(source.short_side, _VIDEO_SIZES[0][1])]:
        playlist = f"stream_{rate}.m3u8"
        outputs += [
            *_video_output(short_side, rate),
            *_hls(os.path.join(folder, playlist)),
        ]
        sound = 64_000 if short_side <= _OLD_PHONE else 128_000
        streams.append((playlist, int(rate.rstrip("k")) * 1000 + sound, ""))
    await _run(url, outputs)
    _write_main(folder, streams)


async def one_audio_stream(url: str, playlist: str) -> None:
    source = await probe(url)
    if not source.has_audio:
        raise ConversionError("no sound in this file")
    await _run(url, [*_audio_output(_audio_rates(source)[-1]), *_hls(playlist)])


async def one_video_stream(url: str, playlist: str) -> None:
    source = await probe(url)
    if not source.has_video:
        raise ConversionError("no picture in this file")
    # One size only, so it must suit an old phone too
    size = min(source.short_side, 480)
    await _run(url, [*_video_output(size, "900k"), *_hls(playlist)])
