"""The position mark: the thing that makes a citation worth more than a quote.

A video has minutes, a document has pages, and the promise the product makes is
the same for both — that the adult can open the source at the exact place. That
promise lives entirely in this vocabulary, so what is worth testing is the two
ways it can be broken quietly: a mark that parses as the wrong kind, and a link
that is produced when there is nothing to link to.

The second one matters more than it looks. A quote rendered without a link says
"check this yourself"; a quote rendered with a link that goes nowhere says "I
checked" and is wrong. The whole of phase 2 of this project is about the second
kind of failure.

With Word, EPUB and web pages there is a third: **a mark that was invented.** A
page number for a `.docx` is not a position, it is a guess dressed as one, and
the tests below hold the line at each of the four kinds meaning exactly one
thing.
"""

import marks
import readers


def test_the_four_kinds_of_position_are_told_apart():
    assert marks.read("[12:34]") == {"kind": "time", "label": "12:34", "seconds": 754}
    assert marks.read("[p. 47]") == {"kind": "page", "label": "p. 47", "page": 47}
    assert marks.read("[ch. 3]") == {"kind": "chapter", "label": "ch. 3", "chapter": 3}
    assert marks.read("[\u00b6 12]") == {
        "kind": "paragraph", "label": "\u00b6 12", "paragraph": 12,
    }
    assert marks.read("[\u00a7 The Nile]") == {
        "kind": "section", "label": "The Nile", "heading": "The Nile",
    }


def test_a_heading_that_would_end_the_mark_early_is_defused():
    """A heading is a person's words, and every scan in this project splits on
    `]`. One inside a heading would cut the mark in half and leave the rest of
    it in the body text as if it were content."""
    mark = marks.of_section("Ra [the sun god] and the Nile")
    assert "]" not in mark[1:-1]
    assert marks.read(mark)["heading"] == "Ra [the sun god) and the Nile"
    # Nothing to name is not a mark. An empty one would split the text at a
    # position that says nothing.
    assert marks.of_section("   ") == ""
    assert marks.of_section(None) == ""


def test_a_mark_reads_the_same_with_or_without_its_brackets():
    """It arrives both ways: from a regex group in one place, raw in another."""
    assert marks.read("12:34") == marks.read("[12:34]")
    assert marks.read("p. 47") == marks.read("[p. 47]")


def test_hours_are_not_lost():
    assert marks.read("[1:02:03]")["seconds"] == 3723
    assert marks.of_time(3723) == "[1:02:03]"
    assert marks.of_time(754) == "[12:34]"


def test_something_that_is_not_a_mark_is_not_invented():
    for text in ("[nope]", "[]", "[page 47]", "[12]", "", "[chapter 3]", "[\u00b6]"):
        assert marks.read(text) is None


def test_a_bracketed_footnote_is_not_read_as_a_position():
    """Wikipedia writes its references as `[1]`, and its articles are exactly
    the material this is for. A scan that took those for marks would split an
    article into hundreds of blocks positioned at nothing."""
    for footnote in ("[1]", "[ 1 ]", "[23]", "[a]", "[note 4]"):
        assert marks.MARK.search(footnote) is None, footnote


def test_the_splitter_finds_both_kinds():
    """`anchor_citations.py` cuts a transcript by scanning for the next mark.

    One pattern for every kind, so that scan never has to know what it is
    reading — which is what keeps it from growing a branch per format.
    """
    mixed = (
        "[0:10] talking [p. 3] written [1:02:03] later "
        "[ch. 2] a book [\u00a7 The Nile] a section [\u00b6 8] a paragraph"
    )
    chunks = [c for c in marks.SPLIT.split(mixed) if c.strip()]
    assert len(chunks) == 6
    assert [marks.read(c.split("]")[0] + "]")["kind"] for c in chunks] == [
        "time",
        "page",
        "time",
        "chapter",
        "section",
        "paragraph",
    ]


def test_the_origin_line_says_where_a_source_came_from():
    video = marks.origin("Video: https://youtu.be/abc12345678\n\n[0:00] hello")
    assert video == {
        "kind": "video",
        "url": "https://youtu.be/abc12345678",
        "video_id": "abc12345678",
    }
    doc = marks.origin("Document: book.pdf\n\n[p. 1] once upon a time")
    assert doc == {"kind": "document", "name": "book.pdf"}
    book = marks.origin("Book: Rivers of the Ancient World\n\n[ch. 1] the Nile")
    assert book == {"kind": "book", "name": "Rivers of the Ancient World"}
    page = marks.origin("Page: https://example.org/nile\n\n[\u00a7 The Nile] water")
    assert page == {"kind": "page", "url": "https://example.org/nile"}
    assert marks.origin("just some text") is None


def test_a_link_is_only_built_when_it_can_actually_open():
    """The failure this prevents: a citation that looks checked and is not."""
    video = {"kind": "video", "video_id": "abc12345678"}
    doc = {"kind": "document", "name": "book.pdf"}

    assert marks.link("[12:34]", video) == (
        "https://www.youtube.com/watch?v=abc12345678&t=754"
    )
    assert marks.link("[p. 47]", doc, "/api/material/source:x/file") == (
        "/api/material/source:x/file#page=47"
    )

    # A page with no file kept, a video with no id, and a mark of the wrong kind
    # for its source all produce nothing rather than something plausible.
    assert marks.link("[p. 47]", doc, None) is None
    assert marks.link("[12:34]", {"kind": "video", "video_id": None}) is None
    assert marks.link("[p. 47]", video, None) is None
    assert marks.link("[nope]", video) is None
    assert marks.link("[12:34]", None) is None


def test_a_chapter_and_a_paragraph_are_found_by_eye_and_never_linked():
    """The honest half of the new formats.

    A browser cannot open an EPUB at chapter 3 or a Word file at paragraph 12.
    Both marks say something true and neither becomes an address — the quote is
    shown with its position and without a link, which is the difference between
    "look here" and a promise that was not kept.
    """
    book = {"kind": "book", "name": "Rivers"}
    doc = {"kind": "document", "name": "report.docx"}
    file_url = "/api/material/source:x/file"
    assert marks.link("[ch. 3]", book, file_url) is None
    assert marks.link("[\u00b6 12]", doc, file_url) is None
    assert marks.link("[\u00a7 The Nile]", doc, file_url) is None


def test_a_web_citation_opens_at_the_sentence_and_not_at_the_section():
    """The one thing the web can do that no other source here can.

    The browser searches the page for the passage on arrival, so the quote is
    the address. It falls back to the heading when there is no passage, because
    a fragment that matches nothing does not report a miss — it silently leaves
    the reader at the top of the page.
    """
    page = {"kind": "page", "url": "https://example.org/egypt"}
    passage = "Major advances in architecture, art, and technology were made"

    at_words = marks.link("[\u00a7 Old Kingdom]", page, None, passage)
    assert at_words.startswith("https://example.org/egypt#:~:text=")
    assert "Major%20advances%20in%20architecture" in at_words
    # Trimmed, so an excerpt cut at 240 characters cannot take its "..." along.
    assert "%2E%2E%2E" not in at_words and len(at_words) < 200

    at_heading = marks.link("[\u00a7 Old Kingdom]", page, None)
    assert at_heading == "https://example.org/egypt#:~:text=Old%20Kingdom"

    # A time mark on a page, or a section on a video, still builds nothing.
    assert marks.link("[12:34]", page, None, passage) is None
    assert marks.link("[\u00a7 x]", {"kind": "video", "video_id": "a" * 11}) is None


def test_every_page_carries_its_mark_and_long_pages_repeat_it():
    """A chunk with no mark cannot be cited, and the chunker does not ask.

    Open Notebook cuts at roughly 1600 characters. A mark only at the top of a
    long page leaves every chunk after the first one unciteable — the same
    reason the video loader repeats the timestamp.
    """
    short = "a line"
    long = "\n".join(["x" * 90] * 20)  # ~1800 chars, well past one chunk
    out = readers.with_marks(
        [(marks.of_page(1), short), (marks.of_page(2), long)]
    )

    assert out.startswith("[p. 1]")
    assert "[p. 2]" in out
    # The long page repeats its own mark rather than relying on the first one.
    assert out.count("[p. 2]") > 1


def test_an_empty_page_does_not_produce_a_mark():
    """A blank page in a scan is not a place anything can be cited from."""
    out = readers.with_marks(
        [(marks.of_page(n), text) for n, text in enumerate(["first", "", "third"], 1)]
    )
    assert "[p. 1]" in out
    assert "[p. 2]" not in out
    assert "[p. 3]" in out


def test_a_recording_the_family_uploaded_opens_at_the_minute():
    """The only new mark in this project that is a measurement rather than a
    convention: Whisper reports the second each phrase starts at.

    And the only new one that opens. `#t=` seeks any browser's audio player, and
    it works because this service serves the file itself — a YouTube video needs
    YouTube, a PDF needs a viewer, and a recording needs neither.
    """
    recording = {"kind": "recording", "name": "lesson.mp3"}
    file_url = "/api/material/source:x/file"
    assert marks.link("[12:34]", recording, file_url) == f"{file_url}#t=754"

    # With no file kept there is nothing to seek, so nothing is promised.
    assert marks.link("[12:34]", recording, None) is None
    # And a recording is not a video: without the file it does not fall through
    # to a YouTube address built out of nothing.
    assert marks.link("[12:34]", {"kind": "recording"}, None) is None


def test_a_recording_says_it_is_one():
    heard = marks.origin("Recording: lesson.mp3\n\n[0:00] the Nile flooded")
    assert heard == {"kind": "recording", "name": "lesson.mp3"}
    # Still told apart from the video it shares a mark shape with.
    assert marks.origin("Video: https://youtu.be/abc12345678")["kind"] == "video"
