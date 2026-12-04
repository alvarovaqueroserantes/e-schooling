"""Narration, and the two things that would quietly ruin it.

Narration asks the child to *produce* what they understood rather than recognise
it among three options. That only works if two things hold, and both fail
silently rather than loudly:

  * the child must never see what they are supposed to say. The note ends with
    "What to listen for" — a list of the expected answer — and if that reaches
    the child, the narration has become a reading comprehension test with the
    answers printed above the questions. Nothing errors. It just stops being an
    assessment.
  * a child assessed one way must not be given the other. Generating a quiz for
    a Charlotte Mason family is not a crash, it is a minute of a shared GPU spent
    on material nobody asked for, every week, per child.
"""

import app
import formats as material
import pytest
from generate_guide import session_minutes


def test_what_the_adult_listens_for_never_reaches_the_child():
    """The list of expected answers is stripped, the invitation is not."""
    note = (
        "**Tell it back**\n"
        "Tell me what you remember, in your own words.\n\n"
        "**If you get stuck**\n"
        "- Where does the story begin?\n\n"
        "## What to listen for\n"
        "- That Enkidu was made from clay\n"
        "- The order of the fight\n"
    )
    clean = app.without_answer_key(note)
    assert "What to listen for" not in clean
    assert "made from clay" not in clean
    # And the child keeps everything that was written for them.
    assert "in your own words" in clean
    assert "Where does the story begin?" in clean


@pytest.mark.parametrize(
    "heading",
    ["## What to listen for", "### What to listen for", "**What to listen for**"],
)
def test_the_adult_section_is_caught_in_every_shape_the_model_writes_it(heading):
    note = f"Tell it back.\n\n{heading}\n- the names of the gods\n"
    clean = app.without_answer_key(note)
    assert "names of the gods" not in clean
    assert "Tell it back." in clean


def test_a_child_only_gets_the_assessment_they_are_set_to():
    """The story goes to everyone; how they are asked is the child's own.

    A family can want narration for the seven-year-old who cannot write much yet
    and a quiz for the twelve-year-old, and neither is the platform's choice.
    """
    assert material.materials_for("quiz") == ["story", "quiz"]
    assert material.materials_for("narration") == ["story", "narration"]
    assert sorted(material.materials_for("both")) == ["narration", "quiz", "story"]
    # Every one of them names a real format, so a preference can never ask for
    # something that does not exist.
    for setting in list(material.ASSESSMENTS) + [None, "", "nonsense"]:
        for key in material.materials_for(setting):
            assert key in material.MATERIALS
        # And the columns they are stored in are real ones, which is what the
        # readiness check and the delete both walk.
        assert material.fields_for(setting) == [
            material.MATERIALS[k][1] for k in material.materials_for(setting)
        ]


def test_a_profile_with_no_preference_is_read_as_a_quiz():
    """Profiles written before the column existed carry nothing.

    Migration 011 backfills them, but the reader does not get to assume the
    migration ran: defaulting here is what keeps an old row from generating
    nothing at all — and an unknown value is read the same way, because the
    alternative is a child with no assessment and no error either.
    """
    assert material.materials_for(None) == ["story", "quiz"]
    assert material.materials_for("") == ["story", "quiz"]
    assert material.materials_for("narrative") == ["story", "quiz"]


def test_a_session_is_as_long_as_the_child_can_sit_still():
    """The guide prompt used to say 45 minutes for every age there is.

    Which is a lesson written for a twelve-year-old handed to a six-year-old: it
    gets abandoned halfway, and what the child learns is that the work does not
    get finished.
    """
    assert session_minutes(6) == 20
    assert session_minutes(8) == 20
    assert session_minutes(9) == 30
    assert session_minutes(11) == 30
    assert session_minutes(12) == 45
    assert session_minutes(17) == 45
    # It never shrinks with age, which is the one shape that would be absurd.
    lengths = [session_minutes(a) for a in range(2, 22)]
    assert lengths == sorted(lengths)


def test_the_length_is_stated_and_not_left_to_be_inferred():
    """Inferring it is the kind of quiet judgement that comes out differently
    every run — so it goes into the profile as a number."""
    from generate_guide import profile_block

    block = profile_block({"age": 7, "language": "en-US"}, "History", None)
    assert "Session length: no more than 20 minutes" in block


def test_a_narration_child_is_ready_without_a_quiz_they_will_never_get():
    """The readiness check used to ask every week for a story AND a quiz.

    A child set to narration has no quiz and never will, so every week of their
    course would have read as unprepared: nothing on `/today`, nothing due, and
    no error anywhere to say why.
    """
    week = {"story_note": "note:a", "narration_note": "note:b"}
    assert material.ready(week, "narration") is True
    assert material.ready(week, "quiz") is False, "this one really is missing a quiz"
    assert material.ready(week, "both") is False

    both = {"story_note": "note:a", "narration_note": "note:b", "quiz_note": "note:c"}
    assert all(material.ready(both, how) for how in ("quiz", "narration", "both"))
    # And a week with nothing is ready for nobody.
    assert not any(material.ready({}, how) for how in material.ASSESSMENTS)


def test_erasing_a_child_reaches_every_note_they_could_have():
    """Not the ones they are assessed by today.

    A child set to quiz for a term and to narration after has notes of both
    kinds, and the delete walks a fixed list. When that list was written by hand
    it went stale the day narration arrived, and the narration notes would have
    survived a request to erase the child.
    """
    fields = material.every_field()
    assert "guide_note" in fields, "the adult's guide is the child's data too"
    for _, column, _ in material.MATERIALS.values():
        assert column in fields
    # Whatever they were ever set to, nothing they could hold is missed.
    for how in list(material.ASSESSMENTS) + [None]:
        assert set(material.fields_for(how)) <= set(fields)
    assert len(fields) == len(set(fields)), "a column walked twice deletes twice"


def test_a_debate_is_reachable_by_the_delete_but_never_generated_with_the_rest():
    """It is in the vocabulary and out of the two lists that drive generation.

    Both halves matter. In `MATERIALS`, so erasing a child takes their debates
    with it and so "we did the debate" is a session somebody can record. Out of
    `ALWAYS` and `ASSESSMENTS`, because most weeks have nothing genuinely open to
    argue and which claim to argue is the adult's call, not a default.
    """
    assert "debate" in material.MATERIALS
    assert "debate_note" in material.every_field()
    assert "debate" not in material.ALWAYS
    assert not any("debate" in wanted for wanted in material.ASSESSMENTS.values())
    for how in list(material.ASSESSMENTS) + [None]:
        assert "debate" not in material.materials_for(how)
    # And a week is ready without one.
    assert material.ready({"story_note": "n:a", "quiz_note": "n:b"}, "quiz") is True
