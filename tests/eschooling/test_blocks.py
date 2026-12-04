"""The splitter: a model's Markdown turned into typed blocks.

It exists so the browser never has to interpret text a model wrote. Every kind it
recognises was added because, without it, something read badly on screen: bold
headings came out as paragraphs with no hierarchy, italic asides printed their
asterisks, and the activity record's table fell apart into loose lines.
"""

import product


def kinds(blocks):
    return [b["kind"] for b in blocks]


def test_an_anchored_quote_becomes_a_link_to_the_exact_second():
    """A source now says what kind it is, because a page is not a minute."""
    video = {
        "kind": "video",
        "url": "https://youtube.com/watch?v=abc12345678",
        "video_id": "abc12345678",
    }
    blocks = product.blocks('> "he is a king" [12:34]  _(similarity 0.76)_', video)
    (quote,) = blocks
    assert quote["kind"] == "quote"
    assert quote["mark"] == "12:34"
    assert quote["seconds"] == 754
    assert quote["link"].endswith("&t=754")
    assert quote["similarity"] == 0.76


def test_an_anchored_quote_in_a_document_becomes_a_link_to_the_page():
    """The same promise, one format later: the adult can open the place.

    A guide built from a PDF is only worth more than one built from nothing if
    `p. 47` opens page 47.
    """
    document = {
        "kind": "document",
        "name": "book.pdf",
        "file_url": "/api/material/source:abc/file",
    }
    (quote,) = product.blocks(
        '> "the gods create Enkidu" [p. 47]  _(similarity 0.71)_', document
    )
    assert quote["kind"] == "quote"
    assert quote["mark"] == "p. 47"
    assert quote["page"] == 47
    assert quote["seconds"] is None
    assert quote["link"] == "/api/material/source:abc/file#page=47"


def test_a_quote_with_nowhere_to_open_carries_no_link():
    """Rendered without a link says "check it yourself"; with a broken one it
    says "I checked", and that is the failure this whole phase is about."""
    (quote,) = product.blocks(
        '> "something" [p. 47]  _(similarity 0.71)_',
        {"kind": "document", "name": "book.pdf"},
    )
    assert quote["link"] is None


def test_the_invented_idea_warning_is_not_mistaken_for_a_quote():
    """The block saying the model made it up. Losing it would be serious."""
    line = (
        "> **[UNSUPPORTED — similarity 0.42]** No passage in the source "
        "supports this idea."
    )
    (block,) = product.blocks(line)
    assert block["kind"] == "unsupported"
    assert block["similarity"] == 0.42


def test_older_material_is_still_read():
    """Guides written before the rename are still in the database.

    The Spanish wording here is the point of the test, not an oversight: this is
    byte-for-byte what `anchor_citations.py` used to write, and it is still
    sitting in notes the product has to render. Both vocabularies are read; only
    the English one is written. These cases go away when that material is
    regenerated, and not before.
    """
    line = (
        "> **[SIN RESPALDO — parecido 0.42]** Ningun pasaje de la fuente "  # english-guard: allow
        "sostiene esta idea."  # english-guard: allow
    )
    (warning,) = product.blocks(line)
    assert warning["kind"] == "unsupported"
    assert warning["similarity"] == 0.42

    (quote,) = product.blocks('> "he is a king" [12:34]  _(parecido 0.76)_')  # english-guard: allow
    assert quote["kind"] == "quote"
    assert quote["similarity"] == 0.76

    (bullet,) = product.blocks("- Gilgamesh era rey de Uruk. [VERIFICABLE]")  # legacy; english-guard: allow
    assert bullet["reliability"] == {"level": "verified", "nuance": None}


def test_the_reliability_tag_leaves_the_text_and_becomes_a_field():
    (block,) = product.blocks("- Gilgamesh was king of Uruk. [VERIFIED]")
    assert block["kind"] == "bullet"
    assert "[VERIFIED]" not in block["text"]
    assert block["reliability"] == {"level": "verified", "nuance": None}


def test_a_disputed_idea_keeps_its_nuance():
    (block,) = product.blocks("- The pyramids were not tombs. [DISPUTED: egyptologists disagree]")
    assert block["reliability"]["level"] == "disputed"
    assert "egyptologists disagree" in block["reliability"]["nuance"]


def test_a_whole_bold_line_is_a_heading():
    """Guides write half their sections this way."""
    (block,) = product.blocks("**Assessment**")
    assert block["kind"] == "heading"
    assert block["text"] == "Assessment"


def test_an_italic_aside_does_not_print_its_asterisks():
    (block,) = product.blocks("*(Only the eight ideas listed are relevant.)*")
    assert block["kind"] == "aside"
    assert "*" not in block["text"]


def test_the_records_table_is_read_whole():
    table = (
        "| Week | Date | Objective |\n"
        "|---|---|---|\n"
        "| 1 | 2026-09-08 | describe Gilgamesh |\n"
        "| 2 | 2026-09-08 | describe the gods |\n"
    )
    (block,) = product.blocks(table)
    assert block["kind"] == "table"
    assert block["header"] == ["Week", "Date", "Objective"]
    assert len(block["rows"]) == 2
    # The dashed line separates; it is not content.
    assert all("---" not in cell for row in block["rows"] for cell in row)


def test_the_models_thin_space_is_normalised():
    """U+202F between words runs the text together on screen."""
    (block,) = product.blocks("the Epic of Gilgamesh is long")
    assert " " not in block["text"]


def test_empty_text_does_not_blow_up():
    assert product.blocks("") == []
    assert product.blocks(None) == []
