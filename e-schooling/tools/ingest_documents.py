"""Document ingest that keeps the place, the way the video ingest keeps the minute.

The same problem as `ingest_youtube.py`, one format later. Open Notebook's own
pipeline reads a PDF perfectly well and hands back one long string: the page
boundaries are gone by the time anything is saved, and a guide built on it can
only cite the document, not the place in it.

That was measured before writing this. `content-core`, which the project already
depends on, returned 8,458 characters of the four-page report used to test it —
with no form feeds, no page metadata, and an empty `metadata` dict. Document 15
assumed the structure was there and only needed keeping; as installed, it is not
there at all, because Docling is an optional extra that is not present.

So this is the same "path 2" the video loader took: read the file ourselves, keep
what matters, and hand Open Notebook a text source it can chunk, embed and search
exactly as before. Nothing in the core changes.

The mark is `[p. 47]`, written by `marks.py`, and it repeats inside a long page
for the same reason the video one does: the inherited chunker cuts at ~1,600
characters and a chunk with no mark cannot be cited.

Three formats later, the only thing that really changes is what a position *is*,
and the three of them disagree — a page number is a fact about a PDF and an
invention about a `.docx`. So each format brings its own reader, in
`readers.py`, and everything from `keep()` down is shared.

    .pdf    the page                            [p. 47]
    .docx   the heading, or the paragraph       [§ The Nile]  [¶ 12]
    .epub   the chapter                         [ch. 3]
    .md .txt  its headings, or the paragraph     [§ The Nile]  [¶ 12]
    audio   the minute Whisper heard it at      [12:34]

Usage:
    uv run python e-schooling/tools/ingest_documents.py FILE... --notebook notebook:xxx
"""

from __future__ import annotations

import argparse
import shutil
import sys
import uuid
from collections import Counter
from collections.abc import Sequence
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import marks  # noqa: E402
import onclient  # noqa: E402
import readers  # noqa: E402
import settings  # noqa: E402
import transcribe  # noqa: E402
from migrate import rows  # noqa: E402
from progress import Reporter, print_progress  # noqa: E402

UPLOADS = settings.UPLOADS

# What this loader can take a position from, and what each one is called on the
# way in. Everything else is refused by name rather than half-read: a source
# whose position cannot be recovered produces quotes with no link, and that is
# worth saying out loud before the family waits for it.
#
# `Book` and `Document` are the origin words `marks.origin()` reads back. They
# are separate because a book is cited by chapter and a report by section, and
# the reader of the guide should be told which they are holding.
READABLE = {
    ".pdf": ("application/pdf", "Document"),
    ".docx": (
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        "Document",
    ),
    ".epub": ("application/epub+zip", "Book"),
    ".md": ("text/markdown", "Document"),
    ".markdown": ("text/markdown", "Document"),
    ".txt": ("text/plain", "Document"),
    # A recording is kept with its own media type on purpose: it is the one
    # thing here the browser plays rather than shows, and `#t=` only seeks if
    # what comes back is audio.
    **{
        suffix: (media, "Recording")
        for suffix, media in transcribe.HEARABLE.items()
    },
}


def pdf_pages(path: Path) -> list[tuple[str, str]]:
    """The document as (mark, text), one entry per page.

    `pdfplumber` and not `content-core` because content-core flattens the pages,
    which is the whole thing being preserved here.
    """
    import pdfplumber

    with pdfplumber.open(path) as pdf:
        return [
            (marks.of_page(number), (page.extract_text() or "").strip())
            for number, page in enumerate(pdf.pages, 1)
        ]


def read(
    path: Path, report: Reporter | None = None
) -> tuple[list[tuple[str, str]], str | None, int | None]:
    """A file as (positions, the title it knows about itself, how many pages).

    The page count is `None` for everything that is not a PDF, and that is the
    point rather than an oversight: `source_file.pages` means pages, and a Word
    file does not have any until something renders it. Filling the column with
    a section count would be the same lie one column over.

    `report` is here for the recordings alone: reading a PDF is instant and
    transcribing an hour of audio is a couple of minutes, so that one has to be
    able to say where it has got to — and saying so is also what makes it a
    place a cancelled task can stop at.
    """
    suffix = path.suffix.lower()
    if suffix == ".pdf":
        found = pdf_pages(path)
        return found, None, len(found)
    if suffix == ".docx":
        return readers.docx_sections(path), None, None
    if suffix in (".md", ".markdown", ".txt"):
        return readers.plain_paragraphs(path), None, None
    if suffix in transcribe.HEARABLE:
        return transcribe.positions(path, report), None, None
    chapters, title = readers.epub_chapters(path)
    return chapters, title, None


def describe(positions: list[tuple[str, str]]) -> str:
    """How this source ended up being marked, in the reader's words.

    Said at load time on purpose. A family who uploads a report and is told
    “12 paragraphs” rather than “12 sections” has been told, before any guide is
    written, that this file had no headings to cite — which is the difference
    between a citation they can act on and one they have to hunt for.
    """
    kinds = [(marks.read(mark) or {}).get("kind") for mark, _ in positions]
    counts = Counter(k for k in kinds if k)
    words = {
        "page": "pages",
        "chapter": "chapters",
        "section": "sections",
        "time": "passages, each with the minute it was said at",
        "paragraph": "paragraphs, with no headings to cite",
    }
    return ", ".join(f"{n} {words.get(k, k)}" for k, n in counts.most_common()) or "no positions"


def keep(path: Path) -> tuple[str, Path]:
    """Copy the file where it can still be opened later, under a unique name.

    The original name is kept as data and not as the filename: two families with
    a `history.pdf` are two different books, and the one that arrived second must
    not quietly replace the first.
    """
    UPLOADS.mkdir(parents=True, exist_ok=True)
    stored = f"{uuid.uuid4().hex}{path.suffix.lower()}"
    target = UPLOADS / stored
    # An upload has already been written here under a staging name; moving it
    # avoids leaving a second copy of a 60 MB book behind. A file loaded from
    # the terminal is somewhere else entirely and gets copied.
    if path.resolve().parent == UPLOADS.resolve():
        path.replace(target)
    else:
        shutil.copy2(path, target)
    return stored, target


def ingest(
    files: Sequence[str | dict], notebook: str, report: Reporter | None = None
) -> dict:
    """Load documents into a notebook, keeping the page of every passage.

    Takes either a path or `{path, filename, digest}`. The second form exists
    because an upload arrives under a staging name of ours, and the family's own
    filename is what ends up in the source title and in the reading log of the
    record — a line reading `upload-8c8be43b.pdf` documents nothing.

    `digest` is optional and is what `ingest_folder.py` uses to recognise a file
    it has already read, whatever it has been renamed to since.
    """
    say = report or print_progress
    loaded = 0
    unreadable: list[str] = []
    failed: list[dict] = []
    total = len(files)

    for i, raw in enumerate(files, 1):
        given = raw if isinstance(raw, dict) else {"path": raw}
        path = Path(given["path"]).expanduser()
        name = given.get("filename") or path.name
        known = READABLE.get(path.suffix.lower())
        if not path.is_file() or not known:
            unreadable.append(name)
            say(f"[{i}/{total}] not a readable document: {name}", i, total)
            continue
        media, origin = known

        say(f"[{i}/{total}] reading {name}…", i - 1, total)
        try:
            positions, own_title, pages = read(path, report)
            text = readers.with_marks(positions)
            if not text.strip():
                # An empty read is almost always a scan: the pages are images and
                # there is no text layer. Said plainly, because the fix is OCR and
                # not waiting longer. A recording with nothing in it is the same
                # shape of problem and a different cause, so it is said
                # differently.
                unreadable.append(name)
                say(
                    f"[{i}/{total}] "
                    + (
                        f"no sound in {name} — is the audio track missing?"
                        if path.suffix.lower() in transcribe.HEARABLE
                        else f"no text in {name} — is it a scan?"
                    ),
                    i, total,
                )
                continue

            stored, _ = keep(path)
            # Multipart and not JSON, and `embed` as a string: two quirks of
            # the inherited endpoint that `ingest_youtube.py` already knew about.
            # Without `embed` the vector search never finds the source and the
            # sequencer never considers it.
            source = onclient.post_multipart(
                "/api/sources",
                {
                    "notebook_id": notebook,
                    "type": "text",
                    # A book knows its own title and it is better than the
                    # filename; everything else is named by the file it arrived
                    # in, which is what the family will recognise in a list.
                    "title": (own_title or Path(name).stem)[:120],
                    # The origin line, read back by `marks.origin()`. The
                    # inherited Source has no metadata field to put it in.
                    "content": f"{origin}: {name}\n\n{text}",
                    "embed": "true",
                    "async_processing": "false",
                },
            )
            source_id = str(source["id"])
            mark = str(given.get("digest") or "")
            rows(
                f"CREATE source_file SET source = {source_id}, "
                f'path = "{stored}", filename = "{name.replace(chr(34), "")}", '
                f'media_type = "{media}", pages = {pages if pages else "NONE"}, '
                f'digest = {chr(34) + mark + chr(34) if mark else "NONE"};'
            )
            loaded += 1
            placed = len(marks.MARK.findall(text))
            said = describe(positions)
            say(
                f"[{i}/{total}] {name} | {said} | {placed} marks -> {source_id}",
                i,
                total,
            )
        except Exception as e:  # noqa: BLE001 - one bad file must not stop the batch
            failed.append({"file": name, "why": f"{type(e).__name__}: {e}"})
            say(f"[{i}/{total}] failed on {name}: {type(e).__name__}", i, total)

    return {"loaded": loaded, "unreadable": unreadable, "failed": failed}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("files", nargs="+")
    ap.add_argument("--notebook", required=True)
    args = ap.parse_args()
    result = ingest(args.files, args.notebook)
    print(f"\nloaded {result['loaded']}")
    for name in result["unreadable"]:
        print(f"  unreadable: {name}")
    for bad in result["failed"]:
        print(f"  failed: {bad['file']} — {bad['why']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
