"""Drawing a course, and the one thing in a drawing that can go badly wrong.

Nothing here calls a model, so most of the ways this file could be wrong are
cosmetic and a person notices them by looking. Two are not:

  * **the text is not text.** Every word on this page — objectives, unit titles,
    the subject's own name — was written by a model into a database field and is
    dropped into markup. An objective with an angle bracket in it stops being an
    objective and starts being markup, and the failure is silent: the page still
    renders, just not as the drawing it was meant to be. It is the same class of
    hole the child view has been guarded against since phase B, in a file that
    did not exist then.
  * **a week goes missing.** A map that quietly leaves out the weeks no unit
    claimed is worse than the list it replaces, because a list cannot hide a row
    and a picture can. Every week in has to be a week out.
"""

import re

from syllabus_map import draw, lines_of, safe

FLAT = [
    {"number": 1, "objective": "explain how the first cities fed themselves",
     "approved": True, "builds_on": [], "unit": None},
    {"number": 2, "objective": "compare the laws of two Mesopotamian cities",
     "approved": True, "builds_on": [1], "unit": None},
    {"number": 3, "objective": "describe how the Nile decided where people lived",
     "approved": False, "builds_on": [], "unit": None},
]

UNITS = [
    {"position": 1, "title": "Mesopotamia", "idea": "Where writing and law appear"},
    {"position": 2, "title": "Egypt", "idea": None},
]
STRUCTURED = [
    {**FLAT[0], "unit": UNITS[0]},
    {**FLAT[1], "unit": UNITS[0]},
    {**FLAT[2], "unit": UNITS[1]},
    {"number": 4, "objective": "justify why the pyramids were not tombs",
     "approved": True, "builds_on": [2, 3], "unit": UNITS[1]},
]


def test_an_objective_with_markup_in_it_stays_an_objective():
    """The one hole worth guarding in a file that draws.

    Everything here was written by a model. An angle bracket that survives is
    markup, and the page still renders — just not as the drawing it was meant to
    be, and with nothing to say so.
    """
    nasty = [{
        "number": 1,
        "objective": '</text><script>alert("x")</script> & compare <b>this</b>',
        "approved": True,
        "builds_on": [],
        "unit": None,
    }]
    svg = draw('A subject called "<odd>" & co', nasty)
    assert "<script>" not in svg
    assert "</text><script>" not in svg
    assert "&lt;script&gt;" in svg
    assert "&amp; compare" in svg
    # The subject's own name goes through the same door.
    assert "&quot;&lt;odd&gt;&quot; &amp; co" in svg
    # And what is left is a single well-formed element.
    assert svg.count("<svg") == 1 and svg.rstrip().endswith("</svg>")


def test_safe_escapes_all_five_and_not_only_the_three():
    """The same string is used in content and in attributes.

    Escaping only `& < >` is correct for content and wrong for an attribute, and
    remembering which a given call site is would be a thing to get wrong later.
    """
    assert safe("""a<b>c&d"e'f""") == "a&lt;b&gt;c&amp;d&quot;e&apos;f"
    assert safe(None) == ""
    assert safe(7) == "7"
    # Ampersands are escaped once, not twice.
    assert safe("&lt;") == "&amp;lt;"


def test_every_week_is_drawn_including_the_ones_no_unit_claimed():
    """A picture can hide a row where a list cannot. This one may not."""
    orphan = {"number": 5, "objective": "a week outside every unit",
              "approved": False, "builds_on": [], "unit": None}
    svg = draw("Ancient history", STRUCTURED + [orphan], UNITS)
    for week in STRUCTURED + [orphan]:
        assert f">{week['number']}</text>" in svg, f"week {week['number']} missing"
    assert "a week outside every unit" in svg


def test_a_syllabus_with_no_units_draws_as_the_sequence_it_is():
    """Every syllabus in the database predates units. None may break."""
    svg = draw("Ancient history", FLAT)
    assert svg.count("<svg") == 1
    assert "class=\"spine\"" not in svg, "no units, no unit spines"
    for week in FLAT:
        assert f">{week['number']}</text>" in svg
    assert "3 weeks · 2 approved" in svg
    assert "units" not in svg.split("</text>")[1]


def test_units_are_drawn_with_their_idea_and_a_spine_each():
    svg = draw("Ancient history", STRUCTURED, UNITS)
    assert "1. Mesopotamia" in svg
    assert "2. Egypt" in svg
    assert "Where writing and law appear" in svg
    assert svg.count('class="spine"') == 2
    assert "4 weeks · 3 approved · 2 units" in svg


def test_what_builds_on_what_is_drawn_only_when_both_ends_are_on_the_page():
    """A line going nowhere reads as a mistake in the course, not in the data."""
    with_arcs = draw("Ancient history", STRUCTURED, UNITS)
    # Week 2 builds on 1, week 4 on 2 and 3: three arcs.
    assert with_arcs.count('class="arc"') == 3

    dangling = [{**FLAT[0], "builds_on": [99]}]
    assert draw("Ancient history", dangling).count('class="arc"') == 0


def test_an_unapproved_week_says_so_in_words_and_not_only_in_colour():
    """Anyone who cannot tell tint from white has to be able to read it."""
    svg = draw("Ancient history", FLAT)
    assert svg.count("not approved") == 1
    assert svg.count('class="week done"') == 2


def test_a_long_objective_is_cut_at_a_word_and_marked_as_cut():
    long = "explain " + "the causes and consequences of the collapse " * 4
    drawn = lines_of(long)
    assert len(drawn) == 2
    assert drawn[-1].endswith("…")
    # Cut at a word, not through one.
    assert "  " not in " ".join(drawn)
    # A short one is left alone.
    assert lines_of("explain the Nile") == ["explain the Nile"]
    assert lines_of("") == [""]


def height_of(svg: str) -> float:
    found = re.search(r'height="([\d.]+)"', svg)
    assert found, "the drawing has to declare its own height"
    return float(found.group(1))


def test_the_drawing_grows_with_the_course_and_nothing_lands_outside_it():
    small = draw("A", FLAT)
    big = draw("A", FLAT * 4)
    assert height_of(big) > height_of(small)
    # Every y that carries text is inside the box that was declared for it.
    for svg in (small, big):
        top = height_of(svg)
        for y in re.findall(r'<text[^>]*\by="([\d.]+)"', svg):
            assert 0 < float(y) < top
