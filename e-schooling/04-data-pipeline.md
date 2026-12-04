# 4. Data pipeline

## What already exists and works

A standalone ingestion module has already been built and tested (outside
the Open Notebook fork, as a prototype) with your 96 real URLs from
a YouTube channel. It converts three types of source into one format:

```
Source (YouTube / PDF / EPUB)  →  Specific loader  →  Document/Chunk (common schema)  →  knowledge_base.jsonl
```

- **YouTube**: extracts the transcript with `youtube-transcript-api`,
  and groups the lines into blocks of ~800 characters, keeping the start
  timestamp of each block (so that "minute X" can be cited later
  on).
- **PDF**: extracts the text page by page. *Note: in production, replace the
  library used in the prototype with Docling — see document 6; Open Notebook
  itself even integrated it in a recent release.*
- **EPUB**: extracts the text of each chapter.

Each source ends up as a `Document` with a list of `Chunk`s,
each one with its position of origin (second of the video, page of the PDF).
That position field is the basis of the citations — without it, you cannot
say "this comes up at minute 12:22 of video X".

## How this fits with the Open Notebook fork

Open Notebook already has its own ingestion pipeline (it uses a library
called `content-core`, which already supports 50+ file types, and already
integrates Docling for PDFs). The module built earlier served to
**validate the concept quickly**, without waiting for the fork to be up and
running. For the final product, there are two paths:

1. **Use Open Notebook's ingestion pipeline as it is** — it already
   supports YouTube, PDF and most of the formats needed. It is
   the lowest-effort path.
2. **Keep the custom loader only for cases Open Notebook does not
   cover well** (for example, special handling of the YouTube
   timestamp designed specifically for citing in the teaching guides).

The recommendation is to start with path 1 and only deviate if something
specific does not work as needed.

## What is left to solve in this layer

- **Videos without subtitles**: neither the custom module nor Open Notebook
  transcribes audio on its own. A Whisper step (or
  similar) is needed as a fallback for those cases — it has not been built yet.
- **Scanned PDFs** (without selectable text): they require OCR. Docling
  already offers it as an option, but it has to be enabled explicitly because
  it is slower.
- **Deduplication**: if two different sources talk about the same thing (for
  example, a video and a book chapter on the same topic), there is currently no
  logic that detects it — each source is indexed
  separately. It is not an urgent problem at the current volume (96
  videos), but it would be with a much larger catalog.
