"""The story, read out loud.

A six-year-old does not read fluently. Neither does a nine-year-old with
dyslexia, or one with ADHD who reads every line twice and still arrives at the
bottom of the page with nothing. That is a large slice of this population, and it
is what moves audio from "the thing that demos best" to "the thing that lets
somebody use this at all".

Document 09 called this cheap because it "reuses the TTS already chosen". Nothing
was ever chosen; document 17 said so and it was right. What is chosen now is
**Kokoro**: 82M parameters, Apache-2.0, runs on the CPU. Measured on this laptop
rather than taken from a table — 28 s the first time, which is the model coming
down, and after that **1.2 s of work for 8.7 s of speech**. The 16 GB model on the
GPU is not disturbed.

Two things here are not about speech at all, and they are the ones worth reading:

  * **audio is a child surface.** It goes through `for_the_child`, the same guard
    as the page. Generated from the raw note, a quiz would have its answer key
    read out in a pleasant voice, and a narration would be handed the list of
    what the adult is listening for. That guard moved into `tools/` so that this
    file could not avoid it.
  * **the extra is optional and its absence is said.** Kokoro brings torch, which
    is most of a gigabyte, so `uv sync --extra audio` is a choice. Without it
    everything here answers that it is not installed, and nothing else changes.

Usage:
    read_aloud.py --note note:xxx
    read_aloud.py --text "Long ago, before there were cities…" --out story.mp3
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import settings  # noqa: E402
from for_the_child import without_answer_key  # noqa: E402
from progress import Reporter, print_progress  # noqa: E402

#: Kokoro's own rate. Written down because the file is written by hand and a
#: mismatch here does not fail, it makes a child sound like a chipmunk.
RATE = 24_000

#: MP3, and the reason is measured rather than assumed.
#:
#: A three-minute story is 8.2 MB as WAV, 3.8 as FLAC and **1.2 as MP3**, and
#: thirteen weeks times three children is the difference between a folder
#: somebody notices and one they do not. MP3 also plays in every browser without
#: asking, which OGG does not.
#:
#: OGG is not merely rejected, it is unusable here: `libsndfile 1.2.2` as
#: installed **segfaults** writing it — exit 139, no exception to catch. Written
#: down so that nobody swaps the format back on the reasonable grounds that OGG
#: is smaller.
FORMAT = "MP3"
SUFFIX = ".mp3"

#: American English. The product is English-native (migration 007), and a voice
#: for a language nothing is written in would be a setting nobody could use.
LANGUAGE = "a"

#: The default voice. Warm and unhurried, which is what a story wants; the
#: alternative is not a preference to expose until somebody asks for it.
VOICE = "af_heart"

#: Roughly how many characters of text become a minute of speech, from the
#: measurement above. Used only to say how long something will take before it
#: starts, never to claim how long the finished file is — that is read off the
#: file, because a guess printed next to a real number reads as another real one.
PER_MINUTE = 900

#: Markdown that would otherwise be spoken. A heading read aloud as "hash hash
#: the gift of the Nile" is worse than no heading at all.
MARKUP = [
    (re.compile(r"^\s{0,3}#{1,6}\s*", re.MULTILINE), ""),
    (re.compile(r"\*\*([^*]+)\*\*"), r"\1"),
    (re.compile(r"(?<!\*)\*([^*]+)\*(?!\*)"), r"\1"),
    (re.compile(r"`([^`]+)`"), r"\1"),
    (re.compile(r"^\s*[-*]\s+", re.MULTILINE), ""),
    (re.compile(r"\[([^\]]*)\]\([^)]*\)"), r"\1"),
    (re.compile(r"^\s*[-*_]{3,}\s*$", re.MULTILINE), ""),
    (re.compile(r"\n{3,}"), "\n\n"),
]


class NotInstalled(RuntimeError):
    """Said out loud rather than crashed on: the extra is a choice."""


def speakable(note: str) -> str:
    """The note as it should be read: the child's part, without the markup.

    `without_answer_key` first and always. This is the whole reason the guard
    moved out of the page: a quiz read from its raw note would have its answers
    read out, warmly, to the child who was meant to work them out.
    """
    text = without_answer_key(note or "")
    for pattern, instead in MARKUP:
        text = pattern.sub(instead, text)
    return text.strip()


def about(text: str) -> float:
    """Roughly how many minutes this will take to say. For the wait, not the file."""
    return round(len(text) / PER_MINUTE, 1)


def _pipeline():
    try:
        from kokoro import KPipeline
    except ImportError as missing:      # pragma: no cover - depends on the extra
        raise NotInstalled(
            "reading aloud needs the audio extra: uv sync --extra audio"
        ) from missing
    return KPipeline(lang_code=LANGUAGE)


def to_file(text: str, out: Path, voice: str = VOICE,
            report: Reporter | None = None) -> Path:
    """Speaks `text` into `out`. Raises `NotInstalled` when the extra is not.

    The empty-text refusal goes **first**, before the imports, and that order is
    the point rather than tidiness. Reading aloud is an optional extra, so on a
    machine without it the import failed before anything else could be checked
    — which made this guard unreachable, and made its test fail in a fresh
    clone with `NotInstalled` where it expected `ValueError`. The cheap check
    that needs nothing installed has no business waiting behind the expensive
    one that does.
    """
    say = report or print_progress

    if not text.strip():
        raise ValueError("there is nothing to read")

    try:
        import numpy as np
        import soundfile as sf
    except ImportError as missing:      # pragma: no cover - depends on the extra
        raise NotInstalled(
            "reading aloud needs the audio extra: uv sync --extra audio"
        ) from missing

    say(f"reading {len(text)} characters aloud, about {about(text)} min of audio", 0, 2)
    pipeline = _pipeline()
    # Kokoro hands back one piece per sentence-ish chunk; they are joined here
    # rather than written one file per chunk, which is what a story is.
    pieces = [
        piece.audio if hasattr(piece, "audio") else piece[2]
        for piece in pipeline(text, voice=voice)
    ]
    if not pieces:
        raise ValueError("the voice returned nothing")
    audio = np.concatenate(pieces)
    out.parent.mkdir(parents=True, exist_ok=True)
    sf.write(str(out), audio, RATE, format=FORMAT)
    say(f"  {out.name} · {len(audio) / RATE:.0f}s", 2, 2)
    return out


#: Where the spoken files live. Beside the uploads, for the same reason: it is
#: data the family made, not something that came with the code.
AUDIO = settings.AUDIO


def speak_note(note_id: str, voice: str = VOICE,
               report: Reporter | None = None) -> dict:
    """Reads one note aloud and records where it went. Replaces any earlier one.

    The seconds come off the finished file and never off the estimate: those two
    numbers live next to each other and only one of them is a measurement.
    """
    from migrate import record_id, rows, sql

    identifier = record_id(note_id)
    found = rows(f"SELECT content FROM {identifier};")
    if not found:
        raise ValueError(f"not found: {note_id}")
    text = speakable(found[0].get("content") or "")

    name = f"{str(identifier).split(':')[-1]}{SUFFIX}"
    path = to_file(text, AUDIO / name, voice, report)

    import soundfile as sf

    seconds = int(sf.info(str(path)).duration)
    sql(f"DELETE spoken_note WHERE note = {identifier};")
    rows(
        f'CREATE spoken_note SET note = {identifier}, path = "{name}", '
        f'seconds = {seconds}, voice = "{voice}";'
    )
    return {"path": name, "seconds": seconds, "voice": voice}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--note", help="note:xxx — read its content")
    ap.add_argument("--text", help="read this instead")
    ap.add_argument("--out", default="read-aloud.mp3")
    ap.add_argument("--voice", default=VOICE)
    args = ap.parse_args()

    if args.note:
        from migrate import rows

        found = rows(f"SELECT content FROM {args.note};")
        if not found:
            raise SystemExit(f"not found: {args.note}")
        text = speakable(found[0]["content"])
    elif args.text:
        text = speakable(args.text)
    else:
        ap.error("pass --note or --text")

    try:
        to_file(text, Path(args.out), args.voice)
    except NotInstalled as why:
        raise SystemExit(str(why)) from None
    return 0


if __name__ == "__main__":
    sys.exit(main())
