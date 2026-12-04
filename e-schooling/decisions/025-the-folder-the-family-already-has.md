# 025 — Drive: the folder the family already has

**Date:** 2026-09-10 · **Status:** accepted · **Stage:** milestone 1 (universal ingestion)

## Context

The last piece of milestone 1. The roadmap asks for Google Drive because "half
the homeschool community keeps its PDFs there", and document 18 proposes an MCP
server (`isaacphi/mcp-gdrive`).

What the roadmap **really** asks for is the material a family already keeps
somewhere. And on a self-hosted tool that runs on the family's Mac, that material
is already on the disk: in the folder Drive syncs.

Both options were laid out with their real costs before choosing:

| | Drive API | The synced folder |
|---|---|---|
| What has to be set up | a Google Cloud project, the API enabled, a consent screen, a client ID | nothing |
| Keys | the project's first third-party key | none |
| Expiry | in "Testing" mode the refresh token expires **after 7 days** | does not apply |
| Covers | Drive | Drive, Dropbox, iCloud, OneDrive, a USB drive |
| Testable today | no, no credentials | yes |

Since the very beginning, the README has been able to say "no API key needed".
**Decision made: the folder.**

It is not a shortcut around the API: it is a different trade, and the one that
also works for the other four places where a family's material lives.

## Decision

### 1. A synced folder is not a folder of documents

It is a folder with documents in it, the sync client's own caches, Office lock
files, a half-finished download, and — above all — **files that are not on the
disk**.

That last part is measured, not imagined: in a real OneDrive folder on this
machine, **35 of 37 files** were "cloud-only". A name, a size and not a single
byte behind them. A scan that read them would download gigabytes without anyone
asking it to, and offline it would fail on every one.

They can be recognized, and this is measured too: a dataless file reports a size
and **zero allocated blocks**, while a local ten-byte file on APFS reports eight.
So they are listed, counted and left alone unless somebody asks for them with
`--download`.

### 2. "Already read" is decided by content

Scanning again is the normal way to use this, so it has to be cheap and safe. By
name or by path does not work: a family renames "scan.pdf" to "Egypt, chapter 3"
and drags it into another folder, and that is the same material. Loading it again
would put the same book in the subject twice, and the sequencer would see two.

The fingerprint is the size plus the first megabyte. Checked on the real stack:
the second scan of the same folder takes **0.28 s** and loads nothing, and a file
that has been renamed *and moved to another folder* is recognized.

**And it is per notebook, not per installation.** The first real run earned that
correction: a scan into a real subject said "already there: 3" and added
nothing, because the three files were in another notebook. Two children studying
different things with the same atlas is the normal case, not the rare one.

### 3. A link does not pull in files from outside the folder

Checked on this Python, 3.12: `rglob` does **not** descend into a linked
directory, so the infinite loop is not the risk. The risk is a link to a single
**file**, because `is_file()` follows it and reading it reads whatever is on the
other side. Choosing a folder has to mean choosing what is in it.

(The first version of that test checked the directory loop, which pathlib
already prevents, so it passed with the guard removed. It has been corrected to
what the guard actually does.)

### 4. The product reads from one root, and from nowhere else

The terminal tool accepts any path, and that is fine: whoever runs it owns the
machine and could have typed `cat`. The product is something else. The BFF runs
as someone with a home directory, and a text field that reaches `open()` is a
file-reading endpoint, however friendly its label.

So there is a configured root (`ESCHOOLING_MATERIAL_ROOT`) and the adult picks
from a dropdown of what is under it, two levels deep. Without a root, the option
does not appear — switched off, not given a default: that would be a folder
nobody chose, read by a service nobody asked.

`resolve()` runs **before** comparing, and that is what resolves a link inside the
root that points outside it; a string comparison would let it through.

### 5. The file is copied, as with an upload

A link to the original path would save disk space and would break the day the
family moves the file. The citation that opens the book is the whole promise.

### 6. It scans when asked, not all the time

There is no watcher. A daemon that ingests without anyone asking is exactly what
would transcribe an audiobook library at three in the morning. Since scanning
again is idempotent and costs 0.28 s, "load what is new" is pressing the button
again.

## Consequences

- It closes milestone 1. Material comes in from video, PDF, Word, EPUB, the web,
  your own recordings and now any folder.
- **Along the way, `.md` and `.txt`.** The folder reader left the gap in plain
  view: a shelf of notes is mostly Markdown, and calling it "unreadable" was the
  loader refusing the easiest format it will ever meet. Markdown headings are
  real structure and are used; a `.txt` goes by paragraph, like a Word file
  without headings and for the same reason.
- Still no API key needed.
- Anyone without Drive for desktop is left out. That is the cost of this trade,
  and it is written here in case it someday weighs more than the five reasons
  above.
