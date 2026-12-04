# 15. Universal ingestion — milestone 1

Today only YouTube videos come in through the interface, and that leaves out
anyone who has their books as PDFs, their notes in Word or their classes
recorded as audio — which is almost everyone.

It is the first milestone because **it is the one that unblocks the most with
the least risk**, and for a reason that changed the plan once it was researched.

---

> **Corrected during implementation (2026-09-09).** This document took it for
> granted that `content-core` came with Docling and that the page structure "was
> already there". Measured: **Docling is not installed** — it is an optional
> extra — and what is installed returned 8,458 characters from a four-page
> report **without a single page break and with `metadata: {}`**. The structure
> is not lost on save: it never arrives. So we read the PDF ourselves with
> `pdfplumber`, just as we did with YouTube's timestamps. See
> [`decisions/008`](decisions/008-the-position-marker.md).

## The good news: the backend already knows how

`content-core` is a dependency Open Notebook already brings in, by the same
author, and it handles **56 extensions**:

```
.pdf .docx .pptx .xlsx .epub .csv .tsv .md .rst .txt .json .yaml .xml
.html .htm .xhtml .log
.mp3 .m4a .wav .flac .aac .oga .ogg .wma .wave
.mp4 .mkv .mov .avi .webm .flv .wmv .m4v .mpeg .mpg .3gp .qt
.jpg .jpeg .png .gif .bmp .webp .tif .tiff .svg .ico .jpe
.zip .tar .gz .bz2 .7z .rar
```

With **Docling** for PDF — 97.9% accuracy on complex tables in independent
tests — and URL processors: `bs4`, `crawl4ai`, `firecrawl`, `jina`, `youtube`,
`reddit`. And it ships **its own MCP server** in `content_core/mcp/server.py`.

**Sources:** [content-core](https://github.com/lfnovo/content-core),
[parser benchmark](https://procycons.com/en/blogs/pdf-data-extraction-benchmark/).

## So what is missing?

**Interface and BFF, not backend.** Specifically:

1. `product.add_material()`, then called `anadir_material()`, rejects anything
   that is not a YouTube URL. That is a check of ours, not a limitation further
   down.
2. The subject screen only has a text box for pasting addresses. There is no
   file upload and no drag and drop.
3. The inherited endpoint `POST /api/sources` accepts `file` as multipart, and
   our `onclient.post_multipart` already speaks multipart — but it is only used
   for text.

It is one of the few times in this project that what looked big turns out to be
small.

---

## What has to be built

### In the product

A **drag-and-drop** zone that accepts files, addresses or both, with the status
of each one visible separately. A 300-page PDF and a 40-minute video do not take
the same time, and a single progress bar lies.

Per-source states: *queued*, *reading*, *chunking*, *ready*, *failed, and why*.
For sources there is an inherited endpoint that does work,
`GET /api/sources/{id}/status`, so there is no need to invent tracking.

### In the BFF

- `POST /api/subjects/{id}/material` accepts files as well as URLs.
- Detecting the type, and routing it accordingly.
- **A limit on size and on count**, stated before starting.
- Deduplication: if the same document is already in that notebook, it is not
  loaded again. There is precedent — `ingest_youtube.existing_urls()` does it by
  URL.

### What really has to be solved: position markers

This is the real work, and it is what the whole proposition rests on.

A video is cited by the minute because `ingest_youtube.py` inserts `[mm:ss]`
markers into the text. **A PDF has no minutes: it has pages.** An EPUB has
chapters. A web page has neither.

Without an equivalent, a PDF comes in as a wall of text and the citation loses
the link that makes it checkable — which is exactly what sets this product
apart.

The proposal: **generalize the marker**.

| Type | Marker | Example |
|---|---|---|
| Video / audio | minute | `[12:34]` |
| PDF | page | `[p. 47]` |
| EPUB | chapter | `[ch. 3]` |
| Word / web | nearest heading | `[§ The Nile]` |
| Unstructured document | paragraph | `[¶ 12]` |

And have `anchor_citations.py` and `ask.py` resolve each type to its link: a
video to the second, a PDF to the page, a web page to the sentence.

**Built**, with three corrections to what this proposal assumed
([ADR 022](decisions/022-a-position-that-is-not-made-up.md)):

1. **Docling was not there.** It is an optional extra of `content-core` that is
   not installed, so the page structure was not coming from anywhere: each
   format brings its own reader, in `readers.py`.
2. **A `.docx` cannot cite a page.** Word does not store where pages break; it
   works them out when rendering. Measured on the sample file: `<Pages>1</Pages>`
   for a three-page document and not a single `lastRenderedPageBreak`.
3. **The loose block is a paragraph.** "Block 12" is not a position anyone can
   find; the paragraph is actually in the file, and it does not move.

A video and a web page open; a PDF opens through `#page=`. A chapter and a
paragraph **do not open**, and the citation is shown without a link instead of
with one that leads nowhere.

### Your own audio

`ingest_whisper.py` already transcribes locally with mlx-whisper. What is missing
is the route from the product: a recorded class, an audiobook, a podcast.

**Done** ([ADR 024](decisions/024-the-class-someone-recorded.md)). The marker is
`[mm:ss]`, and it is the only one in the project that is a measurement rather
than a convention: Whisper returns the second of each sentence. And it opens,
with `#t=` on the file this service keeps.

Measured: about thirty seconds of audio per second of work, so a one-hour class
takes two minutes. The audio is cut into ten-minute pieces before it is
transcribed, because mlx_whisper writes nothing until it finishes — which would
leave an audiobook in twenty minutes of silence that cannot be canceled — and
because between one piece and the next there is a point at which to report
progress and a point at which to stop.

---

## Where a family's sources come from

Besides uploading files, it makes sense to connect to wherever they already are.
The specific MCP servers are in document 18; in short:

- **Google Drive** — where half the homeschool community keeps its material.
  **Done, through the folder and not the API** ([ADR 025](decisions/025-the-folder-the-family-already-has.md)):
  for a tool that runs on the family's Mac, that material is already on disk.
  No Google Cloud project, no key, no token that expires every seven days — and
  it works the same for Dropbox, iCloud, OneDrive and a thumb drive.
- **Obsidian** — personal notes, for those who already keep them that way.
- **Zotero** — bibliography, if someone comes from the academic world.
- **An entire website** — `crawl4ai` is already in `content-core`.

---

## What this milestone does not do

- **OCR of handwriting.** Digitizing the child's notebooks is another product.
- **Translating sources.** A translated citation stops being evidence; that
  decision has already been made.
- **Video with images.** The transcript is used, not the frames.

## Success criterion

> A family drags a 200-page PDF, an EPUB and three videos into a subject; all
> five are loaded with their position marker; the syllabus mixes them; and a
> guide cites **page 47 of that PDF** with a link that opens the document at that
> page.

---

Next: [16. Real syllabi](16-real-syllabi.md).
