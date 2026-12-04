# 022 — Word, EPUB and web: a position that is not made up

**Date:** 2026-09-09 · **Status:** accepted · **Stage:** milestone 1 (universal ingestion)

## Context

[ADR 008](008-the-position-marker.md) left these three formats out with a
sentence that has turned out to be exactly the problem: "each format needs its
own reader and its own idea of what a position is — a `.docx` has no pages".

It has none, and that was measured before deciding anything. A `.docx` **does not
store where its pages break**: Word computes them when rendering, from the paper
size and the fonts of the machine doing the rendering. In the sample file —
three headings, two of which would fall on the second page — the properties say
`<Pages>1</Pages>` and the body does not contain a single
`lastRenderedPageBreak`. A `[p. 2]` there would be a number invented by this
code, pointing at a page that moves when the reader changes the font.

The second measurement was the uncomfortable one. Of the two real `.docx` files
this was written against, **the one that looks most like a professional report
does not have a single paragraph style**: its headings are larger bold text,
nothing more. It is this repository's own
`deliverables/eSchooling-Platform-Overview.docx`.

And a third, on a real 1.39 MB article: `readability` returned 81,479 characters
of article where the whole body was 150,226, and kept 37 of the page's 51
headings.

## Decision

### 1. Each format brings its own idea of position, and none is made up

    .pdf    the page                         [p. 47]
    .docx   the heading, or the paragraph    [§ The Nile]   [¶ 12]
    .epub   the chapter                      [ch. 3]
    web     the heading                      [§ The Nile]

The whole vocabulary lives in `marks.py`, including `BODY`, which is now public:
the BFF built its own citation pattern with a copy of the marker shapes inside,
and a grammar that lives in two places is exactly how the Spanish citations
stopped being recognized last time.

### 2. A `.docx` without headings is marked by paragraph, not by page

The paragraph **is** in the file, and unlike the page it does not move.
Paragraphs are grouped into blocks of about 500 characters — a single sentence
is a poor target for a cosine — and the number is the paragraph the block
**opens** with.

The alternative was not to mark it, and that turns out very expensive: without
markers `anchor_citations.py` has nowhere to split, so a guide written over that
source **carries no citations at all, not even the "no passage supports this"
ones**. Silence, not a worse answer. Too expensive for the most common kind of
Word document there is.

What is **not** done is inferring the heading from the font size. That is
guessing, it cannot be verified, and this project has spent twenty-one decisions
refusing to do that.

### 3. A marker is not a link

Of the five, only two open: the video one and the page one. The PDF opens
through `#page=`; a web page opens **at the sentence**, with the `#:~:text=`
text fragment built from the quoted passage — not from the heading — so it lands
on the sentence instead of near it.

A chapter of an EPUB and a paragraph of a Word file are found by eye, and no
browser opens them: `link()` returns `None` and the citation is shown without a
link. It is the same rule as ADR 008, now with three more cases that respect it.

On the text fragment, what was verified and what was not: the browser
recognizes it as a fragment directive — it strips it from `location.href` and
exposes `document.fragmentDirective` — and the passage is on the page literally.
What could **not** be checked here is the scrolling, because the feature only
activates on navigations started by a person, and the test panel is not one. It
does not matter much: a fragment that does not match leaves the reader at the
very top, which is what a normal link does. It is never worse than leaving it
out.

### 4. A source cannot write its own markers

`strip_marks()` erases anything shaped like a marker that comes from the
material before writing ours. A bibliography that says `[p. 47]`, a script that
says `[12:30]`: once they are mixed in, nothing downstream can tell what the
material wrote from what we wrote, and anchoring would split there and give a
passage from page 12 a citation that says 47.

It is not hypothetical for the PDFs that were already being loaded, so the guard
runs over every format, including the one that worked.

### 5. The web is the only place this service goes to fetch whatever it is told

Everything else is a file the family uploaded or a YouTube id. Here a person
types an address and **the server** goes and gets it, from a machine where
SurrealDB answers on 8000 and the inherited API on 5055, neither of them
reachable from any browser.

`reachable()` rejects **by address and not by name**: `localhost`, `0.0.0.0`,
`[::1]`, a domain that resolves to `10.0.0.5` and a cloud machine's metadata
address are the same request in different words. And it is checked at **every
hop of every redirect**, because a public address has every right to answer "go
to localhost", and nothing the family typed would have looked wrong.

What it does **not** close is *DNS rebinding*: the name is resolved to check it
and resolved again to download it. Closing that means pinning the address
through the connection and the TLS handshake, which is real work for a
self-hosted tool where whoever types the URL is whoever owns the machine. It is
written down here instead of being left for someone to discover.

### 6. The family pastes links; it does not sort them

`add_material` looks at what was pasted and hands it out: what is a video goes
to the video loader, what is a page to the page loader. Before, it rejected
everything that was not YouTube. Pages load first because they are the fast
half — a video is 25 deliberate seconds and a page is one — so the subject has
something in it before the first progress line has finished being read.

## Consequences

- It is possible to teach with what the family already has: a book, a school
  report, an article. That was the whole of milestone 1.
- A guide written over a `.docx` without headings cites paragraphs, and the load
  report says so **at load time** — "12 paragraphs, with no headings to cite" —
  and not when somebody wonders about the citations.
- `source_file.pages` stays `NONE` for everything that is not a PDF. The column
  means pages; filling it with a count of sections would be the same lie one
  column over.
- Zero new dependencies: `python-docx`, `beautifulsoup4` and `readability-lxml`
  already came with `content-core`, and an EPUB is a zip of XHTML.
