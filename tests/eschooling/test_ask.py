"""The guards on “ask”.

The model is told it may only cite the passages in front of it. The whole of
phase 2 of this project shows that saying so is not enough, so every number is
checked and any that does not exist is removed from the text and reported. An
invented citation rendered as though it were real is worse than no citation at
all: it looks checkable and is not.
"""

import ask


def plain_text(blocks):
    return "".join(
        p["v"] for b in blocks for p in b["parts"] if p["t"] == "text"
    )


def citations(blocks):
    return [p["n"] for b in blocks for p in b["parts"] if p["t"] == "source"]


def test_valid_citations_are_split_from_the_text():
    blocks, invented = ask.split_into_blocks(
        "The pyramids were not tombs [1]. Nor were they built by slaves [2].", 2
    )
    assert invented == []
    assert citations(blocks) == [1, 2]
    assert "[1]" not in plain_text(blocks)


def test_a_citation_that_does_not_exist_is_removed_and_reported():
    blocks, invented = ask.split_into_blocks(
        "This comes from the material [1]. And this one it made up [7].", 2
    )
    assert invented == [7]
    assert citations(blocks) == [1]
    # The sentence is kept: it is still readable, what it cannot do is pretend
    # to be supported.
    assert "And this one it made up" in plain_text(blocks)


def test_several_paragraphs_stay_separate():
    blocks, _ = ask.split_into_blocks("First [1].\n\nSecond [2].", 2)
    assert len(blocks) == 2


def test_zero_is_an_invented_citation_too():
    """Passages are numbered from 1; a [0] points at nothing."""
    _, invented = ask.split_into_blocks("Something [0].", 3)
    assert invented == [0]


def test_seconds_from_the_mark():
    assert ask.seconds("0:00") == 0
    assert ask.seconds("12:34") == 754
    assert ask.seconds("1:02:03") == 3723


def test_with_no_material_it_does_not_invent_an_answer():
    out = ask.answer_question("What does a giraffe eat?", [])
    assert out["sources"] == []
    assert "nothing to search" in plain_text(out["blocks"])


# ------------------------------------- the answer knows what it is citing


def test_a_passage_from_each_kind_of_source_gets_the_right_address():
    """This file used to know only about videos.

    It had its own copy of the timestamp pattern, read the origin line by
    looking for “Video: ”, and built YouTube links. A PDF passage came back
    with no address at all — which is the failure this whole vocabulary exists
    to prevent, one screen over from where it was prevented.
    """
    video = {
        "mark": "12:34",
        "text": "a passage",
        "origin": {"kind": "video", "video_id": "abc12345678"},
    }
    assert ask.link(video) == "https://www.youtube.com/watch?v=abc12345678&t=754"

    document = {
        "mark": "p. 47",
        "text": "a passage",
        "origin": {"kind": "document", "name": "book.pdf"},
        "file_url": "/api/material/source:x/file",
    }
    assert ask.link(document) == "/api/material/source:x/file#page=47"

    page = {
        "mark": "§ The Nile",
        "text": "The river flooded every year and left black silt",
        "origin": {"kind": "page", "url": "https://example.org/nile"},
    }
    assert ask.link(page).startswith("https://example.org/nile#:~:text=The%20river")


def test_a_chapter_falls_back_to_nothing_rather_than_to_the_whole_file():
    """A book cannot be opened at chapter 3 by any browser, and its "address"
    is a download of the whole file. Offering that as the link to a passage is
    the polite version of the citation that goes nowhere."""
    book = {
        "mark": "ch. 3",
        "text": "a passage",
        "origin": {"kind": "book", "name": "Rivers"},
        "file_url": "/api/material/source:x/file",
    }
    assert ask.link(book) is None

    # A video whose passage has no mark still opens — at the top, honestly.
    assert ask.link({"origin": {"kind": "video", "video_id": "a" * 11}}) == (
        "https://www.youtube.com/watch?v=aaaaaaaaaaa"
    )
    assert ask.link({"mark": "12:34", "origin": {}}) is None


def test_the_model_is_told_what_kind_of_thing_each_passage_came_from(monkeypatch):
    """It used to be told “video” for all of them, PDFs included — a small lie
    the model then repeated to the family inside its own answer.

    Checked by reading the text that actually goes to the model, because that
    is the only place the wording exists.
    """
    sent = {}
    monkeypatch.setattr(
        ask, "run_transformation", lambda name, text: sent.setdefault("text", text)
    )
    ask.draft("who built it?", [
        {"text": "one", "mark": "12:34", "heading": "A talk", "similarity": 0.7,
         "origin": {"kind": "video", "video_id": "a" * 11}},
        {"text": "two", "mark": "p. 47", "heading": "A report", "similarity": 0.7,
         "origin": {"kind": "document", "name": "r.pdf"}},
        {"text": "three", "mark": "ch. 2", "heading": "A book", "similarity": 0.7,
         "origin": {"kind": "book", "name": "b.epub"}},
        {"text": "four", "mark": "\u00a7 The Nile", "heading": "An article",
         "similarity": 0.7, "origin": {"kind": "page", "url": "https://example.org"}},
    ])
    for expected in (
        "(video: A talk, 12:34)",
        "(document: A report, p. 47)",
        "(book: A book, ch. 2)",
        "(web page: An article, The Nile)",
    ):
        assert expected in sent["text"], expected
    assert "minute p. 47" not in sent["text"]


def test_draft_sends_exactly_draft_input_to_the_model(monkeypatch):
    """`draft_input()` is split out so the model evaluator can build the
    grounded answer's input without calling a model. That is only worth
    anything while it is, byte for byte, what `draft()` really sends."""
    sent: list[tuple[str, str]] = []

    def run_transformation(name: str, text: str) -> str:
        sent.append((name, text))
        return "They were paid workers [1]."

    monkeypatch.setattr(ask, "run_transformation", run_transformation)
    passages: list[dict] = [
        {"text": "the pyramids were built by paid workers", "mark": "3:12",
         "heading": "The Pyramids", "similarity": 0.7,
         "origin": {"kind": "video", "video_id": "a" * 11}},
        {"text": "bread and beer rations for the crews", "mark": "p. 4",
         "heading": None, "similarity": 0.6,
         "origin": {"kind": "document", "name": "r.pdf"}},
    ]

    expected = ask.draft_input("Who built them?", passages)
    assert sent == [], "building the input must not call a model"
    assert "paid workers" in expected and "Who built them?" in expected

    assert ask.draft("Who built them?", passages) == "They were paid workers [1]."
    assert sent == [("Grounded answer", expected)]


def test_the_origin_line_is_stripped_from_every_kind_of_source():
    """A chunk that happens to contain the first line of its source would
    otherwise quote a URL, or a filename, at the reader as if it were material."""
    for line in ("Video: https://youtu.be/x", "Document: book.pdf",
                 "Book: Rivers", "Page: https://example.org/nile"):
        assert ask.VIDEO_HEADER.sub("", f"{line} and then the actual text") == (
            "and then the actual text"
        )


def test_where_a_passage_came_from_is_read_and_not_assumed(monkeypatch):
    """The half of this that talks to the API.

    It used to look for the literal string “Video: ” on the first line, so a
    document, a book and a web page all came back with no origin — and from
    there with no address, no matter what the vocabulary could have built.
    """
    library = {
        "source:v": {"title": "A talk", "full_text": "Video: https://youtu.be/abc12345678\n\n[0:10] hi"},
        "source:d": {"title": "A report", "full_text": "Document: r.pdf\n\n[p. 1] hi"},
        "source:b": {"title": "A book", "full_text": "Book: Rivers\n\n[ch. 1] hi"},
        "source:p": {"title": "An article", "full_text": "Page: https://example.org/n\n\n[§ N] hi"},
    }
    monkeypatch.setattr(ask.onclient, "get", lambda path: library[path.rsplit("/", 1)[-1]])

    found = ask.with_their_source(
        [{"source": s, "text": "x", "mark": None} for s in library]
    )
    assert [p["origin"]["kind"] for p in found] == ["video", "document", "book", "page"]
    assert [p["heading"] for p in found] == ["A talk", "A report", "A book", "An article"]

    # Only the two kinds this service keeps a file for get a file address, and
    # that address is the one place the family check happens: the uploads
    # folder is served from no public path.
    assert [bool(p["file_url"]) for p in found] == [False, True, True, False]
