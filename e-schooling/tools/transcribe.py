"""Turning a recording into text that still knows what minute it came from.

`ingest_whisper.py` has done this for YouTube since phase B, and it does it well
— what it cannot do is take a file. A recorded class, an audiobook, a podcast
someone downloaded: none of them have a URL for `yt-dlp` to fetch, and those are
exactly the recordings a family already owns.

The mark is `[mm:ss]`, the same one a video gets, and for once that is not a
convention but a fact: Whisper returns the second each phrase starts at. It is
also the only new mark in this project that **opens** — the recording is a file
this service keeps, and `#t=` seeks any browser's audio player straight to it.

Measured on this machine (M4 Pro), `whisper-large-v3-turbo` transcribes about
thirty seconds of speech per second of work: 405 seconds of audio took 13.7. So
a recorded lesson of an hour is roughly two minutes, and a ten-hour audiobook is
twenty.

**Those twenty minutes are why this splits the audio first.** mlx_whisper writes
nothing until it has finished — its progress lines look live and arrive in one
burst at the end, which was measured before relying on it — so a single call is
twenty minutes of silence that cannot be cancelled either. Cutting the audio into
ten-minute pieces costs a fraction of a second with ffmpeg (0.28 s for a 6.75
minute file) and buys both: a line of progress per piece, and a place for a
cancelled task to notice, which is how stopping works everywhere else here.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import urllib.error
import urllib.request
import uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import marks  # noqa: E402
import repetition  # noqa: E402
from progress import Reporter, print_progress  # noqa: E402

MODEL = "mlx-community/whisper-large-v3-turbo"

#: Where transcription happens, **decided on its own**, like the embeddings and
#: for the same reason, learned the hard way: each capability picks its provider.
#: Groq serves Whisper and does not serve embeddings; another provider may be the
#: other way round.
#:
#: Without this, transcription runs with MLX on the machine — which is Apple
#: Silicon only, and is the project's last tie to a Mac. With this, any
#: OpenAI-shaped endpoint that serves Whisper.
TRANSCRIBE_URL = (os.environ.get("ESCHOOLING_TRANSCRIBE_URL") or "").rstrip("/")
TRANSCRIBE_KEY = os.environ.get("ESCHOOLING_TRANSCRIBE_KEY") or ""

#: The same model that runs locally, under the name the hosted providers use.
#: The same weights: changing where it runs should not change what is heard.
TRANSCRIBE_MODEL = os.environ.get("ESCHOOLING_TRANSCRIBE_MODEL") or "whisper-large-v3-turbo"

#: The same weights, on the CPU, for the machine that is not a Mac and does not
#: want another account. It is the third path, and it exists because the other
#: two left Windows out: MLX is Apple Silicon only and an endpoint is one more key.
#:
#: `int8` and not `float32` because it halves the memory, with a loss of
#: precision below the model's own margin of error.
CPU_MODEL = os.environ.get("ESCHOOLING_CPU_WHISPER_MODEL") or "large-v3-turbo"

#: What it runs on. `auto` uses the GPU if there is an NVIDIA one and the CPU
#: otherwise, which is the right answer without asking anybody anything.
#:
#: The difference is not a matter of degree: the same `large-v3-turbo` runs at
#: about 3 times real time on a processor and at tens of times on a graphics
#: card. An hour of recording goes from twenty minutes to one or two.
LOCAL_DEVICE = (os.environ.get("ESCHOOLING_WHISPER_DEVICE") or "auto").strip().lower()

#: `int8` on the CPU because it halves the memory with no measurable penalty,
#: and `float16` on the GPU because there memory is plentiful and precision is
#: free.
LOCAL_COMPUTE = os.environ.get("ESCHOOLING_WHISPER_COMPUTE") or ""

#: Loaded once. It is about 1.6 GB of weights: loading it per piece would turn
#: an hour-long recording into six loads of the same model.
_cpu_model = None

#: Against Whisper's repetition loops at the source, on the one path whose
#: options could be checked against the library installed (faster-whisper
#: 1.2.1). Without the previous window's text as its prompt, a loop cannot feed
#: the next thirty seconds; with the silences filtered out first, there is less
#: of what starts one — a pause, music, the end of the recording. faster-whisper
#: puts the timestamps back on the original timeline after the filter, so the
#: marks do not move. Whatever still loops is cut in `positions()`, on all three
#: paths.
LOOP_OPTIONS = {"condition_on_previous_text": False, "vad_filter": True}

#: How long a piece is. Long enough that Whisper keeps its bearings inside one
#: — it uses the previous phrases as context — and short enough that a report
#: arrives every twenty seconds or so at the measured rate.
CHUNK_SECONDS = 600

#: Seconds of audio per second of work, measured rather than hoped: 405 seconds
#: of speech in 13.7. Rounded down, because it is used to tell a family how long
#: they are about to wait and a promise that runs over is worse than one that
#: comes in early.
PER_SECOND = 25

#: Same 500 characters as the video and document loaders, for the same reason:
#: Open Notebook chunks at around 1,600 characters, so a mark every 500 leaves
#: three per chunk and none of them ends up unciteable.
BLOCK_CHARS = 500

#: What Whisper will take. Anything else is refused by name rather than handed
#: over to find out, because finding out costs a download and a model load.
HEARABLE = {
    ".mp3": "audio/mpeg",
    ".m4a": "audio/mp4",
    ".m4b": "audio/mp4",
    ".aac": "audio/aac",
    ".wav": "audio/wav",
    ".flac": "audio/flac",
    ".ogg": "audio/ogg",
    ".opus": "audio/opus",
    ".aiff": "audio/aiff",
    ".mp4": "video/mp4",
    ".mov": "video/quicktime",
    ".m4v": "video/mp4",
    ".mkv": "video/x-matroska",
    ".webm": "video/webm",
}


def available() -> str | None:
    """Why this cannot run, or `None` if it can.

    Said as a sentence rather than as a crash, because both of these are things
    a person installs and neither is something the code can do for them.
    """
    if not shutil.which("ffmpeg"):
        return "ffmpeg is not installed; it is what reads the audio out of a file"
    # Three paths, and one is enough. They are tried in order of measured speed:
    # hosted ~200x real time, MLX ~25x on a Mac, CPU ~3x anywhere.
    if TRANSCRIBE_URL or shutil.which("mlx_whisper") or _cpu_available():
        return None
    return (
        "there is no way to turn audio into text here. Any one of these does it:\n"
        "  · uv sync --extra transcribe   (runs on the CPU, works anywhere, ~3x real time)\n"
        "  · uv tool install mlx-whisper  (only on an Apple Silicon Mac, much faster)\n"
        "  · ESCHOOLING_TRANSCRIBE_URL    (an OpenAI-shaped endpoint serving Whisper)"
    )


def _cuda() -> bool:
    """Whether there is an NVIDIA GPU that CTranslate2 can use.

    The library is asked, and not `nvidia-smi`: what matters is not that there is
    a graphics card, but that **this** stack can talk to it. Inside a container
    without the devices passed through there is a card and there is no CUDA, and
    only whoever is going to use it knows that difference.
    """
    try:
        from ctranslate2 import get_cuda_device_count

        return get_cuda_device_count() > 0
    except Exception:  # noqa: BLE001 - without CUDA the answer is no, not an error
        return False


def _cpu_available() -> bool:
    try:
        import faster_whisper  # noqa: F401
    except ImportError:
        return False
    return True


def seconds_of(path: Path) -> float | None:
    """How long the recording is, or `None` if it has no sound in it.

    Asked before anything else so a silent video, or a file that is not really
    a recording, is refused in a second instead of after a model load.
    """
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-select_streams", "a:0",
         "-show_entries", "format=duration", "-of", "csv=p=0", str(path)],
        capture_output=True, text=True, timeout=120,
    )
    text = (out.stdout or "").strip()
    try:
        length = float(text)
    except ValueError:
        return None
    return length if length > 0 else None


def cut(path: Path, workdir: Path) -> list[Path]:
    """The recording as pieces of `CHUNK_SECONDS`, decoded to what Whisper wants.

    16 kHz mono is what the model resamples to anyway, so doing it here costs
    nothing and makes every input format the same problem.

    **FLAC when it is going to be uploaded, WAV when it is not.** Ten minutes at
    16 kHz is about 19 MB of WAV, and FLAC halves that without losing a sample —
    it is lossless, so the model hears exactly the same audio. A lossy format
    would upload faster and quietly change what gets transcribed, which is the
    kind of hidden variable this project spends its time removing.
    """
    ext = "flac" if TRANSCRIBE_URL else "wav"
    subprocess.run(
        ["ffmpeg", "-y", "-loglevel", "error", "-i", str(path),
         "-ar", "16000", "-ac", "1",
         "-f", "segment", "-segment_time", str(CHUNK_SECONDS),
         str(workdir / f"part_%04d.{ext}")],
        capture_output=True, text=True, timeout=7200, check=True,
    )
    return sorted(workdir.glob(f"part_*.{ext}"))


def _listen_hosted(piece: Path) -> list[dict]:
    """One piece, transcribed away from here. Multipart by hand, as elsewhere."""
    boundary = "----eschooling" + uuid.uuid4().hex
    parts = []
    for key, value in (("model", TRANSCRIBE_MODEL),
                       ("response_format", "verbose_json"),
                       # Without this some providers return only the text and
                       # the timings are lost — and without timings there is no
                       # position marker, the one thing that makes a quote
                       # citable.
                       ("timestamp_granularities[]", "segment")):
        parts.append(
            f"--{boundary}\r\n"
            f'Content-Disposition: form-data; name="{key}"\r\n\r\n{value}\r\n'
            .encode()
        )
    parts.append(
        f"--{boundary}\r\n"
        f'Content-Disposition: form-data; name="file"; filename="{piece.name}"\r\n'
        "Content-Type: application/octet-stream\r\n\r\n".encode()
    )
    parts.append(piece.read_bytes())
    parts.append(f"\r\n--{boundary}--\r\n".encode())

    headers = {"Content-Type": f"multipart/form-data; boundary={boundary}"}
    if TRANSCRIBE_KEY:
        headers["Authorization"] = f"Bearer {TRANSCRIBE_KEY}"
    req = urllib.request.Request(
        f"{TRANSCRIBE_URL}/audio/transcriptions", data=b"".join(parts),
        headers=headers, method="POST",
    )
    try:
        data = json.load(urllib.request.urlopen(req, timeout=1800))
    except urllib.error.HTTPError as e:
        detail = ""
        try:
            detail = (e.read() or b"").decode("utf-8", "replace")[:300].strip()
        except Exception:  # noqa: BLE001 - reading the reason must not break the error
            pass
        hints = {
            401: "the key is not valid; check ESCHOOLING_TRANSCRIBE_KEY",
            402: "the account has no credit left",
            413: f"the piece is too large ({piece.stat().st_size / 1e6:.0f} MB); "
                 "lower CHUNK_SECONDS",
            429: "too many requests; wait a little",
        }
        raise SystemExit(
            f"the transcription provider answered {e.code}"
            + (f": {hints[e.code]}" if e.code in hints else "")
            + (f"\n  it said: {detail}" if detail else "")
        ) from e

    segments = data.get("segments")
    if segments is None:
        # Without timings nothing can be anchored, and a transcript that cannot
        # be cited is no use for what this project does with it.
        raise SystemExit(
            "the provider returned the text without timings, so there are no "
            "position markers and no citation could be checked. It needs an "
            "endpoint that accepts response_format=verbose_json."
        )
    return [
        {"start": float(s["start"]), "text": s["text"].strip()}
        for s in segments
        if s.get("text", "").strip()
    ]


def _listen_cpu(piece: Path) -> list[dict]:
    """One piece, on this machine's processor. Slower, and it always works.

    The model is held between pieces on purpose: it is about 1.6 GB of weights,
    and loading it per piece would turn an hour of recording into six loads of
    the same thing.
    """
    global _cpu_model
    from faster_whisper import WhisperModel

    if _cpu_model is None:
        device = LOCAL_DEVICE
        if device == "auto":
            device = "cuda" if _cuda() else "cpu"
        compute = LOCAL_COMPUTE or ("float16" if device == "cuda" else "int8")
        _cpu_model = WhisperModel(CPU_MODEL, device=device, compute_type=compute)
    segments, _ = _cpu_model.transcribe(str(piece), **LOOP_OPTIONS)
    return [
        {"start": float(s.start), "text": s.text.strip()}
        for s in segments
        if (s.text or "").strip()
    ]


def listen(piece: Path, workdir: Path) -> list[dict]:
    """One piece, as `{start, text}` segments in that piece's own time.

    Three ways in, tried in order of measured speed, and the shape that comes
    out is the same for all three — which is what lets the rest of this file not
    know or care where it happened.
    """
    if TRANSCRIBE_URL:
        return _listen_hosted(piece)
    if not shutil.which("mlx_whisper") and _cpu_available():
        return _listen_cpu(piece)
    # MLX does not get `LOOP_OPTIONS`: its command line only runs on a Mac and
    # was not checked there, and a flag it did not know would stop every
    # recording on this path. Its loops are cut afterwards, like the hosted ones.
    out = subprocess.run(
        ["mlx_whisper", str(piece), "--model", MODEL,
         "--output-format", "json", "--output-dir", str(workdir)],
        capture_output=True, text=True, timeout=7200,
    )
    written = workdir / f"{piece.stem}.json"
    if not written.exists():
        raise RuntimeError(f"whisper: {(out.stderr or out.stdout).strip()[-200:]}")
    data = json.loads(written.read_text())
    written.unlink(missing_ok=True)
    return [
        {"start": float(s["start"]), "text": s["text"].strip()}
        for s in data.get("segments", [])
        if s.get("text", "").strip()
    ]


def into_blocks(segments: list[dict]) -> list[tuple[str, str]]:
    """Phrases grouped into blocks, each marked with the second it starts at.

    Whisper returns a segment every three seconds or so — 117 of them for under
    seven minutes — and a mark that often would be noise in the guide and a poor
    thing to embed besides. The grouping is the video loader's, to the character,
    so a recording and a video anchor the same way.
    """
    out: list[tuple[str, str]] = []
    buffer: list[str] = []
    length = 0
    start = 0.0
    for segment in segments:
        text = segment["text"].replace("\n", " ").strip()
        if not text:
            continue
        if not buffer:
            start = segment["start"]
        buffer.append(text)
        length += len(text) + 1
        if length >= BLOCK_CHARS:
            out.append((marks.of_time(int(start)), " ".join(buffer)))
            buffer, length = [], 0
    if buffer:
        out.append((marks.of_time(int(start)), " ".join(buffer)))
    return out


def positions(path: Path, report: Reporter | None = None) -> list[tuple[str, str]]:
    """A recording as (mark, text), the minute kept.

    The estimate is said before the wait starts rather than after, which is the
    same reason the YouTube loader says how many minutes it is about to take: a
    silent two minutes and a hung task look identical from outside.
    """
    say = report or print_progress
    missing = available()
    if missing:
        raise SystemExit(missing)

    length = seconds_of(path)
    if not length:
        # Not an error worth a traceback: a video with the sound stripped, or a
        # file that was never a recording, and the person can see that for
        # themselves once they are told.
        return []

    workdir = Path(tempfile.mkdtemp(prefix="eschooling-audio-"))
    try:
        say(
            f"  {length / 60:.0f} minutes of audio; about "
            f"{max(1, int(length / PER_SECOND / 60))} minute(s) to transcribe",
            0, 1,
        )
        pieces = cut(path, workdir)
        segments: list[dict] = []
        for number, piece in enumerate(pieces):
            offset = number * CHUNK_SECONDS
            # Reported between pieces, not inside one: this is both the progress
            # line and the point at which a cancelled task finds out.
            say(f"  transcribing minute {offset // 60}…", number, len(pieces))
            segments += [
                {"start": s["start"] + offset, "text": s["text"]}
                for s in listen(piece, workdir)
            ]
            piece.unlink(missing_ok=True)
        say(f"  {len(segments)} phrases heard", len(pieces), len(pieces))
        # Over the whole recording and not piece by piece: a loop does not stop
        # at a ten-minute cut, and the segments still carry their own seconds.
        segments, collapsed = repetition.collapse_segments(segments)
        if collapsed.changed:
            say(f"  {collapsed.describe()}", len(pieces), len(pieces))
        return into_blocks(segments)
    finally:
        shutil.rmtree(workdir, ignore_errors=True)
