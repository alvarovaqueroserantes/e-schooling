"""YouTube ingest that transcribes the audio locally with Whisper.

YouTube rate-limits subtitle downloads by IP: ten or twelve videos per window,
and spacing the requests out does not help because the quota is on the total, not
on the rate. Audio, by contrast, downloads without restriction.

This loader pulls the audio, transcribes it with mlx-whisper on the Mac's GPU and
hands back the result with [mm:ss] marks, the same as `ingest_youtube.py`. It
also solves the videos with no subtitles, which document 04 left pending.

Usage:
    uv run python e-schooling/tools/ingest_whisper.py URLS.txt --notebook notebook:xxx
"""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from ingest_youtube import (  # noqa: E402
    create_source,
    existing_urls,
    transcript_text,
    video_id,
)

MODEL = "mlx-community/whisper-large-v3-turbo"


def download_audio(url: str, workdir: Path) -> tuple[Path, str]:
    """Downloads the best available audio and returns the path and the title."""
    out = subprocess.run(
        ["yt-dlp", "-f", "bestaudio", "-o", str(workdir / "%(id)s.%(ext)s"),
         "--print", "after_move:%(filepath)s\t%(title)s", "--no-warnings",
         "--no-progress", url],
        capture_output=True, text=True, timeout=1800,
    )
    if out.returncode != 0:
        raise RuntimeError(f"yt-dlp: {out.stderr.strip()[:200]}")
    line = [ln for ln in out.stdout.strip().split("\n") if "\t" in ln]
    if not line:
        raise RuntimeError("yt-dlp did not return the audio path")
    path_str, title = line[-1].split("\t", 1)
    return Path(path_str), title


def transcribe(audio: Path, workdir: Path) -> list[dict]:
    """Transcribes with mlx-whisper and returns {start, text} segments.

    With mlx-whisper's defaults, loops included: its command line was not
    checked for `--condition-on-previous-text`, and a flag it did not know
    would fail every video. The loops are cut from the segments afterwards, in
    `transcript_text()`.
    """
    out = subprocess.run(
        ["mlx_whisper", str(audio), "--model", MODEL,
         "--output-format", "json", "--output-dir", str(workdir)],
        capture_output=True, text=True, timeout=7200,
    )
    result = workdir / f"{audio.stem}.json"
    if not result.exists():
        raise RuntimeError(f"whisper: {(out.stderr or out.stdout).strip()[-200:]}")
    data = json.loads(result.read_text())
    segments = [
        {"start": s["start"], "text": s["text"].strip()}
        for s in data.get("segments", [])
        if s.get("text", "").strip()
    ]
    result.unlink(missing_ok=True)
    return segments


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("urls_file")
    ap.add_argument("--notebook", required=True)
    ap.add_argument("--limit", type=int)
    args = ap.parse_args()

    urls = [
        line.strip()
        for line in open(args.urls_file, encoding="utf-8")
        if line.strip() and not line.startswith("#")
    ]
    done = existing_urls(args.notebook)
    pending = [u for u in urls if (v := video_id(u)) and v not in done]
    if args.limit:
        pending = pending[: args.limit]
    print(f"already ingested: {len(done)} | pending: {len(pending)}", flush=True)

    ok = 0
    errors: list[tuple[str, str]] = []
    for i, url in enumerate(pending, 1):
        started = time.time()
        workdir = Path(tempfile.mkdtemp(prefix="eschooling-"))
        try:
            audio, title = download_audio(url, workdir)
            segments = transcribe(audio, workdir)
            if not segments:
                raise RuntimeError("empty transcript")
            text, collapsed = transcript_text(video_id(url) or "", url, segments)
            sid = create_source(args.notebook, title, text)
            ok += 1
            print(
                f"[{i}/{len(pending)}] {title[:48]:50} | {len(segments)} seg | "
                f"{time.time() - started:.0f}s -> {sid}"
                + (f" | {collapsed.describe()}" if collapsed.changed else ""),
                flush=True,
            )
        except Exception as e:
            msg = f"{type(e).__name__}: {e}"[:180]
            errors.append((url, msg))
            print(f"[{i}/{len(pending)}] ERROR {url}: {msg}", flush=True)
        finally:
            shutil.rmtree(workdir, ignore_errors=True)

    print(f"\n--- summary ---\ningested: {ok}\nfailed: {len(errors)}")
    for url, msg in errors[:10]:
        print(f"   {url} -> {msg}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
