"""Reading aloud, and the reason the child guard had to move to get here.

Speech itself is not what these test. Kokoro either speaks or it does not, and
that is visible the moment anybody listens. What is not visible is the two ways
this feature could quietly do harm:

  * **audio is a child surface, and it did not look like one.** The guard that
    keeps an answer key off the child's page lived next to that page, because a
    page was the only way anything reached a child. Generate audio from the raw
    note and the quiz's answers get read out, warmly, to the child who was
    supposed to work them out. Nothing errors; it just stops being a quiz.
  * **markup read out as words.** "hash hash the gift of the Nile", "asterisk
    asterisk Ra asterisk asterisk". A six-year-old who cannot read is exactly the
    listener who cannot tell that those are not part of the story.

And one about the dependency: the extra is a choice, so its absence has to be a
sentence rather than a traceback.
"""

import re

import pytest
import read_aloud
from read_aloud import MARKUP, NotInstalled, about, speakable

QUIZ = """1. Which part of the pyramid is called the Ben Ben?
a) The king's chamber
b) The top pyramidion

**Answers**

1. Correct: (b) "The top pyramidion"
   Why: the source says the Ben Ben sits at the top.
"""

NARRATION = """**Tell it back**
Tell me what you remember, in your own words.

## What to listen for
- That the pyramid was a temple
"""


def test_the_answer_key_is_never_read_out_loud():
    """The whole reason `for_the_child` moved out of the page.

    A quiz spoken from its raw note reads the answers to the child three
    sentences after the question, in a pleasant voice.
    """
    spoken = speakable(QUIZ)
    assert "Answers" not in spoken
    assert "Correct" not in spoken
    assert "top pyramidion" in spoken, "the option itself is still a question"
    assert "Which part of the pyramid" in spoken


def test_what_the_adult_listens_for_is_not_read_out_either():
    spoken = speakable(NARRATION)
    assert "What to listen for" not in spoken
    assert "was a temple" not in spoken
    assert "in your own words" in spoken


def test_markup_is_not_spoken_as_words():
    """A listener who cannot read cannot tell that these are not the story."""
    spoken = speakable(
        "# The gift of the Nile\n\n"
        "Long ago **Ra** rose over the *black earth*.\n\n"
        "- The river flooded\n"
        "- The people waited\n\n"
        "---\n\n"
        "See [the source](https://example.com/x) for more.\n"
    )
    for noise in ("#", "**", "---", "https://", "[", "]"):
        assert noise not in spoken, noise
    # And the words themselves all survive.
    for word in ("The gift of the Nile", "Ra", "black earth", "The river flooded",
                 "the source"):
        assert word in spoken, word


def test_nothing_but_markup_leaves_nothing_to_read():
    assert speakable("###\n\n---\n") == ""
    assert speakable("") == ""
    assert speakable(None) == ""


def test_how_long_it_will_take_is_only_ever_said_about_the_wait():
    """An estimate is fine before it starts and a lie once the file exists.

    The finished length is read off the file, so the two numbers can differ and
    only one of them ever claims to be a measurement.
    """
    # Measured: 2,742 characters came out as 170 seconds of speech.
    assert 2.0 < about("x" * 2742) < 4.0
    assert about("") == 0.0
    # It grows with the text and never shrinks.
    lengths = [about("x" * n) for n in range(0, 4000, 250)]
    assert lengths == sorted(lengths)


def test_without_the_extra_it_says_so_instead_of_falling_over(monkeypatch):
    """`uv sync --extra audio` is a choice, and torch is most of a gigabyte."""
    import builtins

    real = builtins.__import__

    def missing(name, *rest):
        if name in ("kokoro", "soundfile"):
            raise ImportError(f"No module named {name!r}")
        return real(name, *rest)

    monkeypatch.setattr(builtins, "__import__", missing)
    with pytest.raises(NotInstalled) as why:
        read_aloud.to_file("Long ago, before there were cities.", "/tmp/x.mp3")
    assert "uv sync --extra audio" in str(why.value)


def test_it_refuses_to_write_a_file_with_nothing_in_it():
    """And it refuses **before** looking for the audio extra, on purpose.

    This failed in a fresh clone. Reading aloud is an optional extra, so on a
    machine without it the import blew up first and this guard was never
    reached — `NotInstalled` where a `ValueError` was expected. A check that
    needs nothing installed has no business queueing behind one that does, and
    the order is what this test is really holding.
    """
    with pytest.raises(ValueError):
        read_aloud.to_file("   \n\n  ", "/tmp/x.mp3")


def test_the_format_is_the_one_that_does_not_segfault():
    """`libsndfile 1.2.2` as installed crashes writing OGG — exit 139, nothing to
    catch. Pinned here so nobody swaps it back for being smaller."""
    assert read_aloud.FORMAT == "MP3"
    assert read_aloud.SUFFIX == ".mp3"
    assert read_aloud.RATE == 24_000, "Kokoro's own rate; a mismatch is a chipmunk"


def test_every_markup_rule_is_a_compiled_pattern_and_a_replacement():
    for pattern, instead in MARKUP:
        assert isinstance(pattern, re.Pattern)
        assert isinstance(instead, str)
