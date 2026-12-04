"""The sheet you take to the table, and the three ways it lies quietly.

It calls nothing, so it cannot invent. What it does instead is read a model's
prose, which is the one move this project has been burned by repeatedly, and the
failures all look like a perfectly good sheet:

  * **found by number instead of by name.** The numbering in a stored guide is
    not reliable — one of them numbers a section 4 twice — so a sheet built on
    the count prints the right heading over the wrong section, and reads fine.
  * **a section not found, left blank.** A blank reads as "there was nothing to
    say", which is a different claim from "this could not be read", and the wrong
    one. It is discovered at the table.
  * **the apparatus coming along.** The reliability tags and the citations are
    why the guide can be trusted and they are the reason it is a document rather
    than a sheet. On paper, in your hand, with a child waiting, they are noise.
"""

from session_sheet import as_html, build, clean, pick, sections

GUIDE = """**1. Learning objective**
Explain why the Egyptians built pyramids for purposes other than tombs.

**2. How we will know they got there**
The child names two purposes.

**3. Key ideas from the source**
- The pyramid was a temple. [VERIFIED]
> "it was the ultimate temple" [1:30]  _(similarity 0.81)_
- The drought caused the collapse. [DISPUTED: historians disagree]

**4. Session sequence**
| Time | Activity |
|---|---|
| 0-5 | Watch the opening |
| 5-15 | Ask what a temple is for |

**5. Vocabulary**
- pyramidion
- Ben Ben

**6. Questions**
1. Why build something that big?

**7. Warnings**
- The Manhattan Project claim is the speaker's own.
"""


def test_a_sheet_carries_what_you_use_and_leaves_the_reading_matter():
    page, missing = build(GUIDE, subject="Ancient history", week=8, child="Nora")
    assert missing == []
    for wanted in ("Objective", "Lesson plan", "Key words", "Questions to discuss", "Things to watch for"):
        assert f">{wanted}</h2>" in page
    assert "pyramidion" in page
    assert "Why build something that big?" in page
    # The key ideas are the document, not the sheet.
    assert "Key ideas" not in page
    assert "ultimate temple" not in page


def test_the_apparatus_never_reaches_the_paper():
    """Tags and citations are why the guide can be trusted, and they are not what
    you hold while a nine-year-old waits."""
    page, _ = build(GUIDE, subject="A", week=1, child="N")
    for noise in ("[VERIFIED]", "[DISPUTED", "similarity", "[1:30]"):
        assert noise not in page
    # And in isolation, on a section that does carry them.
    kept = clean('- A claim. [VERIFIED]\n> "the quote" [1:30]  _(similarity 0.8)_\n')
    assert kept == "- A claim."


def test_sections_are_found_by_name_and_never_by_number():
    """One stored guide numbers a section 4 twice.

    Counting would put the right heading over the wrong section and read
    perfectly well, which is the whole problem.
    """
    muddled = GUIDE.replace("**5. Vocabulary**", "**4. Vocabulary**").replace(
        "**6. Questions**", "**4. Questions**"
    )
    page, missing = build(muddled, subject="A", week=1, child="N")
    assert missing == []
    assert "pyramidion" in page
    assert "Why build something that big?" in page

    # Headings come in the shapes the model actually writes them.
    for shape in ("## Vocabulary", "**Vocabulary**", "**5. Vocabulary**",
                  "#### 5) Vocabulary"):
        found = sections(f"{shape}\n- pyramidion\n")
        assert pick(found, ("vocabulary",)) == "- pyramidion", shape


def test_a_numbered_step_is_not_mistaken_for_a_heading():
    """The reason a bare `5) Vocabulary` is not accepted as one.

    A guide is full of numbered lines — "1. Watch the opening", "2. Ask what a
    temple is for" — and a pattern loose enough to take a bare numbered line as a
    heading would cut the session sequence into five one-line sections. The
    marker has to be there: a hash, or the bold.
    """
    found = sections(
        "**4. Session sequence**\n"
        "1. Watch the opening\n"
        "2. Ask what a temple is for\n"
    )
    assert list(found) == ["session sequence"]
    assert "Watch the opening" in found["session sequence"]


def test_a_section_that_could_not_be_read_is_said_and_not_left_blank():
    """A gap the reader cannot see is a gap they meet at the table."""
    without = GUIDE.replace("**5. Vocabulary**", "**5. Odd words**")
    page, missing = build(without, subject="A", week=1, child="N")
    assert missing == ["Key words"]
    assert "Not found in the guide: Key words" in page
    # The rest of the sheet is still there.
    assert "Why build something that big?" in page


def test_a_guide_with_nothing_to_warn_about_is_not_a_broken_guide():
    """Warnings are the one section a guide legitimately comes without: a source
    with nothing disputable in it has nothing to say there."""
    quiet = GUIDE.split("**7. Warnings**")[0]
    page, missing = build(quiet, subject="A", week=1, child="N")
    assert missing == []
    assert "Things to watch for" not in page


def test_material_from_a_model_never_becomes_markup():
    """Everything on this page was written by a model into a database field."""
    nasty = (
        "**1. Learning objective**\n"
        '<script>alert("x")</script> explain & compare <b>this</b>\n\n'
        "**4. Session sequence**\n"
        "| Time | <img src=x onerror=alert(1)> |\n"
        "|---|---|\n"
        "| 0-5 | fine |\n"
    )
    page, _ = build(nasty, subject='<b>Subject</b>', week=1, child="N & co")
    assert "<script>" not in page
    assert "onerror" not in page or "&lt;img" in page
    assert "&lt;script&gt;" in page
    assert "explain &amp; compare" in page
    # The subject and the child go through the same door.
    assert "&lt;b&gt;Subject&lt;/b&gt;" in page
    assert "N &amp; co" in page
    # And the emphasis that is meant to survive, survives.
    assert "<strong>" in as_html("**bold**")
    assert "<em>" in as_html("*slanted*")


def test_a_table_in_the_guide_becomes_a_table_on_the_sheet():
    page, _ = build(GUIDE, subject="A", week=1, child="N")
    assert "<table>" in page
    assert "<th>Time</th>" in page
    assert "<td>0-5</td>" in page
    # The dashed rule under the header is a rule, not a row.
    assert page.count("<tr>") == 3


def test_a_list_stays_a_list_and_prose_stays_prose():
    assert as_html("- one\n- two") == "<ul><li>one</li><li>two</li></ul>"
    assert as_html("1. one\n2. two") == "<ul><li>one</li><li>two</li></ul>"
    assert as_html("just a sentence") == "<p>just a sentence</p>"
    assert as_html("") == ""


def test_the_page_says_who_and_which_week_it_is_for():
    page, _ = build(GUIDE, subject="Ancient history", week=8, child="Nora",
                    material="The Pyramids Were Never Tombs")
    assert "Ancient history — week 8" in page
    assert "Nora" in page
    assert "The Pyramids Were Never Tombs" in page
    # And it prints: the rules that matter on paper are declared.
    assert "@media print" in page
    assert "break-inside:avoid" in page
