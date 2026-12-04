"""Reading a Word file, a book and a web page — over files, not over strings.

Every other test in this directory works on text a person typed into the test.
These build a real `.docx` and a real `.epub` and read them back, because the
failures worth catching here are in the formats rather than in the logic: a
heading that is only a heading in English, a spine that disagrees with the
alphabet, a `<title>` that gets counted twice.

The two that matter most are the two that would be silent:

  * **a mark that was invented.** A `.docx` has no page numbers — Word works
    them out when it renders — so a `[p. 2]` here would point at a page that
    moves when the reader changes the font.
  * **a mark that came out of the source.** A bibliography containing `[p. 47]`
    is text, not a position, and once it is mixed in with the marks this project
    writes, nothing downstream can tell them apart: the anchoring would split
    there and hand a quote from one place a mark from another.
"""

import zipfile

import pytest
import readers

docx = pytest.importorskip("docx")


def written(tmp_path, blocks, name="doc.docx"):
    """A Word file, from (style, text) pairs."""
    document = docx.Document()
    for style, text in blocks:
        if style:
            document.add_heading(text, level=style)
        else:
            document.add_paragraph(text)
    path = tmp_path / name
    document.save(str(path))
    return path


LONG = "The Nile flooded every year and left black silt on the fields. " * 4


# ------------------------------------------------------------------- Word


def test_a_word_document_is_marked_by_its_headings(tmp_path):
    path = written(tmp_path, [
        (1, "The Nile"), (None, LONG),
        (2, "The Pyramids"), (None, LONG),
    ])
    found = readers.docx_sections(path)
    assert [mark for mark, _ in found] == ["[§ The Nile]", "[§ The Pyramids]"]


def test_a_word_document_is_never_given_page_numbers(tmp_path):
    """The measurement this whole module is built on.

    A `.docx` does not store where its pages break: the sample this was written
    against carries `<Pages>1</Pages>` for a document that prints on three, and
    not one `lastRenderedPageBreak` in its body. A page number here would be a
    number invented by this code.
    """
    path = written(tmp_path, [(1, "One"), (None, LONG * 20)])
    text = readers.with_marks(readers.docx_sections(path))
    assert "[p. " not in text

    inside = zipfile.ZipFile(path).read("word/document.xml").decode()
    assert "lastRenderedPageBreak" not in inside, "the file knew, and we could have asked"


def test_a_document_with_no_headings_falls_back_to_paragraphs(tmp_path):
    """Not an edge case: of the two real Word files this was written against,
    the one that looks most like a professional report has no paragraph styles
    at all — its headings are nothing but larger, bolder text.

    Without a fallback that document would carry no marks, and a guide written
    from it would have no citations at all: not weaker ones, none.
    """
    path = written(tmp_path, [(None, LONG) for _ in range(8)])
    found = readers.docx_sections(path)
    assert found, "a whole document went in and nothing citable came out"
    assert all(mark.startswith("[¶ ") for mark, _ in found)
    # The number is where the block opens, so they climb and never repeat.
    numbers = [int(mark[3:-1]) for mark, _ in found]
    assert numbers == sorted(set(numbers)) and numbers[0] == 1


def test_a_heading_is_recognised_by_its_identifier_and_not_by_its_name(tmp_path):
    """Word's style *name* is translated and its identifier is not.

    A document saved by a Spanish Word calls the style “Título 1” and still  # english-guard: allow
    identifies it as `Heading1`; matching on the name would read every document
    written outside English as having no structure at all. The title style is
    the case that needs this branch on its own: unlike the numbered headings it
    carries no outline level, so nothing else would catch it.
    """
    document = docx.Document()
    document.add_heading("Ancient Egypt", 0)          # the Title style
    document.add_paragraph(LONG)
    path = tmp_path / "titled.docx"
    document.save(str(path))

    reopened = docx.Document(str(path))
    title = reopened.paragraphs[0]
    assert title.style.style_id == "Title"
    assert title.style.element.xpath(".//w:outlineLvl/@w:val") == []
    title.style.name = "Título"  # as a localised Word would have saved it  # english-guard: allow
    assert readers._is_heading(title)

    assert [mark for mark, _ in readers.docx_sections(path)] == ["[§ Ancient Egypt]"]


def test_a_house_style_heading_is_recognised_by_its_outline_level(tmp_path):
    """A document written to a template has headings called “Chapter Head”.
    Word knows they are headings because they carry an outline level, and
    missing them would cost a structured document its citations."""
    path = written(tmp_path, [(None, "Chapter One"), (None, LONG)])
    document = docx.Document(str(path))
    house = document.styles.add_style("Chapter Head", 1)
    house.element.get_or_add_pPr().append(
        docx.oxml.parse_xml(
            '<w:outlineLvl xmlns:w="http://schemas.openxmlformats.org/'
            'wordprocessingml/2006/main" w:val="0"/>'
        )
    )
    document.paragraphs[0].style = house
    assert readers._is_heading(document.paragraphs[0])
    assert not readers._is_heading(document.paragraphs[1])


def test_what_sits_above_the_first_heading_is_not_thrown_away(tmp_path):
    """A report's opening paragraphs belong to no section. Dropping them is a
    quiet way to make a source worse than it is — the summary at the top is
    usually the part most worth quoting."""
    path = written(tmp_path, [
        (None, "An introduction that belongs to no section at all."),
        (1, "The Nile"), (None, LONG),
    ])
    found = readers.docx_sections(path)
    assert "belongs to no section" in found[0][1]


def test_a_table_is_read_because_that_is_where_the_numbers_are(tmp_path):
    """`.paragraphs` skips tables entirely, and a table is often exactly what a
    guide wants to quote: the dates, the names, the figures."""
    document = docx.Document()
    document.add_heading("Pharaohs", level=1)
    table = document.add_table(rows=2, cols=2)
    table.cell(0, 0).text = "Khufu"
    table.cell(0, 1).text = "Fourth dynasty"
    table.cell(1, 0).text = "Khafre"
    table.cell(1, 1).text = "Fourth dynasty"
    path = tmp_path / "t.docx"
    document.save(str(path))

    text = readers.with_marks(readers.docx_sections(path))
    assert "Khufu | Fourth dynasty" in text


# ------------------------------------------------------------------- EPUB


def book(tmp_path, chapters, spine=None, name="b.epub"):
    """An EPUB, from (id, filename, title, body) chapters."""
    items = "".join(
        f'<item id="{i}" href="text/{f}" media-type="application/xhtml+xml"/>'
        for i, f, _, _ in chapters
    )
    order = "".join(f'<itemref idref="{i}"/>' for i in (spine or [c[0] for c in chapters]))
    path = tmp_path / name
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("mimetype", "application/epub+zip")
        z.writestr(
            "META-INF/container.xml",
            '<?xml version="1.0"?><container version="1.0" xmlns="urn:oasis:names:'
            'tc:opendocument:xmlns:container"><rootfiles><rootfile full-path='
            '"OEBPS/content.opf" media-type="application/oebps-package+xml"/>'
            "</rootfiles></container>",
        )
        z.writestr(
            "OEBPS/content.opf",
            '<?xml version="1.0"?><package xmlns="http://www.idpf.org/2007/opf" '
            'version="3.0" unique-identifier="id"><metadata xmlns:dc="http://'
            'purl.org/dc/elements/1.1/"><dc:title>Rivers of the Ancient World'
            "</dc:title><dc:identifier id=\"id\">x</dc:identifier></metadata>"
            f"<manifest>{items}</manifest><spine>{order}</spine></package>",
        )
        for _, filename, title, body in chapters:
            z.writestr(
                f"OEBPS/text/{filename}",
                '<?xml version="1.0" encoding="utf-8"?><html xmlns="http://www.w3.'
                f"org/1999/xhtml\"><head><title>{title}</title></head>"
                f"<body><h1>{title}</h1>{body}</body></html>",
            )
    return path


def test_a_book_is_marked_by_chapter_and_carries_its_own_title(tmp_path):
    path = book(tmp_path, [
        ("c1", "c1.xhtml", "The Nile", f"<p>{LONG}</p>"),
        ("c2", "c2.xhtml", "The Indus", f"<p>{LONG}</p>"),
    ])
    chapters, title = readers.epub_chapters(path)
    assert [mark for mark, _ in chapters] == ["[ch. 1]", "[ch. 2]"]
    assert title == "Rivers of the Ancient World"


def test_the_chapters_are_numbered_by_the_spine_and_not_by_the_archive(tmp_path):
    """A zip lists its entries alphabetically, which puts chapter 10 between 1
    and 2. Reading the order from the archive would misnumber every book with
    more than nine chapters — and the number is the whole citation."""
    path = book(
        tmp_path,
        [
            ("c1", "c1.xhtml", "First", f"<p>{LONG}</p>"),
            ("c10", "c10.xhtml", "Tenth", f"<p>{LONG}</p>"),
            ("c2", "c2.xhtml", "Second", f"<p>{LONG}</p>"),
        ],
        spine=["c1", "c2", "c10"],
    )
    chapters, _ = readers.epub_chapters(path)
    numbered = {mark: text.split("\n")[0] for mark, text in chapters}
    assert numbered["[ch. 2]"] == "Second"
    assert numbered["[ch. 3]"] == "Tenth"


def test_an_empty_chapter_is_skipped_but_still_counted(tmp_path):
    """A cover page and a copyright notice are spine entries with nothing to
    read. Renumbering around them would make “chapter 3” mean the third chapter
    that happened to have text, which is not what is printed in the book."""
    path = book(tmp_path, [
        ("cover", "cover.xhtml", "", ""),
        ("c1", "c1.xhtml", "The Nile", f"<p>{LONG}</p>"),
    ])
    chapters, _ = readers.epub_chapters(path)
    assert [mark for mark, _ in chapters] == ["[ch. 2]"]


def test_a_chapter_brings_its_words_and_not_its_markup(tmp_path):
    path = book(tmp_path, [
        ("c1", "c1.xhtml", "The Nile",
         f"<script>alert(1)</script><style>p{{color:red}}</style><p>{LONG}</p>"),
    ])
    chapters, _ = readers.epub_chapters(path)
    (_, text), = chapters
    assert "alert(1)" not in text and "color:red" not in text
    # The `<head>` title repeats the chapter's own `<h1>`; reading both would
    # open every chapter in the book with its own name written twice.
    lines = text.split("\n")
    assert lines[0] == "The Nile"
    assert lines[1] != "The Nile"


# -------------------------------------------------------------------- web

PAGE = """
<html><head><title>Ancient Egypt — Encyclopaedia</title></head><body>
<article>
  <h1>Ancient Egypt</h1>
  <p>Ancient Egypt was a civilisation of the lower Nile, and this paragraph is
     long enough that readability keeps it rather than treating it as furniture
     around the article it is looking for.</p>
  <nav class="toc"><ul><li>Jump to the Nile</li><li>Jump to the pyramids</li></ul></nav>
  <h2>The Nile</h2>
  <p>The river flooded every year and left black silt on the fields, which is
     what made farming possible along a corridor of desert for three thousand
     years without interruption, and is why the whole country lived on it.</p>
</article>
<footer>Copyright, and a newsletter signup nobody wants in a citation.</footer>
</body></html>
"""


def test_a_page_is_read_by_heading_and_leaves_the_furniture_behind():
    """The table of contents is the one that survives `readability`.

    Measured: of a script, a style block, an `aside`, a form and a `nav` placed
    inside the article, readability removes every one except the `nav` — so a
    page's own “jump to” list arrives as body text, and a list item reads
    exactly like a sentence worth quoting.
    """
    found, title = readers.web_article(PAGE)
    marks_placed = [mark for mark, _ in found]
    assert "[§ The Nile]" in marks_placed
    assert title and "Ancient Egypt" in title

    text = readers.with_marks(found)
    assert "black silt" in text
    assert "Jump to the Nile" not in text
    assert "newsletter" not in text


def test_what_sits_above_the_first_heading_is_kept_under_the_page_title():
    """A lead paragraph is not nowhere: it is under the page's own heading, and
    a text fragment built from it opens exactly there."""
    found, _ = readers.web_article(
        "<html><head><title>Egypt</title></head><body><article><p>"
        + "A lead paragraph with no heading above it at all, written long "
        "enough that readability treats it as the article. " * 3
        + "</p></article></body></html>"
    )
    assert found and "lead paragraph" in found[0][1]


# ------------------------------------------------------- the forged mark


def test_a_source_cannot_write_its_own_position_marks():
    """The guard that protects every format, including the one that worked.

    A bibliography saying `[p. 47]`, a screenplay saying `[12:30]` — once that
    text is mixed in with the marks this project writes, nothing downstream can
    tell them apart. `anchor_citations.py` splits on the next mark it sees, so
    a forged one hands a quote from page 12 a citation saying page 47.
    """
    out = readers.with_marks([
        ("[p. 12]", "as noted in the appendix [p. 47] and again at [1:02:03]"),
    ])
    assert out.count("[p. 47]") == 0
    assert out.count("[1:02:03]") == 0
    assert out.count("[p. 12]") == 1
    assert "as noted in the appendix" in out


def test_stripping_a_forged_mark_does_not_eat_the_sentence_around_it():
    assert readers.strip_marks("before [p. 9] after").split() == ["before", "after"]
    assert readers.strip_marks("nothing to strip") == "nothing to strip"


# ------------------------------------------------------ plain text and Markdown


def test_markdown_is_read_by_its_own_headings(tmp_path):
    """The gap the folder reader made visible: a shelf of notes is mostly `.md`,
    and calling it “unreadable” was the loader refusing the easiest format it
    will ever meet."""
    path = tmp_path / "notes.md"
    path.write_text(
        "# The Nile\n\n" + LONG + "\n\n## The Pyramids\n\n" + LONG,
        encoding="utf-8",
    )
    found = readers.plain_paragraphs(path)
    assert [mark for mark, _ in found] == ["[§ The Nile]", "[§ The Pyramids]"]


def test_a_plain_text_file_is_marked_by_paragraph(tmp_path):
    """No headings to sit under, so the same answer a headingless Word file
    gets, for the same reason: the paragraph is in the file and a page is not."""
    path = tmp_path / "notes.txt"
    path.write_text("\n\n".join([LONG] * 6), encoding="utf-8")
    found = readers.plain_paragraphs(path)
    assert found and all(mark.startswith("[¶ ") for mark, _ in found)


def test_what_sits_above_the_first_markdown_heading_is_kept(tmp_path):
    path = tmp_path / "notes.md"
    path.write_text(
        "An introduction with no heading above it.\n\n# The Nile\n\n" + LONG,
        encoding="utf-8",
    )
    assert "introduction" in readers.plain_paragraphs(path)[0][1]


def test_a_file_that_is_not_valid_utf8_is_read_anyway(tmp_path):
    """A note saved by something old is still a note. Refusing it would be a
    loader that only takes the files it would have written itself."""
    path = tmp_path / "old.txt"
    path.write_bytes("Caf\u00e9 and tea. ".encode("latin-1") * 40)
    found = readers.plain_paragraphs(path)
    assert found and found[0][1]
