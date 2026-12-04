# 008 — The position marker, and why we write it ourselves

**Date:** 2026-09-09 · **Status:** accepted · **Stage:** 2 of the improvement plan

## Context

A video has minutes. A PDF has pages. The citation that makes this product
worthwhile is the one the adult can **open**, so the position marker has to
survive ingestion, anchoring and rendering for every kind of source, not just
video.

Document 15 took this as half solved: “Docling already returns the page
structure, so the information is there; what is missing is keeping it when
saving”. **It was measured before writing anything, and it is not true as
installed.**

- `docling` **is not installed**. It is an optional extra of `content-core`, not
  a dependency.
- What is installed returned, from the four-page report used to test it,
  **8,458 characters without a single page break, without metadata, and with
  `metadata: {}`**.

In other words, the structure is not lost when saving: it never arrives. The same
shape of problem that document 04 found with YouTube timestamps.

## Decision

### 1. The marker vocabulary lives in one place, not four

`tools/marks.py`. Before, knowing what `[mm:ss]` meant was spread across the
loader that wrote it, the anchoring that split on it, the BFF that turned it into
a link and the `ask` that did the same thing again. Adding a second kind of
source grew a branch in each of them.

    [12:34]     a moment in a recording
    [p. 47]     a page of a document

Both have the same `[...]` shape, which matters more than it seems:
`anchor_citations.py` splits by looking for the next marker, and **a single
pattern spares that scan from having to know what it is reading**.

### 2. We read the PDF ourselves, as we did with YouTube

`tools/ingest_documents.py`, with `pdfplumber` —page by page, 0.1 s for four—
instead of `content-core`, which flattens them. It is document 04's “path 2”
again: we read the file, keep what matters, and hand Open Notebook a text source
that it splits, embeds and searches exactly as before. **Zero changes to the
core.**

The marker is repeated inside a long page for the same reason as in video: the
legacy chunker cuts at ~1,600 characters, and a chunk without a marker cannot be
cited.

### 3. The file is kept, and only served after checking the family

A citation to page 47 is only worth more than no citation if the adult can open
page 47. That requires the file to stay on disk, and something that says which
file belongs to which source: the `source_file` table.

The legacy `Source` has an `asset` field where it would fit, and writing there
would work. It is not done, for the same reason the rest of this layer uses
tables of its own: `asset` belongs to upstream, its meaning is upstream's, and a
merge that redefined it would take this feature down with it.

The uploads folder **is not served statically**. `GET /api/material/{id}/file`
is the only way out: it checks that the source hangs off a notebook of this
family, and resolves the path before opening it so that a name cannot escape
from there.

### 4. A link is only built if it really opens

`marks.link()` returns `None` when it cannot: a page with no stored file, a video
with no id, a marker of a kind that does not match its source.

It is the distinction that names the whole stage. A citation rendered **without**
a link says “check it yourself”; one rendered **with** a link that leads nowhere
says “I have already checked it”, and that is a lie.

## Consequences

A family drags a PDF into the subject, and out comes a guide whose ideas cite the
page, with a link that opens the document right there. Tested end to end: 8 ideas
anchored, 8 supported, citations on pages 1, 2 and 3.

`blocks()` changes shape: it receives an **origin** with its kind, not a video.
The tests that passed it a dict without a kind fail, and it is right that they
fail — that is exactly the change that has happened.

## What was not done

- **Word, EPUB and web.** The vocabulary already allows them and `READABLE` is a
  one-line dictionary, but each format needs its own reader and its own idea of
  what a position is —a `.docx` has no pages— and doing them all at once would
  have meant doing them all badly.
- **OCR for scans.** A PDF with no text layer comes back as unreadable, saying it
  is probably a scan, instead of being loaded empty. Document 18 has already
  decided when paying for OCR is worth it: “when a family uploads scanned books
  and the local result is unreadable”. That day has half arrived; the spending
  has not.
- **Deduplicating by content.** Still open since document 04.
