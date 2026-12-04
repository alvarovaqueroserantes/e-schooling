"""Where a passage came from, and how to get back to it.

A video has minutes. A PDF has pages. The citation that makes this product worth
using is the one the adult can *open* — so the position mark has to survive
ingestion, anchoring and rendering for every kind of source, not just for video.

Until now the mark was `[mm:ss]` and the knowledge of what that meant was spread
across four files: the loader that wrote it, the anchoring that split on it, the
BFF that turned it into a YouTube link, and the ask that did the same again. Add
a second kind of source and each of those grows a branch. So the vocabulary lives
here instead, once.

    [12:34]     a moment in a video, or in a recording the family uploaded
    [p. 47]     a page in a document
    [ch. 3]     a chapter of a book
    [§ The Nile]  a section, under the heading it sits under
    [¶ 12]      a paragraph, when a document has no headings to sit under

Every shape is `[...]`, which matters more than it looks: `anchor_citations.py`
splits a transcript into blocks by scanning for the next mark, and a single
pattern keeps that scan from having to know what it is reading.

What this deliberately does not do is invent a mark. A source whose position
cannot be recovered — a plain text file with no structure — gets no marks at all,
and the guides written from it carry quotes with no link. That is worse material,
and it is still better than a citation that points at a page number nobody
measured.

**That is why a `.docx` is not given pages.** A Word file does not know its page
numbers: Word works them out when it renders, from the paper size and the fonts
on the machine doing the rendering. A `[p. 12]` on a `.docx` would be a number
this code made up, pointing at a page that moves when the reader changes the
font. The paragraph is the honest unit there, because it *is* in the file — and
it is only reached for when a document has no headings, which turns out to be
most of them.

And a mark is not a link. All five can be found by eye and only four can be
opened — a video at the second, a PDF at the page, a web page at the sentence,
and a recording at the minute, because `#t=` seeks any browser's audio player
and this service serves the file itself. A chapter and a paragraph get no link
at all, which `link()` already knew how to say: it returns `None` rather than
building an address that goes nowhere.
"""

from __future__ import annotations

import re
from urllib.parse import quote

# One pattern for every kind, because the code that splits a transcript into
# blocks should not have to know which kind it is looking at.
#: The body of any mark, written once so nothing that reads a mark can drift
#: from what writes one. It is public because the BFF builds its own citation
#: pattern around it, and that pattern going stale is precisely how the Spanish
#: citations stopped being recognised the last time a vocabulary lived in two
#: places.
#:
#: A section's heading may contain almost anything except a closing bracket,
#: which is what keeps the scan unambiguous.
BODY = (
    r"\d{1,2}:\d{2}(?::\d{2})?|p\.\s*\d{1,5}|ch\.\s*\d{1,4}"
    r"|\u00b6\s*\d{1,6}|\u00a7[^\]]{1,60}"
)

MARK = re.compile(rf"\[(?:{BODY})\]")
SPLIT = re.compile(rf"(?=\[(?:{BODY})\])")

TIME = re.compile(r"^\[(\d{1,2}:\d{2}(?::\d{2})?)\]$")
PAGE = re.compile(r"^\[p\.\s*(\d{1,5})\]$")
CHAPTER = re.compile(r"^\[ch\.\s*(\d{1,4})\]$")
PARAGRAPH = re.compile(r"^\[\u00b6\s*(\d{1,6})\]$")
SECTION = re.compile(r"^\[\u00a7\s*([^\]]{1,60})\]$")

# The first line of a source's text says where it came from. `ingest_youtube.py`
# has written `Video: <url>` since the beginning; documents say `Document:`.
ORIGIN = re.compile(r"^(Video|Document|Book|Page|Recording):\s*(.+)$")


def of_time(seconds_total: int) -> str:
    """`[mm:ss]`, or `[h:mm:ss]` past the hour."""
    h, rest = divmod(int(seconds_total), 3600)
    m, s = divmod(rest, 60)
    return f"[{h}:{m:02}:{s:02}]" if h else f"[{m}:{s:02}]"


def of_page(number: int) -> str:
    return f"[p. {int(number)}]"


def of_chapter(number: int) -> str:
    return f"[ch. {int(number)}]"


def of_paragraph(number: int) -> str:
    """A paragraph, counted from the top of the document.

    The last resort, and the reason it exists is measured rather than imagined:
    of the two real Word documents this was written against, one had proper
    heading styles and one — a designed, professional-looking report — had no
    paragraph styles at all, its headings being nothing but larger bold text.
    Guessing a heading from a font size is the kind of confidently wrong this
    project keeps refusing; a paragraph number is simply true.
    """
    return f"[\u00b6 {int(number)}]"


def of_section(heading: str) -> str:
    """A section, by the heading it sits under.

    Trimmed to sixty characters and stripped of anything that would end the mark
    early. A heading is a person's words, and a `]` in one would cut the mark in
    half where every scan in this project splits.
    """
    clean = " ".join(str(heading or "").replace("]", ")").split())[:60].strip()
    return f"[\u00a7 {clean}]" if clean else ""


def seconds(mark: str) -> int:
    """Seconds from a `mm:ss` or `h:mm:ss` body — without the brackets."""
    parts = [int(p) for p in mark.split(":")]
    while len(parts) < 3:
        parts.insert(0, 0)
    return parts[0] * 3600 + parts[1] * 60 + parts[2]


def read(mark: str) -> dict | None:
    """A mark, as its kind and its number. `None` if it is not one.

    Accepts the mark with or without its brackets, because it arrives both ways:
    from a regex group in one place and from a raw line in another.
    """
    text = mark.strip()
    if not text.startswith("["):
        text = f"[{text}]"
    time = TIME.match(text)
    if time:
        return {"kind": "time", "label": time.group(1), "seconds": seconds(time.group(1))}
    page = PAGE.match(text)
    if page:
        return {"kind": "page", "label": f"p. {page.group(1)}", "page": int(page.group(1))}
    chapter = CHAPTER.match(text)
    if chapter:
        return {
            "kind": "chapter",
            "label": f"ch. {chapter.group(1)}",
            "chapter": int(chapter.group(1)),
        }
    paragraph = PARAGRAPH.match(text)
    if paragraph:
        return {
            "kind": "paragraph",
            "label": f"\u00b6 {paragraph.group(1)}",
            "paragraph": int(paragraph.group(1)),
        }
    section = SECTION.match(text)
    if section:
        heading = section.group(1).strip()
        return {"kind": "section", "label": heading, "heading": heading}
    return None


def origin(source_text: str) -> dict | None:
    """Where a source came from, from the first line of its text.

    Kept on the first line and not in a field because the inherited `Source`
    model has nowhere to put it: it has no metadata, which is the same reason
    the timestamps were being lost in the first place.
    """
    first = (source_text or "").split("\n", 1)[0]
    found = ORIGIN.match(first.strip())
    if not found:
        return None
    kind, ref = found.group(1).lower(), found.group(2).strip()
    if kind == "video":
        video = re.search(r"(?:v=|youtu\.be/|/shorts/|/embed/)([A-Za-z0-9_-]{11})", ref)
        return {"kind": "video", "url": ref, "video_id": video.group(1) if video else None}
    if kind == "page":
        return {"kind": "page", "url": ref}
    if kind == "recording":
        return {"kind": "recording", "name": ref}
    if kind == "book":
        return {"kind": "book", "name": ref}
    return {"kind": "document", "name": ref}


#: How much of a quoted passage goes into a web page's text fragment. Long
#: enough to be unique on the page, short enough to survive the excerpt being
#: cut at 240 characters and the "..." that gets appended when it is.
FRAGMENT_WORDS = 8


def _fragment(text: str | None) -> str:
    """The first few words of a passage, as a URL text fragment.

    Browsers match this against the *rendered* text, collapsing whitespace as
    they go, which is why the extracted copy this project keeps still matches.
    What they do not do is report a miss: a fragment that matches nothing simply
    leaves the reader at the top of the page. That is the reason this falls back
    to the heading rather than reaching for something more precise — landing on
    the right section beats a fragment that silently does nothing.
    """
    words = " ".join(str(text or "").split()).split(" ")[:FRAGMENT_WORDS]
    return " ".join(w for w in words if w).strip(" \u2014-\u2026.,;:")


def link(
    mark: str,
    source: dict | None,
    file_url: str | None = None,
    passage: str | None = None,
) -> str | None:
    """The address that opens the source at that exact point, if there is one.

    A video opens at the second. A document opens at the page, using the PDF
    viewer fragment every browser understands. A web page opens at the sentence.
    Anything else returns `None`, and the quote is shown without a link rather
    than with one that goes nowhere.
    """
    where = read(mark)
    if not where or not source:
        return None
    if where["kind"] == "time" and source.get("kind") == "video" and source.get("video_id"):
        return f"https://www.youtube.com/watch?v={source['video_id']}&t={where['seconds']}"
    if where["kind"] == "page" and file_url:
        return f"{file_url}#page={where['page']}"
    # A recording the family uploaded opens at the second, the same as a video,
    # using the media fragment every browser's audio player understands. It
    # works because this service serves the file itself and `FileResponse`
    # answers a range request, which is what seeking is made of.
    if where["kind"] == "time" and source.get("kind") == "recording" and file_url:
        return f"{file_url}#t={where['seconds']}"
    # A web page opens at the words themselves, using the text fragment every
    # current browser understands. It is the only one of the new three that can
    # be opened rather than merely found, and it lands better than a page
    # number does: on the sentence rather than near it.
    if where["kind"] == "section" and source.get("kind") == "page" and source.get("url"):
        target = _fragment(passage) or where["heading"]
        return f"{source['url']}#:~:text={quote(target, safe='')}"
    # A chapter of a book, and a section or a paragraph of a Word file, can be
    # found by eye and cannot be opened by a browser. They get no link at all
    # rather than one that goes nowhere.
    return None
