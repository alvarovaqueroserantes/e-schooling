"""A timeline, where the interesting failure is confident precision.

Every other format here fails by being vague. This one fails by being exact and
wrong: a model asked for a timeline produces dates, some right and some off by a
century, and **nothing in the output tells them apart**. A wrong date reads
exactly like a right one, and it gets printed and put in front of a child.

So the model may phrase and may not date. Every entry's date has to appear in the
source it came from — literally, because a date is a short exact string and
"close enough" is how a century goes missing. These tests are about that check
and the two ways it could be too kind:

  * too kind about the era — 2500 BCE and 2500 CE are five thousand years apart
    and differ by one letter;
  * too kind about the shape — "2,500 B.C." and "2500 BCE" are the same date said
    twice, and a check that called them different would throw away entries that
    are right.
"""

from timeline import (
    draw,
    gap_between,
    in_source,
    keep,
    normalised,
    passages,
    when,
)

SOURCE = (
    "Video: https://example.com/x\n"
    "[0:12] Okay, so the Great Pyramid was built about 2500 BCE, that's 4500 "
    "years ago, by a pharaoh named Khufu. [1:30] And from 2500 until 1400 CE it "
    "was the tallest building. [4:02] Because in about 2200 BCE, the 4.2 "
    "kilo-year event brought a drought."
)


def test_a_date_the_source_does_not_say_never_reaches_the_timeline():
    """The whole guard. A model that dates confidently and wrongly is the risk."""
    assert in_source("2500 BCE", SOURCE) is True
    assert in_source("2200 BCE", SOURCE) is True
    assert in_source("1400 CE", SOURCE) is True
    # Plausible, adjacent, and not in the material.
    assert in_source("2600 BCE", SOURCE) is False
    assert in_source("332 BCE", SOURCE) is False
    assert in_source("the 3rd century BCE", SOURCE) is False
    assert in_source("", SOURCE) is False
    assert in_source("sometime in the Old Kingdom", SOURCE) is False


def test_the_era_is_not_close_enough():
    """One letter, five thousand years."""
    assert in_source("2500 CE", SOURCE) is False
    assert when("2500 BCE") == -2500
    assert when("2500 CE") == 2500
    assert normalised("2500 BCE") != normalised("2500 CE")


def test_the_same_date_written_differently_is_the_same_date():
    """A check that called these different would drop entries that are right."""
    for shape in ("2500 BCE", "2500 BC", "2,500 B.C.", "2500BCE"):
        assert when(shape) == -2500, shape
        assert in_source(shape, SOURCE) is True, shape


def test_a_century_and_a_decade_are_dates_too():
    assert when("the 3rd century BCE") == -250
    assert when("the 3rd century") == 250
    assert when("the 1920s") == 1925
    assert when("not a date at all") is None
    assert when("") is None


def test_our_own_marks_are_not_the_speakers_words():
    """`[1:30]` is a position mark we wrote into the transcript. It is not 1:30
    on any clock in the story, and it must not become a date."""
    found = passages(SOURCE)
    assert found and all("[0:12]" not in p for p in found)
    assert all("Video:" not in p for p in found)


def test_only_dated_stretches_are_shown_to_the_model():
    """It cannot write an entry about an undated passage because it never gets
    one. That is half the guard, before anything is verified."""
    assert passages("Nothing here has a year in it at all.") == []
    for piece in passages(SOURCE):
        assert any(mark in piece for mark in ("2500", "1400", "2200"))


def test_entries_are_dropped_and_counted_rather_than_quietly_shortened():
    sources = {"source:a": SOURCE}
    entries = [
        {"date": "2500 BCE", "what": "The Great Pyramid was built.", "source": "source:a"},
        {"date": "2200 BCE", "what": "A drought began.", "source": "source:a"},
        # The two the guard exists for.
        {"date": "3100 BCE", "what": "Egypt was unified.", "source": "source:a"},
        {"date": "2500 CE", "what": "Something in the future.", "source": "source:a"},
        # And the half-formed ones.
        {"date": "2500 BCE", "what": "", "source": "source:a"},
        {"date": "", "what": "No date at all.", "source": "source:a"},
    ]
    kept, dropped = keep(entries, sources)
    assert [e["date"] for e in kept] == ["2500 BCE", "2200 BCE"]
    assert len(dropped) == 4
    # And what survived is in order, oldest first.
    assert [e["year"] for e in kept] == [-2500, -2200]


def test_an_entry_from_a_source_that_is_not_its_own_is_dropped():
    """The date has to be in *its* source, not in any of them."""
    entries = [{"date": "2500 BCE", "what": "x", "source": "source:b"}]
    kept, dropped = keep(entries, {"source:a": SOURCE, "source:b": "no dates here"})
    assert kept == [] and len(dropped) == 1


def test_the_page_says_how_many_were_left_out():
    """Hiding it would make what survived look more complete than it is."""
    page = draw([], subject="Ancient history", dropped=3)
    assert "3 entries left out" in page
    assert "No dated events" in page
    one = draw([], subject="A", dropped=1)
    assert "1 entry left out" in one


def test_a_long_gap_is_said_because_it_cannot_be_drawn():
    """On any axis that fits four thousand years, everything ancient is one
    pixel. Words carry what a scale cannot."""
    assert gap_between(-2500, 1400) == "about 3 thousand years later"
    assert gap_between(-2500, -2200) == "about 300 years later"
    # Short hops are not remarked on, and an unknown year says nothing.
    assert gap_between(-2500, -2480) is None
    assert gap_between(None, 1400) is None
    assert gap_between(-2500, None) is None

    page = draw(
        [
            {"date": "2500 BCE", "what": "Built.", "year": -2500},
            {"date": "1400 CE", "what": "Overtaken.", "year": 1400},
        ],
        subject="A",
    )
    assert "about 3 thousand years later" in page


def test_nothing_a_model_wrote_becomes_markup():
    page = draw(
        [{
            "date": "<b>2500 BCE</b>",
            "what": '<script>alert("x")</script> & built',
            "year": -2500,
            "title": "<i>A source</i>",
        }],
        subject="<b>S</b>",
    )
    assert "<script>" not in page
    assert "&lt;script&gt;" in page
    assert "&amp; built" in page
    assert "&lt;i&gt;A source&lt;/i&gt;" in page
    assert "&lt;b&gt;S&lt;/b&gt;" in page


def test_the_page_says_what_it_vouches_for_and_what_it_does_not():
    """A printed timeline looks authoritative, and this one is — about dates.

    The words around them are the transcript's, mis-hearings included: this
    material calls Khufu "Curfew" and Cannae "Canaan". Saying so on the page
    beats a child copying it into a notebook.
    """
    page = draw([{"date": "2500 BCE", "what": "Built.", "year": -2500}], subject="A")
    assert "nothing is dated by the model" in page
    assert "mis-hearings" in page
    # An empty timeline has nothing to vouch for.
    assert "mis-hearings" not in draw([], subject="A")
