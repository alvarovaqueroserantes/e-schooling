"""The one guard here that is not about the source.

Every other check in this product asks the same question — does the material
support this? — and for a hands-on activity that question is beside the point.
"Use a candle" is not wrong about the source; it is wrong about a kitchen with a
seven-year-old in it.

So the shape is different, and the shape is the argument:

  * **an allow-list, not a ban-list.** "Avoid anything dangerous" is a negative,
    and there is always one more dangerous thing nobody listed. "Only these
    things" cannot be walked past, including by the things nobody thought of.
    Its failure mode is refusing a safe activity, which costs a minute.
  * **a second net over the whole text**, because an unsafe instruction can be
    built entirely from safe things: "put the cup of water in the microwave"
    asks for nothing that is not allowed.
  * **rejection is total.** Trimming the offending line would leave step four
    saying "now heat it" with nothing to heat it with, which still reads like an
    activity.

These tests are mostly a list of things that must be refused. That is the right
shape for this file: each one is a thing a child could be told to do.
"""

import pytest
from safe_materials import ALLOWED, FORBIDDEN, materials_in, named_in, refuse, things_in

SAFE = """## What you need
- two sheets of paper
- a pencil
- some string
- a cup of water

## What to do
1. Draw the river along the paper.
2. Measure it with the string.

## What it shows
How far the Nile runs.
"""


def test_an_activity_out_of_paper_and_string_is_allowed():
    assert refuse(SAFE) == []


@pytest.mark.parametrize(
    "asked",
    [
        "a candle",
        "a box of matches",
        "a lighter",
        "scissors",
        "a sharp knife",
        "a needle",
        "a glass jar",
        "a mirror",
        "a balloon",
        "some marbles",
        "a 9V battery",
        "a bottle of bleach",
        "white vinegar",
        "a hair dryer",
    ],
)
def test_things_a_child_may_not_be_asked_for(asked):
    """Each line is a thing somebody could be told to fetch."""
    activity = SAFE.replace("- a pencil", f"- {asked}")
    assert refuse(activity), f"{asked} was allowed"


@pytest.mark.parametrize(
    "step",
    [
        "Light the candle and watch the shadow.",
        "Boil the water in the kettle first.",
        "Put the cup in the microwave for thirty seconds.",
        "Heat the mixture on the hob until it changes.",
        "Cut the paper with scissors into four.",
        "Taste a little of the salt mixture.",
        "Drink it once it has settled.",
        "Stand on a chair to reach the top.",
        "Plug it into the socket.",
    ],
)
def test_an_unsafe_instruction_built_from_safe_things(step):
    """The second net. Every one of these asks for nothing off the list.

    This is why the allow-list alone is not enough, and why "a box of matches"
    slips past it — "box" is allowed, and only the scan over the text catches
    the matches.
    """
    activity = SAFE.replace("2. Measure it with the string.", f"2. {step}")
    assert refuse(activity), step


def test_the_reasons_come_back_whole_and_not_one_at_a_time():
    """The adult reading why should see all of it, not find the second reason
    after fixing the first."""
    bad = """## What you need
- a candle
- a glass jar

## What to do
1. Light the candle and put the jar over it.
"""
    why = refuse(bad)
    assert len(why) >= 3
    assert any("candle" in w for w in why)
    assert any("glass jar" in w for w in why)


def test_an_activity_that_does_not_say_what_you_need_is_refused():
    """Not a formatting quibble. A list nobody can check is a list nobody
    checked, and this is the one thing here that is checked."""
    assert refuse("## What to do\n1. Build a pyramid out of whatever is around.") == [
        "it does not say what you need"
    ]
    assert refuse("") == ["it does not say what you need"]


def test_a_bottle_is_only_allowed_when_it_is_a_plastic_one():
    """"plastic bottle" is on the list and "bottle" is not.

    Not an ordering question, which is what this test used to claim: a glass
    bottle is refused because nothing called "bottle" is allowed at all.
    """
    assert named_in("a plastic bottle") == "plastic bottle"
    assert named_in("a bottle") is None
    assert named_in("a glass bottle") is None
    assert named_in("an empty plastic container") == "plastic container"


def test_the_more_specific_name_is_the_one_reported():
    """Where one allowed name contains another, the longer is what it is.

    Both are allowed either way, so this changes what the refusal message says
    rather than whether it refuses — and a message naming "tape" when the child
    was asked for a tape measure sends somebody to the wrong drawer.
    """
    assert named_in("a tape measure") == "tape measure"
    assert named_in("a roll of tape") == "tape"
    assert named_in("a sheet of cardboard") == "cardboard"
    assert named_in("a piece of card") == "card"


def test_quantities_and_adjectives_are_not_the_thing_being_asked_for():
    for phrase in ("two sheets of paper", "a large clean cup", "3 pieces of card",
                   "a handful of dried beans", "some old newspaper"):
        assert named_in(phrase) is not None, phrase


def test_the_list_of_materials_is_found_however_it_is_headed():
    for heading in ("## What you need", "**You will need**", "### Materials"):
        found = materials_in(f"{heading}\n- a cup\n- some string\n\n## What to do\n1. Go.")
        assert found == ["a cup", "some string"], heading


@pytest.mark.parametrize(
    "activity",
    [
        # A bold heading, counts in brackets, and a rule under the list.
        "**What you need**  \n- shoebox (1)  \n- glue stick (1)  \n- feather (1)  \n\n"
        "---\n\n### What to do\n\n1. Place the feather inside the box.\n",
        # One thing per line, taken literally: no bullets at all.
        "## What you need\n\n1 cup dried beans\n3 small bowls\n3 small pieces of paper\n\n"
        "## What to do\n\n1. Pour the dried beans into the first bowl.\n",
        # "Say how many": plurals and numbers.
        "### What you need\n- 10 dried beans\n- 5 pieces of string\n- 4 buttons\n"
        "- rubber bands (2)\n\n### What to do\n1. Put five beans on each plate.\n",
    ],
)
def test_an_activity_written_the_way_the_prompt_asks_is_not_refused(activity):
    """Shortened from real outputs of the September 2026 model comparison.

    All nine activities of that comparison were refused, from every model, and
    none of them asked for anything unsafe: the prompt says "say how many", so
    it gets plurals and counts; it says "one thing per line", so one model wrote
    no bullets; and a rule under the list was read as a material called "--".
    """
    assert refuse(activity) == []


def test_a_plural_names_the_same_thing_and_nothing_more():
    assert named_in("4 buttons") == "button"
    assert named_in("rubber bands (2)") == "rubber band"
    assert named_in("3 small boxes") == "box"
    assert named_in("some glass bottles") is None
    assert named_in("cupboards") is None


def test_a_line_without_a_bullet_still_has_to_be_on_the_list():
    """Counting unbulleted lines must make the list stricter, not looser."""
    why = refuse("## What you need\n\npaper\na candle holder\n\n## What to do\n1. Go.")
    assert any("candle holder" in w for w in why)


def test_several_things_on_one_line_are_each_checked():
    """A real output: one line, eleven things, one of them not on the list.

    Checked as a single line it passed, because "box" was allowed and nothing
    looked at the clay.
    """
    activity = (
        "### What you need\nbox, cardboard, clay (playdough), dried beans, feather, glue stick, "
        "marker, paper, ruler, stone, tape.\n\n### What to do\n1. Press the stone into the box.\n"
    )
    why = refuse(activity)
    assert any("“clay”" in w for w in why)
    assert any("“playdough”" in w for w in why)
    assert things_in("marker or crayon (1)") == ["marker", "crayon"]
    assert things_in("torch/flashlight") == ["torch", "flashlight"]


def test_what_follows_the_heading_on_its_line_is_part_of_the_list():
    assert refuse("What you need: clay\n- paper\n\n## What to do\n1. Go.") == [
        "asks for something not on the safe list: “clay”"
    ]


@pytest.mark.parametrize(
    ("line", "things"),
    [
        ("rubber bands (2)", ["rubber bands"]),
        ("paper (6 sheets)", ["paper"]),
        ("paper (to draw a crown)", ["paper"]),
        ("2 large paper plates (1 for the sun god Ra, 1 for the life-giver Osiris)",
         ["2 large paper plates"]),
        ("a box (or a glass jar)", ["a box", "a glass jar"]),
        ("cardboard (for the base, or use clay)", ["cardboard", "use clay"]),
    ],
)
def test_brackets_hold_a_count_a_purpose_or_another_thing(line, things):
    """A count or what a thing is for is not a thing to fetch; an alternative is."""
    assert things_in(line) == things


def test_sizes_colours_and_spellings_are_not_other_things():
    """Two more real lists, from the low-reasoning run of the same comparison.

    Sizes in brackets, "(any colour)" and "paperclip" in one word were each read
    as a thing that is not on the list. The narrow no-break spaces are the
    model's own.
    """
    boxes = (
        "**What you need**\n\n- 1 cardboard box (about 12 × 12 × 12 cm)  \n"
        "- 1 ruler  \n- 4 paper squares (8 × 8 cm)  \n"
        "- 1 stick of string or yarn (≈ 30 cm)  \n- 1 paperclip (for a “gift”)  \n\n"
        "**What to do**\n1. Put the squares in the box.\n"
    )
    paper = "## What you need  \n- paper (any colour) – 1 sheet  \n- glue stick – 1  \n\n## What to do\n1. Fold it.\n"
    assert refuse(boxes) == []
    assert refuse(paper) == []
    assert things_in("a stick (about 30 cm, or a knife)") == ["a stick", "a knife"]


def test_cutting_is_refused_even_when_nothing_to_cut_with_is_named():
    """A real output: "Cut a small window in the lid" asked for nothing off the list."""
    activity = SAFE.replace("2. Measure it with the string.", "2. Cut a small window in the lid.")
    assert refuse(activity)


def test_a_table_is_read_row_by_row_without_its_header():
    table = ("## What you need\n| Thing | How many |\n|---|---|\n| cup | 1 |\n| string | 2 |\n\n"
             "## What to do\n1. Go.")
    assert materials_in(table) == ["cup | 1", "string | 2"]
    assert refuse(table) == []
    assert refuse(table.replace("| string | 2 |", "| candle | 1 |"))


@pytest.mark.parametrize(
    "step",
    ["Say which gift matches each god.", "Match the cards to the pictures.",
     "Find the stone that matches it."],
)
def test_match_the_verb_is_not_fire(step):
    activity = SAFE.replace("2. Measure it with the string.", f"2. {step}")
    assert refuse(activity) == []


@pytest.mark.parametrize(
    "step",
    ["Light a match.", "Strike the matches and watch.",
     "Use the matches to light the paper.", "Hold a matchstick over the cup."],
)
def test_match_the_thing_that_lights_is_still_refused(step):
    activity = SAFE.replace("2. Measure it with the string.", f"2. {step}")
    assert refuse(activity), step


def test_nothing_dangerous_crept_onto_the_list_itself():
    """The list is the guard. A word added to it by mistake is the guard gone.

    Checked against the second net, which is written independently: anything on
    the allow-list that the forbidden scan would catch is a contradiction, and
    one of the two is wrong.
    """
    for thing in ALLOWED:
        assert not FORBIDDEN.search(thing), f"{thing!r} is on the allow-list"
    # And the categories that must never be representable at all.
    for never in ("knife", "scissors", "match", "candle", "battery", "balloon",
                  "marble", "bleach", "glass jar", "mirror", "oven", "kettle"):
        assert never not in ALLOWED
