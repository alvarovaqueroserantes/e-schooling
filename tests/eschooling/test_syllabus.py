"""Reading a plan out of a model's prose, and refusing the parts that are wrong.

The sequencer's output is the one place in this project where a model decides
something structural: which source teaches which week, in what order, and now
which weeks go together and what depends on what. Everything downstream trusts
it, so what matters is not that it parses — it is what it throws away.

Three shapes of wrong, each of which reads as a perfectly good plan if you let it
through:

  * **a unit that overlaps another.** A week can only belong to one, so the
    second assignment silently wins and a week quietly changes unit.
  * **a week that builds on a later one.** Not a progression, a cycle: the "you
    have not prepared week 3 yet" warning would point forwards for ever.
  * **a field the model only half-adopted.** `AFTER` arrived after the rest of
    the format, and a pattern demanding it would have stopped matching the lines
    written without it — dropping half the plan with no error at all. That is
    twice now that a newly-required field silently ate output, so it is the case
    these tests spend the most on.
"""

from sequence_curriculum import (
    block_of,
    depends,
    parse_blocks,
    parse_plan,
    what_the_plan_says,
)

CANDIDATES = [{"id": f"source:{n}", "title": f"Source {n}"} for n in range(1, 21)]

PLAN = """The unit starts with what a child can see and ends with why it mattered.

BLOCK 1 | Mesopotamia | 1-2 | Where writing and law first appear.
WEEK 1 | SOURCE 3 | AFTER - | explain how the first cities fed themselves
WEEK 2 | SOURCE 7 | AFTER 1 | compare the laws of two Mesopotamian cities
BLOCK 2 | Egypt | 3-4 | A river, and a state built to manage it.
WEEK 3 | SOURCE 5 | AFTER - | describe how the Nile decided where people lived
WEEK 4 | SOURCE 9 | AFTER 2,3 | justify why the pyramids were not built by slaves
"""


def test_a_plan_is_read_into_units_and_weeks():
    blocks, complaints = parse_blocks(PLAN, weeks=4)
    assert complaints == []
    assert [b["position"] for b in blocks] == [1, 2]
    assert blocks[0]["title"] == "Mesopotamia"
    assert blocks[0]["idea"].startswith("Where writing")
    assert (blocks[1]["first"], blocks[1]["last"]) == (3, 4)

    plan, complaints = parse_plan(PLAN, CANDIDATES, weeks=4, blocks=blocks)
    assert complaints == []
    assert [w["week"] for w in plan] == [1, 2, 3, 4]
    assert [w["block"] for w in plan] == [1, 1, 2, 2]
    assert [w["builds_on"] for w in plan] == [[], [1], [], [2, 3]]
    assert plan[0]["source"]["id"] == "source:3"


def test_a_line_written_without_the_new_field_still_counts():
    """`AFTER` is optional and has to stay optional.

    The model does not adopt a new field all at once: for a while it writes some
    lines with it and some without. A pattern that demanded it would match half
    the plan and drop the other half with no error — which is exactly how the
    quiz stopped being shuffled, twice.
    """
    mixed = (
        "WEEK 1 | SOURCE 3 | explain how the first cities fed themselves\n"
        "WEEK 2 | SOURCE 7 | AFTER 1 | compare the laws of two cities\n"
    )
    plan, complaints = parse_plan(mixed, CANDIDATES, weeks=4)
    assert [w["week"] for w in plan] == [1, 2]
    assert plan[0]["builds_on"] == []
    assert plan[0]["objective"].startswith("explain how the first cities")
    assert "AFTER" not in plan[1]["objective"], "the field must not leak into the text"
    assert plan[1]["builds_on"] == [1]
    assert complaints == []


def test_a_week_cannot_build_on_one_that_has_not_happened():
    after, complaints = depends(3, "5,7")
    assert after == []
    assert len(complaints) == 2
    assert "does not come before it" in complaints[0]
    # Itself least of all.
    assert depends(3, "3")[0] == []
    # And the good ones survive alongside the bad.
    after, complaints = depends(5, "2,9,1")
    assert after == [1, 2]
    assert len(complaints) == 1


def test_no_dependency_is_written_several_ways_and_all_of_them_mean_none():
    for nothing in (None, "", "-", "  ", " - "):
        assert depends(4, nothing) == ([], [])
    # Repeats collapse rather than being stored twice.
    assert depends(6, "2,2,3")[0] == [2, 3]


def test_two_units_claiming_the_same_week_do_not_both_get_it():
    """A week belongs to one unit. Letting the second win is silent and wrong."""
    overlapping = (
        "BLOCK 1 | Mesopotamia | 1-4 | one idea\n"
        "BLOCK 2 | Egypt | 3-6 | another idea\n"
    )
    blocks, complaints = parse_blocks(overlapping, weeks=6)
    assert [b["position"] for b in blocks] == [1]
    assert len(complaints) == 1
    assert "overlaps weeks [3, 4]" in complaints[0]


def test_a_unit_that_does_not_fit_the_course_is_dropped_not_clamped():
    """A model that wrote 1-40 of a 30-week course misread the brief.

    Quietly reading it as 1-30 hides that, and hands back a plan that looks
    deliberate.
    """
    blocks, complaints = parse_blocks("BLOCK 1 | Everything | 1-40 | idea\n", weeks=30)
    assert blocks == []
    assert "not inside 1-30" in complaints[0]
    # Backwards is not a range either.
    blocks, complaints = parse_blocks("BLOCK 1 | Backwards | 6-2 | idea\n", weeks=30)
    assert blocks == []
    assert complaints


def test_a_unit_with_no_idea_is_still_a_unit():
    """The sentence is worth having and is not worth refusing a plan over."""
    blocks, complaints = parse_blocks("BLOCK 1 | Mesopotamia | 1-4\n", weeks=8)
    assert len(blocks) == 1
    assert blocks[0]["idea"] is None
    assert complaints == []


def test_a_plan_with_no_units_at_all_is_the_flat_list_it_was_yesterday():
    """Every syllabus in the database predates units. None of them may break."""
    flat = (
        "WEEK 1 | SOURCE 3 | explain how the first cities fed themselves\n"
        "WEEK 2 | SOURCE 7 | compare the laws of two cities\n"
    )
    blocks, complaints = parse_blocks(flat, weeks=4)
    assert blocks == [] and complaints == []
    plan, complaints = parse_plan(flat, CANDIDATES, weeks=4, blocks=blocks)
    assert [w["week"] for w in plan] == [1, 2]
    assert all(w["block"] is None for w in plan)
    assert complaints == []


def test_a_week_no_unit_claims_keeps_its_place():
    blocks, _ = parse_blocks("BLOCK 1 | Mesopotamia | 1-2 | idea\n", weeks=4)
    assert block_of(1, blocks) == 1
    assert block_of(2, blocks) == 1
    assert block_of(3, blocks) is None


def test_the_old_refusals_still_refuse():
    """Out of range, repeated, and a source that is not in the catalogue."""
    bad = (
        "WEEK 99 | SOURCE 3 | AFTER - | out of range\n"
        "WEEK 1 | SOURCE 3 | AFTER - | the first one\n"
        "WEEK 1 | SOURCE 4 | AFTER - | the same week again\n"
        "WEEK 2 | SOURCE 900 | AFTER - | a source that does not exist\n"
    )
    plan, complaints = parse_plan(bad, CANDIDATES, weeks=8)
    assert [w["week"] for w in plan] == [1]
    assert plan[0]["objective"] == "the first one"
    assert len(complaints) == 3


# ------------------------------------------------- a plan that says little


def weeks_with(dependencies: list[list[int]]) -> list[dict]:
    return [
        {"week": n, "builds_on": after, "objective": "x", "block": 1}
        for n, after in enumerate(dependencies, 1)
    ]


def test_a_chain_of_dependencies_is_reported_as_saying_nothing():
    """`AFTER 1`, `AFTER 2`, `AFTER 3`… is the order with extra steps.

    It parses, it stores, and it is what the model hands back when it is going
    through the motions. Nobody would notice by reading eight rows of a table,
    and the person reading is the one deciding whether to run it again.
    """
    chain = weeks_with([[], [1], [2], [3], [4]])
    notes = what_the_plan_says(chain, blocks=[{"position": 1}, {"position": 2}], weeks=5)
    assert any("says no more than the order" in n for n in notes)


def test_a_real_progression_is_left_alone():
    uneven = weeks_with([[], [1], [], [1, 3], [2, 4]])
    notes = what_the_plan_says(uneven, blocks=[{"position": 1}, {"position": 2}], weeks=5)
    assert notes == []


def test_too_few_declared_dependencies_to_call_it_a_chain():
    """Three in a row is a short course, not a pattern worth remarking on."""
    short = weeks_with([[], [1], [2]])
    assert what_the_plan_says(short, blocks=[{"position": 1}], weeks=3) == []


def test_one_unit_for_a_whole_long_course_is_reported():
    plan = weeks_with([[], [1], [], [3], [], [5], [], [7]])
    notes = what_the_plan_says(plan, blocks=[{"position": 1}], weeks=8)
    assert any("single unit" in n for n in notes)
    # A short course is one unit on purpose, and gets no note for it.
    assert what_the_plan_says(weeks_with([[], [1]]), blocks=[{"position": 1}], weeks=2) == []
    # Neither does a long one that was actually split.
    assert not any(
        "single unit" in n
        for n in what_the_plan_says(
            plan, blocks=[{"position": 1}, {"position": 2}], weeks=8
        )
    )
