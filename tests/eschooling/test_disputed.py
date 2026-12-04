"""Finding what is arguable, without inventing it.

A debate needs something genuinely disputed to be about, and the tempting way to
get one is to ask a model what is controversial here. A model asked that will
always find something, and **a manufactured argument in a nine-year-old's
material teaches that a settled thing is open** — which is the opposite of the
job, and does not look like a bug from any angle.

So the subject of a debate comes from the `[DISPUTED: reason]` tags the anchoring
step already wrote, and a week with none has nothing to debate. These tests are
about the two ways that can go wrong: reading a tag that is not there, and
failing to read one that is.
"""

from disputed import chosen_from, found_in

GUIDE = """**3. Key ideas from the source**

**Idea 1.** Gilgamesh was king of Uruk. [VERIFIED]
> "he is a king" [0:12]  _(similarity 0.81)_

**Idea 2.** Virgil believes the Iliad's mission is the founding of Rome. [DISPUTED: scholars disagree about Virgil's intent]

- The pyramids were never tombs. [DISPUTED: construction theory]

3. The drought caused the collapse. [UNSUPPORTED — similarity 0.31]
"""


def test_only_what_the_guide_marked_as_disputed_comes_back():
    """Not the verified ones, and not the unsupported ones.

    `[UNSUPPORTED]` means the source does not back it up at all. That is a
    warning, not two sides of an argument, and a debate built on it would be
    asking a child to defend something nothing supports.
    """
    ideas = found_in(GUIDE)
    assert [i["reason"] for i in ideas] == [
        "scholars disagree about Virgil's intent",
        "construction theory",
    ]
    assert not any("Gilgamesh was king" in i["claim"] for i in ideas)
    assert not any("drought" in i["claim"] for i in ideas)


def test_our_own_scaffolding_is_not_part_of_the_claim():
    """`**Idea 2.**` is how the guide numbers its ideas, not what it says.

    Left on, the debate is about "Idea 2. Virgil believes…", which is a claim
    nobody can take a side on. The bullet pattern is what made this subtle: a
    bare `[-*]` eats one asterisk of `**Idea 2.**`, the claim comes out starting
    with a stray star, and the label strip then never matches.
    """
    ideas = found_in(GUIDE)
    assert ideas[0]["claim"] == (
        "Virgil believes the Iliad's mission is the founding of Rome"
    )
    assert ideas[1]["claim"] == "The pyramids were never tombs"
    for shape in (
        "**Idea 1.** A claim. [DISPUTED: a reason here]",
        "**Idea.** A claim. [DISPUTED: a reason here]",
        "- A claim. [DISPUTED: a reason here]",
        "* A claim. [DISPUTED: a reason here]",
        "7) A claim. [DISPUTED: a reason here]",
        "A claim. [DISPUTED: a reason here]",
    ):
        assert found_in(shape) == [
            {"claim": "A claim", "reason": "a reason here"}
        ], shape


def test_the_same_claim_tagged_twice_is_one_claim():
    twice = (
        "**Idea 1.** The pyramids were never tombs. [DISPUTED: construction theory]\n"
        "**Idea 4.** The pyramids were never tombs. [DISPUTED: lack of evidence]\n"
    )
    assert len(found_in(twice)) == 1


def test_a_week_with_nothing_disputed_has_nothing_to_debate():
    """The whole point. A format that invents a controversy is worse than one
    that says there is not one here."""
    settled = "**Idea 1.** Gilgamesh was king of Uruk. [VERIFIED]\n"
    assert found_in(settled) == []
    assert found_in("") == []
    assert chosen_from([]) is None


def test_the_legacy_tag_is_read_too():
    """Guides written before the product turned English-native are still here."""
    old = "**Idea 1.** Una afirmacion. [DISCUTIDO: los historiadores no se ponen de acuerdo]\n"  # english-guard: allow
    assert found_in(old) == [
        {"claim": "Una afirmacion", "reason": "los historiadores no se ponen de acuerdo"}  # english-guard: allow
    ]


def test_a_tag_with_no_reason_is_not_a_debate_subject():
    """`[DISPUTED]` on its own says something is arguable without saying why, and
    the why is half of what a debate needs."""
    assert found_in("**Idea 1.** A claim. [DISPUTED]\n") == []
    assert found_in("**Idea 1.** A claim. [DISPUTED: ]\n") == []


def test_the_adult_picks_which_one_and_an_unknown_pick_is_refused():
    """It is not the platform's judgement, and it cannot be.

    The filter that used to live here tried to tell "two sides have a case" from
    "nobody backs this up" by the length of the reason, and measuring it against
    the real guides killed it: it threw out "construction theory" and kept
    "interpretation by the speaker".
    """
    ideas = found_in(GUIDE)
    assert chosen_from(ideas) == ideas[0], "no choice means the first"
    assert chosen_from(ideas, "The pyramids were never tombs") == ideas[1]
    assert chosen_from(ideas, "  the PYRAMIDS were never tombs  ") == ideas[1]
    # Something nobody offered is not silently swapped for something else.
    assert chosen_from(ideas, "the moon landing was faked") is None
