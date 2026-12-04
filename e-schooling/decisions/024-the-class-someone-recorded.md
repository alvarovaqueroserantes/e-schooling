# 024 — The class someone recorded

**Date:** 2026-09-09 · **Status:** accepted · **Stage:** milestone 1 (universal ingestion)

## Context

The last item of milestone 1. `ingest_whisper.py` has transcribed locally since
phase B, and does it well; what it cannot do is take a **file**. A recorded
class, an audiobook, a downloaded podcast: none of them has a URL for `yt-dlp`
to download, and they are exactly the recordings a family already has.

## Decision

### 1. The marker is `[mm:ss]`, and for once it is not a convention

Whisper returns the second at which each sentence starts. It is the only
position in the whole project that is a **measurement** and not a convention.

And it is the only one of the new ones that **opens**: the recording is a file
this service keeps, and `#t=` takes any browser's player to the exact second. It
was checked that the route answers with a `206` and its `Content-Range` — which
is what a *seek* is made of — and not with a `200` and the whole file.

### 2. The audio is cut up before it is transcribed

Measured on this M4 Pro: `whisper-large-v3-turbo` does about thirty seconds of
audio per second of work (405 s of speech in 13.7 s). An hour-long class takes
two minutes; a ten-hour audiobook, twenty.

Those twenty minutes are the reason for the cutting. **mlx_whisper writes
nothing until it finishes** — its progress lines look live and all arrive at
once at the end, measured before trusting it — so a single call is twenty
minutes of silence that also cannot be canceled. Cutting into ten-minute pieces
costs a fraction of a second with ffmpeg (0.28 s for a 6.75-minute file) and buys
both things: one progress line per piece, and a place where a canceled task
finds out, which is how stopping works in everything else.

**And each piece's offset is the whole correctness of the function.** Every
piece comes back numbered from its own zero; without adding its offset, all the
markers of an hour-long recording point into the first ten minutes, and
everything looks perfectly plausible. It has its test, and the test fails when
the offset is removed.

### 3. The estimate is given before, not after

Two minutes of silence and a hung task look the same from outside. It says how
many minutes of audio there are and how many it will take, at the measured rate.
It is the same reason the YouTube loader says how many minutes it will take.

### 4. The file is written to disk in chunks, and the cap depends on the type

The route did `await upload.read()`, which holds the whole file in memory while
the request, already answered, waits for the reader on another thread.
Survivable for a 60 MB book and not for an audiobook. Now it goes one megabyte at
a time and, if something fails, the half-written file is deleted.

Two caps and not one: 60 MB for documents, 500 MB for recordings. Ten hours of
audiobook at 64 kbps is about 290 MB, and 500 MB of **PDF** is not a textbook,
it is a mistake.

### 5. A video and a recording share a marker but not a verb

Both carry `[12:34]`. One opens and the other **plays**, so the citation says it
differently. The lookup is done separately and not by putting the origin into
the positions table, because there "page" would mean both the page of a PDF and
a web page.

### 6. No sound, no transcription

A video whose audio has been stripped, or a file that was never a recording:
`ffprobe` is asked before anything else, because the alternative is finding out
after loading the model. It comes back empty and is reported as what it is —
"no sound in X — is the audio track missing?" — and not as if it were a scan.

## Consequences

- It closes the ingestion of milestone 1: video, PDF, Word, EPUB, web and your
  own recordings. Drive remains, which is a connector and not a new idea of
  position.
- Nothing leaves the machine: transcription is local, and the family is told so
  on the screen itself, because it is part of why they would choose this.
- Five of the six markers open now; only the chapter and the paragraph do not.
- `ffmpeg` and `mlx_whisper` are new requirements **for recordings**. If they are
  missing, it says which one is missing and what it is for, instead of a stack
  trace.
