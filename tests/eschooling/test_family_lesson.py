"""One sitting, several children — and the two ways it fails without a sound.

A family lesson is the one place a model is handed more than one child at a time,
and both of the things that go wrong there are silent:

  * **a name reaching the model.** Document 05's rule has held everywhere so far
    because `profile_block()` is the only door, and there is one child behind it.
    With three children the temptation is to label the blocks with their names,
    because otherwise the adult cannot tell which is which — and then the names
    are in the prompt. The letters exist to have both.
  * **the shared part pitched at the wrong child.** If the older one sets the
    length, the six-year-old stops listening a third of the way in and the rest
    of the family watches them fidget. Nothing errors; the session just does not
    work, and the adult has no way to tell it was the software's doing.
"""

from generate_family_lesson import family_block, labelled, with_names

NORA = {"id": "student_profile:a", "name": "Nora", "age": 9,
        "description": "reads fluently, gets lost with the abstract"}
OWEN = {"id": "student_profile:b", "name": "Owen", "age": 14,
        "interests": ["archaeology", "arguing"]}
SAM = {"id": "student_profile:c", "name": "Sam", "age": 6}


def test_no_child_name_ever_reaches_the_model():
    """The block is what gets sent. Not one name may be in it."""
    block = family_block([OWEN, NORA, SAM], objective="explain why the Nile mattered")
    for child in (NORA, OWEN, SAM):
        assert child["name"] not in block
    # What does go: ages, descriptions, interests.
    assert "gets lost with the abstract" in block
    assert "archaeology" in block
    assert "explain why the Nile mattered" in block


def test_the_children_are_lettered_youngest_first():
    """The order the guide is read in is the order they leave the table in."""
    assert [(letter, p["name"]) for letter, p in labelled([OWEN, NORA, SAM])] == [
        ("A", "Sam"),
        ("B", "Nora"),
        ("C", "Owen"),
    ]


def test_the_youngest_sets_the_length_of_the_shared_part():
    """Six, nine and fourteen sit together for twenty minutes, not forty-five.

    The oldest child's forty-five is what the room would take if the number came
    from the wrong end, and a six-year-old asked for forty-five stops listening
    at twenty.
    """
    block = family_block([OWEN, NORA, SAM], None)
    assert "must not run over 20 minutes" in block
    # And the older ones' own stretches are still there, for what they do after.
    assert "45 minutes" in block
    assert "30 minutes" in block

    # Without the six-year-old, the nine-year-old sets it.
    assert "must not run over 30 minutes" in family_block([OWEN, NORA], None)


def test_the_names_come_back_before_an_adult_reads_it():
    """The letters are for the model. They are useless to the person teaching.

    And they cannot be resolved by age either, which is the case worth testing:
    two children the same age are two different students, which is why the
    profile carries a description and not just a number.
    """
    written = (
        "## Together\nRead the first half aloud.\n\n"
        "### A (6)\nWhat to ask for: two things they remember.\n\n"
        "### B (9)\nWhat to ask for: the order of events.\n\n"
        "### C (14)\nWhat to ask for: an argument with the narrator.\n"
    )
    named = with_names(written, [OWEN, NORA, SAM])
    assert "### Sam (6)" in named
    assert "### Nora (9)" in named
    assert "### Owen (14)" in named
    assert "### A (" not in named
    # The shared part is untouched.
    assert "Read the first half aloud." in named


def test_two_children_of_the_same_age_still_get_their_own_block():
    """Age alone does not identify them, which is the whole reason for letters."""
    emma = {"id": "student_profile:d", "name": "Emma", "age": 9}
    pairs = labelled([NORA, emma])
    assert {p["name"] for _, p in pairs} == {"Nora", "Emma"}
    assert len({letter for letter, _ in pairs}) == 2
    written = "### A (9)\nfirst\n\n### B (9)\nsecond\n"
    named = with_names(written, [NORA, emma])
    assert named.count("(9)") == 2
    assert "### A (" not in named and "### B (" not in named


def test_a_child_with_no_name_does_not_blank_the_guide():
    """A profile can be half-filled. Leaving the letter beats leaving nothing."""
    written = "### A (6)\nwhat they do\n"
    assert with_names(written, [{"id": "x", "age": 6}]) == written


def test_a_heading_that_merely_starts_with_a_capital_is_not_a_child():
    """`## A Day at the Museum` is a heading. Child A is `### A (6)`.

    A substitution loose enough to catch the first is loose enough to rewrite
    every heading in the guide, and the adult would read “## Sam Day at the
    Museum” and not know why.
    """
    written = (
        "## A Day at the Museum\n"
        "Bring a notebook.\n\n"
        "### A (6)\nwhat they do\n\n"
        "## Bring these\n- a pencil\n"
    )
    named = with_names(written, [SAM, {"id": "y", "name": "Bea", "age": 12}])
    assert "## A Day at the Museum" in named
    assert "## Bring these" in named
    assert "### Sam (6)" in named


def test_a_timestamp_the_model_invented_is_noticed():
    """The one rule the whole project rests on: the model never cites.

    A time it wrote from memory is that rule slipping, and it cannot be repaired
    — a wrong mark cannot be corrected into a right one. So it is counted and
    said, and the adult who would otherwise go to 4:12 and find nothing there is
    told first.
    """
    from generate_family_lesson import LOOSE_MARK

    assert LOOSE_MARK.findall("as explained at 0:50 and again around 12:34") == [
        "0:50",
        "12:34",
    ]
    assert LOOSE_MARK.findall("see p. 47 and page 12") == ["p. 47", "page 12"]
    # And what is not a citation stays out of it.
    for innocent in (
        "the shared part takes 20 minutes",
        "read the first 3 minutes",
        "a ratio of 3 to 1",
        "Together - 20 minutes",
    ):
        assert LOOSE_MARK.findall(innocent) == [], innocent


def test_a_child_named_in_prose_gets_their_name_back_too():
    written = "## If it goes wrong\n- Ask Child A to point at the sarcophagus.\n"
    named = with_names(written, [SAM, {"id": "y", "name": "Bea", "age": 12}])
    assert "Ask Sam to point" in named
