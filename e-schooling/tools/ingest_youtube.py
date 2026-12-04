"""YouTube ingest that keeps the timestamps.

Open Notebook's own pipeline loses them: content-core extracts them into
`metadata.transcript`, but the `Source` model has no metadata field and the save
discards them. Without them there is no citing the minute of a video, which is
the basis of the citations according to document 04.

This loader is the "path 2" that document allows: it downloads the transcript,
inserts [mm:ss] marks into the text and hands it to Open Notebook as a text
source. The chunking, the embedding, the search and the chat are still the
original project's — nothing in the core is touched here.

Usage:
    uv run python e-schooling/tools/ingest_youtube.py URLS.txt --notebook notebook:xxx
    uv run python e-schooling/tools/ingest_youtube.py URLS.txt --notebook notebook:xxx --dry-run
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field

import onclient
import repetition
from progress import Reporter, print_progress

# Open Notebook chunks at 400 tokens (~1,600 characters). A mark every 500
# characters leaves three or more per chunk, so none is left without a time.
BLOCK_CHARS = 500

PREFERRED_LANGS = ["es", "en", "pt"]


@dataclass
class Result:
    ok: list[str] = field(default_factory=list)
    without_transcript: list[str] = field(default_factory=list)
    error: list[tuple[str, str]] = field(default_factory=list)


def video_id(url: str) -> str | None:
    m = re.search(r"(?:v=|youtu\.be/|/shorts/|/embed/)([A-Za-z0-9_-]{11})", url)
    return m.group(1) if m else None


def hhmmss(seconds: float) -> str:
    s = int(seconds)
    h, m, sec = s // 3600, (s % 3600) // 60, s % 60
    return f"{h}:{m:02d}:{sec:02d}" if h else f"{m}:{sec:02d}"


def fetch_title(vid: str) -> str:
    url = f"https://www.youtube.com/oembed?url=https://www.youtube.com/watch?v={vid}&format=json"
    with urllib.request.urlopen(url, timeout=30) as r:
        return json.load(r).get("title") or vid


def fetch_segments(vid: str) -> list[dict]:
    from youtube_transcript_api import YouTubeTranscriptApi

    api = YouTubeTranscriptApi()
    try:
        transcript = api.fetch(vid, languages=PREFERRED_LANGS)
    except Exception:
        # Any language rather than giving up: a useful video in German is
        # still a useful video.
        listing = api.list(vid)
        transcript = next(iter(listing)).fetch()
    return transcript.to_raw_data()


def build_text(vid: str, url: str, segments: list[dict]) -> str:
    """Groups the transcript into blocks, each prefixed with its start time."""
    lines = [f"Video: {url}", ""]
    buffer: list[str] = []
    buffer_len = 0
    block_start = segments[0]["start"] if segments else 0.0

    def flush() -> None:
        nonlocal buffer, buffer_len
        if buffer:
            lines.append(f"[{hhmmss(block_start)}] " + " ".join(buffer))
            lines.append("")
            buffer, buffer_len = [], 0

    for seg in segments:
        text = seg["text"].strip().replace("\n", " ")
        if not text:
            continue
        if buffer_len == 0:
            block_start = seg["start"]
        buffer.append(text)
        buffer_len += len(text) + 1
        if buffer_len >= BLOCK_CHARS:
            flush()
    flush()
    return "\n".join(lines)


def transcript_text(
    vid: str, url: str, segments: list[dict]
) -> tuple[str, repetition.Collapsed]:
    """The source text of a video, with its repetition loops cut first.

    Cut on the segments and not on the text, so every phrase that stays keeps
    the second it was said at. Both video loaders build their text here: the
    Whisper one loops the way Whisper does, and a caption track that repeats
    itself goes through the same door and is cut the same way.
    """
    kept, collapsed = repetition.collapse_segments(segments)
    return build_text(vid, url, kept), collapsed


def existing_urls(notebook_id: str) -> set[str]:
    """URLs already ingested into the notebook, so a run can resume without
    duplicating.

    Each source carries the URL on the first line of its text ("Video: ...").
    """
    found: set[str] = set()
    listing = onclient.get(f"/api/sources?notebook_id={notebook_id}")
    sources = listing if isinstance(listing, list) else listing.get("sources", [])
    for item in sources:
        full = onclient.get(f"/api/sources/{item['id']}")
        first = (full.get("full_text") or "").split("\n", 1)[0]
        if first.startswith("Video: "):
            vid = video_id(first[7:].strip())
            if vid:
                found.add(vid)
    return found


def is_blocked(err: Exception) -> bool:
    text = f"{type(err).__name__} {err}".lower()
    return any(k in text for k in ("ipblocked", "429", "too many requests", "blocking"))


def create_source(notebook_id: str, title: str, content: str) -> str:
    # embed=true is not optional: without it the vector search never finds the
    # source and the sequencer never considers it.
    return onclient.post_multipart(
        "/api/sources",
        {
            "type": "text",
            "notebook_id": notebook_id,
            "title": title,
            "content": content,
            "embed": "true",
            "async_processing": "false",
        },
    )["id"]


def ingest(
    urls: list[str],
    notebook: str,
    delay: float = 25.0,
    abort_after_blocks: int = 3,
    dry_run: bool = False,
    report: Reporter | None = None,
) -> Result:
    """Ingests a list of URLs into a notebook. Resumable: skips the done ones."""
    say = report or print_progress

    done: set[str] = set()
    if not dry_run:
        done = existing_urls(notebook)
        if done:
            say(f"already ingested, skipped: {len(done)}", 0, len(urls))

    res = Result()
    blocks_in_a_row = 0
    total = len(urls)
    for i, url in enumerate(urls, 1):
        vid = video_id(url)
        if not vid:
            res.error.append((url, "could not extract the id"))
            say(f"[{i}/{total}] unreadable id: {url}", i, total)
            continue
        if vid in done:
            say(f"[{i}/{total}] already there", i, total)
            continue
        try:
            say(f"[{i}/{total}] downloading the transcript…", i - 1, total)
            segments = fetch_segments(vid)
            if not segments:
                res.without_transcript.append(url)
                say(f"[{i}/{total}] no transcript: {vid}", i, total)
                continue
            title = fetch_title(vid)
            text, collapsed = transcript_text(vid, url, segments)
            marks = text.count("[")
            cut = f" | {collapsed.describe()}" if collapsed.changed else ""
            if dry_run:
                say(
                    f"[{i}/{total}] {title[:55]} | {len(segments)} frag | "
                    f"{len(text)} chars | {marks} marks{cut}",
                    i, total,
                )
            else:
                sid = create_source(notebook, title, text)
                res.ok.append(url)
                say(f"[{i}/{total}] {title[:55]} | {marks} marks -> {sid}{cut}", i, total)
            blocks_in_a_row = 0
        except Exception as e:
            msg = f"{type(e).__name__}: {e}"[:160]
            res.error.append((url, msg))
            if is_blocked(e):
                blocks_in_a_row += 1
                say(
                    f"[{i}/{total}] BLOCKED {vid} "
                    f"({blocks_in_a_row}/{abort_after_blocks})",
                    i, total,
                )
                if blocks_in_a_row >= abort_after_blocks:
                    say(
                        "\nYouTube is blocking the IP. Aborting so as not to "
                        "extend the ban; retry later: the videos already "
                        "ingested are skipped on their own.",
                        i, total,
                    )
                    break
            else:
                blocks_in_a_row = 0
                say(f"[{i}/{total}] ERROR {vid}: {msg}", i, total)
        time.sleep(delay)
    return res


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("urls_file")
    ap.add_argument("--notebook", required=True)
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--limit", type=int)
    # YouTube blocks the IP if transcripts are requested in a burst. 25s between
    # videos is slow on purpose: a block costs hours of waiting.
    ap.add_argument("--delay", type=float, default=25.0)
    # After several blocks in a row there is no point continuing: it only
    # extends the ban and burns through the list without ingesting anything.
    ap.add_argument("--abort-after-blocks", type=int, default=3)
    args = ap.parse_args()

    urls = [
        line.strip()
        for line in open(args.urls_file, encoding="utf-8")
        if line.strip() and not line.startswith("#")
    ]
    if args.limit:
        urls = urls[: args.limit]

    res = ingest(
        urls,
        args.notebook,
        delay=args.delay,
        abort_after_blocks=args.abort_after_blocks,
        dry_run=args.dry_run,
    )

    print("\n--- summary ---")
    print(f"ingested:           {len(res.ok)}")
    print(f"no transcript:      {len(res.without_transcript)}")
    print(f"failed:             {len(res.error)}")
    for url, msg in res.error[:10]:
        print(f"   {url} -> {msg}")
    for url in res.without_transcript[:10]:
        print(f"   no subtitles: {url}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
