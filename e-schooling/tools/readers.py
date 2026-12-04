"""Reading a Word file, a book and a web page — each keeping its own position.

`ingest_documents.py` already does this for PDFs, and the shape it settled on is
the one to copy: read the file here rather than through `content-core`, because
what `content-core` returns is one long string with the structure already thrown
away, and the structure is the whole point.

What is new is that the three formats added here do **not** agree on what a
position is, and pretending they do is the mistake this module is written to
avoid:

    .docx   the heading a passage sits under      [§ The Nile]
            or the paragraph, when it has none    [¶ 12]
    .md     its own headings, or the paragraph    [§ The Nile]  [¶ 12]
    .epub   the chapter                           [ch. 3]
    a page  the heading, and a link to the words  [§ The Nile]

**A `.docx` gets no page numbers, and that is measured rather than assumed.** A
Word file does not store where its pages break: Word decides that when it
renders, from the paper size and the fonts on whichever machine is rendering. The
sample used to write this — three headings, two of which would print on the
second page — carries `<Pages>1</Pages>` in its properties and not one
`lastRenderedPageBreak` in its body. A `[p. 2]` here would be a number this code
invented, pointing at a page that moves when the reader changes the font.

So a document with headings is marked by its headings. A document *without*
them is marked by paragraph, and that fallback exists because of the second
measurement: of the two real Word files this was written against, the one that
looks most like a professional report has no paragraph styles whatsoever — its
headings are nothing but larger, bolder text. Guessing a heading back out of a
font size is exactly the sort of confidently-wrong this project keeps refusing.
A paragraph number is not a guess; it is in the file, and unlike a page it does
not move when the reader changes the font.

The reason it is worth reaching for a last resort at all, rather than shrugging:
with no marks, `anchor_citations.py` has nothing to split on, so a guide written
from that source carries no citations — not even the "no passage supports this"
warnings. Silence, not a worse answer. That is too high a price for the most
common shape of Word document there is.

The other measurement, on a real article of 1.39 MB: `readability` returned
81,479 characters of article text where the whole body was 150,226, and kept 37
of the page's 51 headings. It throws away the navigation, the footer and the
reference apparatus, which is what makes a web page worth reading at all.
"""

from __future__ import annotations

import re
import sys
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import marks  # noqa: E402

#: Same reasoning as the video and PDF loaders: Open Notebook chunks at 400
#: tokens (~1,600 characters), so repeating the mark every 500 leaves three or
#: more per chunk and none of them ends up unciteable.
BLOCK_CHARS = 500

#: A heading, in a way that survives the interface language. `style.name` is
#: “Heading 1” in English and “Título 1” in Spanish;  # english-guard: allow
#: `style_id` is `Heading1` in both, because it is the built-in identifier
#: rather than the label.
HEADING_ID = re.compile(r"^(Heading\d|Title|Subtitle)$")

#: A Markdown heading. Only the hash form: an underlined heading is a paragraph
#: followed by a line of dashes, and by the time the file is split on blank
#: lines the two have become one block, which is a fair price for not having to
#: parse Markdown properly.
HEADING_MD = re.compile(r"^#{1,6}\s+(.{1,120})$")

#: What is not the article: the furniture of a web page. Removed before the text
#: is read rather than filtered out of it afterwards, so a heading inside a
#: navigation block never becomes a position.
FURNITURE = ("script", "style", "nav", "header", "footer", "aside", "form", "noscript")


def strip_marks(text: str) -> str:
    """Remove anything mark-shaped that came out of the source itself.

    A source can contain a bracket that reads as a position — a bibliography
    with `[p. 47]` in it, a script with `[12:30]` in it — and once it is mixed
    into the text this project writes its own marks into, nothing downstream can
    tell the two apart. `anchor_citations.py` would split there and hand a quote
    from page 12 a mark saying page 47.

    That is not hypothetical for the PDFs already being loaded, which is why
    this runs over every format including the one that was working.
    """
    return marks.MARK.sub("", text or "")


def with_marks(positions: list[tuple[str, str]]) -> str:
    """Mark, text, mark, text — with the mark repeated inside long stretches.

    The repetition is not decoration. A chapter is far longer than a chunk, and
    a chunk that contains no mark cannot be cited at all.
    """
    out: list[str] = []
    for mark, text in positions:
        text = strip_marks(text).strip()
        if not text or not mark:
            continue
        buffer: list[str] = []
        length = 0
        out.append(mark)
        for line in text.split("\n"):
            buffer.append(line)
            length += len(line) + 1
            if length >= BLOCK_CHARS:
                out.append("\n".join(buffer))
                out.append(mark)
                buffer, length = [], 0
        if buffer:
            out.append("\n".join(buffer))
    return "\n".join(out)


# ---------------------------------------------------------------- Word


def _is_heading(paragraph) -> bool:
    """Whether this paragraph is a heading, by identifier or by outline level.

    Two questions rather than one because a house style is a real thing: a
    document written to a template has headings called “Chapter Head” that are
    headings in every sense except the name, and Word knows because they carry
    an outline level. Missing those would mark a structured document as
    unstructured and cost it its citations.
    """
    style = paragraph.style
    if style is not None and HEADING_ID.match(str(getattr(style, "style_id", "") or "")):
        return True
    element = getattr(style, "element", None)
    if element is not None and element.xpath(".//w:outlineLvl/@w:val"):
        return True
    return False


def _docx_text(path: Path) -> list[tuple[bool, str]]:
    """A Word document as (is it a heading, the text), in document order.

    Walked through the body's own children rather than through `.paragraphs`,
    which skips tables entirely — and a table is often where the dates and the
    numbers live, which is exactly what a guide wants to quote.
    """
    import docx
    from docx.table import Table
    from docx.text.paragraph import Paragraph

    document = docx.Document(str(path))
    out: list[tuple[bool, str]] = []
    for child in document.element.body.iterchildren():
        tag = child.tag.split("}")[-1]
        if tag == "p":
            paragraph = Paragraph(child, document)
            text = paragraph.text.strip()
            if text:
                out.append((_is_heading(paragraph), text))
        elif tag == "tbl":
            for row in Table(child, document).rows:
                cells = [c.text.strip() for c in row.cells]
                if any(cells):
                    out.append((False, " | ".join(cells)))
    return out


def by_paragraph(paragraphs: list[str]) -> list[tuple[str, str]]:
    """Blocks of about a chunk's worth, marked with where each one starts.

    Grouped rather than marked one by one because a single sentence is a weak
    thing to embed: anchoring compares an idea against a whole block, and a
    block of four words matches almost nothing. The number is the paragraph the
    block *opens* at, which is the one a reader counting down the page arrives
    at first.
    """
    out: list[tuple[str, str]] = []
    buffer: list[str] = []
    start = 1
    for number, text in enumerate(paragraphs, 1):
        if not buffer:
            start = number
        buffer.append(text)
        if sum(len(b) + 1 for b in buffer) >= BLOCK_CHARS:
            out.append((marks.of_paragraph(start), "\n".join(buffer)))
            buffer = []
    if buffer:
        out.append((marks.of_paragraph(start), "\n".join(buffer)))
    return out


def plain_paragraphs(path: Path) -> list[tuple[str, str]]:
    """A text or Markdown file, by paragraph — or by heading if it has any.

    Added when the folder reader made the gap visible: a shelf of notes is
    mostly `.md` and `.txt`, and calling them “unreadable” was the loader
    refusing the easiest format it will ever meet.

    Markdown headings are real structure and get used as such. A plain `.txt`
    has none, and gets the same paragraph numbers a headingless Word file gets,
    for the same reason: the paragraph is in the file and a page is not.
    """
    text = path.read_text(encoding="utf-8", errors="replace")
    paragraphs = [
        " ".join(block.split())
        for block in re.split(r"\n\s*\n", text)
        if block.strip()
    ]
    if not any(HEADING_MD.match(block) for block in paragraphs):
        return by_paragraph(paragraphs)

    out: list[tuple[str, str]] = []
    heading: str | None = None
    body: list[str] = []

    def close() -> None:
        if heading and body:
            out.append((marks.of_section(heading), "\n".join(body)))

    for block in paragraphs:
        found = HEADING_MD.match(block)
        if found:
            if heading is None:
                pending, body = body, []
                heading, body = found.group(1).strip(), pending
                continue
            close()
            heading, body = found.group(1).strip(), []
        else:
            body.append(block)
    close()
    return out


def docx_sections(path: Path) -> list[tuple[str, str]]:
    """A Word document as (mark, text): by heading if it has any, else by paragraph.

    Everything before the first heading belongs to no section, and it is *not*
    dropped — it is folded into the first one. A report whose opening two pages
    sit above the first heading would otherwise lose them from the citable text
    entirely, which is a quiet way to make a source worse than it is.
    """
    read = _docx_text(path)
    if not any(is_heading for is_heading, _ in read):
        return by_paragraph([text for _, text in read])

    out: list[tuple[str, str]] = []
    heading: str | None = None
    body: list[str] = []

    def close() -> None:
        if heading and body:
            out.append((marks.of_section(heading), "\n".join(body)))

    for is_heading, text in read:
        if is_heading:
            if heading is None:
                # The preamble, adopted by the heading that follows it.
                pending, body = body, []
                heading = text
                body = pending
                continue
            close()
            heading, body = text, []
        else:
            body.append(text)
    close()
    return out


# ---------------------------------------------------------------- EPUB


def _spine(book: zipfile.ZipFile) -> tuple[list[str], str | None]:
    """The chapters in reading order, and the book's title.

    An EPUB is a zip whose reading order lives in the OPF's `<spine>`, and the
    order matters: the zip's own listing is alphabetical, which puts chapter 10
    between 1 and 2. Read from the container so `[ch. 3]` means the third
    chapter of the book rather than the third file in the archive.
    """
    from bs4 import BeautifulSoup

    container = BeautifulSoup(book.read("META-INF/container.xml"), "xml")
    root = container.find("rootfile")
    if root is None or not root.get("full-path"):
        return [], None
    opf_path = str(root["full-path"])
    opf = BeautifulSoup(book.read(opf_path), "xml")
    base = opf_path.rsplit("/", 1)[0] if "/" in opf_path else ""

    where = {}
    for item in opf.find_all("item"):
        if item.get("id") and item.get("href"):
            href = str(item["href"]).split("#")[0]
            where[item["id"]] = f"{base}/{href}" if base else href
    order = [
        where[ref["idref"]]
        for ref in opf.find_all("itemref")
        if ref.get("idref") and ref.get("idref") in where
    ]
    title = opf.find("title")
    return order, title.get_text(strip=True) if title else None


def epub_chapters(path: Path) -> tuple[list[tuple[str, str]], str | None]:
    """A book as (mark, text) by chapter, and the title on its cover.

    Chapters are numbered by their place in the spine, which is the number a
    reader can act on: “chapter 3” opens in any e-reader. Empty spine entries —
    a cover page, a copyright notice — are skipped but still counted, so the
    numbering matches the book rather than matching what happened to have text.
    """
    from bs4 import BeautifulSoup

    with zipfile.ZipFile(path) as book:
        inside = set(book.namelist())
        order, title = _spine(book)
        out: list[tuple[str, str]] = []
        for number, href in enumerate(order, 1):
            if href not in inside:
                continue
            # `html.parser` and not `lxml`: a chapter is XHTML, and lxml's HTML
            # parser warns about that on every single file. It also reads the
            # `<head>`, whose `<title>` repeats the chapter's own `<h1>` — the
            # body alone is what the reader actually sees.
            page = BeautifulSoup(book.read(href), "html.parser")
            for junk in page(FURNITURE):
                junk.decompose()
            visible = page.body or page
            text = re.sub(r"\n{3,}", "\n\n", visible.get_text("\n", strip=True))
            if text.strip():
                out.append((marks.of_chapter(number), text))
    return out, title


# ---------------------------------------------------------------- the web


def web_article(html: str) -> tuple[list[tuple[str, str]], str | None]:
    """A web page as (mark, text) by heading, and its title.

    `readability` first, because a page is mostly not the article: on the sample
    this was written against it kept 81,479 characters out of 150,226 and threw
    away the navigation and the reference apparatus.

    Everything above the first heading is kept under the page's own title, which
    is not an invented position: it is the heading of the page, and a text
    fragment built from the passage opens there.
    """
    from bs4 import BeautifulSoup
    from readability import Document

    article = Document(html)
    title = (article.short_title() or "").strip() or None
    try:
        body = BeautifulSoup(article.summary(), "lxml")
    except Exception:  # noqa: BLE001 - an unparseable page is still worth reading
        body = BeautifulSoup(html, "lxml")
    for junk in body(FURNITURE):
        junk.decompose()

    out: list[tuple[str, str]] = []
    heading = title
    paragraphs: list[str] = []

    def close() -> None:
        if heading and paragraphs:
            out.append((marks.of_section(heading), "\n".join(paragraphs)))

    for node in body.find_all(["h1", "h2", "h3", "h4", "p", "li", "td", "blockquote"]):
        text = " ".join(node.get_text(" ", strip=True).split())
        if not text:
            continue
        if node.name in ("h1", "h2", "h3", "h4"):
            close()
            heading, paragraphs = text, []
        else:
            paragraphs.append(text)
    close()
    return out, title
