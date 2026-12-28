"""Clean, hidden and short versions of a sound, measured and not believed."""

import subprocess
import sys
from array import array

import pytest

from papadapi.common.ffmpeg import ConversionError
from papadapi.common.sound_tools import clean, disguise, short_part

RATE = 8000


def ffmpeg(*args):
    subprocess.run(["ffmpeg", "-v", "error", "-y", *args], check=True, timeout=60)


def samples(path):
    raw = subprocess.run(
        ["ffmpeg", "-v", "error", "-i", str(path), "-ac", "1", "-ar", str(RATE),
         "-f", "s16le", "-"], capture_output=True, check=True, timeout=60,
    ).stdout  # fmt: skip
    found = array("h", raw)
    if sys.byteorder == "big":
        found.byteswap()
    return found


def loudness(sound, start, end):
    part = sound[int(start * RATE) : int(end * RATE)]
    return (sum(s * s for s in part) / len(part)) ** 0.5


def pitch(sound, at):
    """The strongest repetition between 70 and 400 Hz, in Hz."""
    part = sound[int(at * RATE) : int(at * RATE) + 800]
    fits = {
        lag: sum(a * b for a, b in zip(part, part[lag:], strict=False))
        for lag in range(RATE // 400, RATE // 70)
    }
    return RATE / max(fits, key=fits.__getitem__)


# A voice: many overtones, and a melody that rises from 120 to 240 Hz in 4 seconds
VOICE = "+".join(f"{1 / n:.2f}*sin(2*PI*{n}*(120*t+15*t*t))" for n in range(1, 12))


@pytest.fixture
def voice(tmp_path):
    path = tmp_path / "voice.wav"
    ffmpeg("-f", "lavfi", "-i", f"aevalsrc=0.15*({VOICE}):d=4:s=22050", str(path))
    return path


def test_the_melody_of_a_hidden_voice_is_gone_and_its_length_stays(voice, tmp_path):
    before = samples(voice)
    assert pitch(before, 3.5) > 1.5 * pitch(before, 0.5), "the test voice must rise"
    out = tmp_path / "out.m4a"
    disguise(str(voice), str(out))
    after = samples(out)
    assert pitch(after, 3.5) == pytest.approx(pitch(after, 0.5), rel=0.03)
    assert len(after) == pytest.approx(len(before), rel=0.05)
    assert loudness(after, 1, 3) > 0.2 * loudness(before, 1, 3)


def test_a_hidden_voice_carries_no_words_about_the_person(voice, tmp_path):
    named = tmp_path / "named.mp3"
    ffmpeg("-i", str(voice), "-metadata", "artist=Sita", str(named))
    out = tmp_path / "out.m4a"
    disguise(str(named), str(out))
    assert b"Sita" in named.read_bytes()
    assert b"Sita" not in out.read_bytes()


@pytest.mark.parametrize("volume", [1, 0.05])
def test_noise_goes_and_the_voice_stays_also_when_it_is_quiet(voice, tmp_path, volume):
    """The voice speaks from second 2 to 6. Wind, hum and hiss go on all the time."""
    noisy, out = tmp_path / "noisy.wav", tmp_path / "out.m4a"
    ffmpeg(
        "-i", str(voice),
        "-f", "lavfi", "-i", "sine=f=50:d=8,volume=0.8",
        "-f", "lavfi", "-i", "anoisesrc=c=brown:d=8:a=0.1:seed=1",
        "-f", "lavfi", "-i", "anoisesrc=c=white:d=8:a=0.01:seed=2",
        "-filter_complex",
        "[0]adelay=2000,apad=whole_dur=8[v];"
        f"[v][1][2][3]amix=4:normalize=0,volume={volume}",
        "-ar", "22050", "-ac", "1", str(noisy),
    )  # fmt: skip
    clean(str(noisy), str(out))
    before, after = samples(noisy), samples(out)
    assert loudness(after, 0.5, 1.5) < 0.25 * loudness(before, 0.5, 1.5)
    assert loudness(after, 3, 5) > 0.5 * loudness(before, 3, 5)


def test_a_silent_file_can_be_cleaned_too(tmp_path):
    silent, out = tmp_path / "s.wav", tmp_path / "out.m4a"
    ffmpeg("-f", "lavfi", "-i", "anullsrc=r=22050:cl=mono", "-t", "2", str(silent))
    clean(str(silent), str(out))
    assert loudness(samples(out), 0.5, 1.5) < 2


@pytest.mark.parametrize(("size", "video"), [(None, False), ("641x361", True)])
def test_a_short_part_has_the_right_length(voice, tmp_path, size, video):
    source, out = voice, tmp_path / ("out.mp4" if video else "out.m4a")
    if video:
        source = tmp_path / "v.mkv"
        film = f"testsrc=s={size}:d=4:r=10"
        ffmpeg("-i", str(voice), "-f", "lavfi", "-i", film, "-c:v", "ffv1", str(source))
    short_part(str(source), 1, 2, str(out), video=video)
    assert len(samples(out)) / RATE == pytest.approx(2, abs=0.15)
    with pytest.raises(ConversionError):
        short_part(str(source), 50, 2, str(out), video=video)
