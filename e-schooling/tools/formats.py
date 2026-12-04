"""What a child's week is made of, in one place.

Three things need to agree about this and until now none of them was talking to
the others: the tool that generates the material, the screen that says a week is
ready, and the delete that has to leave nothing of a child behind.

They disagreed the moment narration arrived. The generator learned that a child
set to narration gets no quiz; the readiness check kept asking for `quiz_note`,
so such a child's weeks would have read "not ready" for ever; and the delete
still walked a hard-coded list of three fields, so their narration notes would
have survived a request to erase them.

None of that shows up as an error. It is the shape of bug this file exists to
make impossible: the vocabulary lives here, and the three of them import it.
"""

from __future__ import annotations

#: Each format: the transformation that writes it, the column it is stored in,
#: and the word the interface uses for it.
MATERIALS = {
    "story": ("Educational story", "story_note", "Story"),
    "quiz": ("Levelled quiz", "quiz_note", "Quiz"),
    "narration": ("Narration", "narration_note", "Narration"),
    # A debate is here so the delete reaches it and so a session can record it,
    # and it is deliberately absent from ALWAYS and ASSESSMENTS below: it is not
    # generated with the rest of the week's material. Most weeks have nothing
    # genuinely open to argue, and which claim to argue is the adult's call.
    "debate": ("Debate", "debate_note", "Debate"),
    # Same shape as the debate: in the vocabulary so the delete reaches it and a
    # session can record it, out of ALWAYS and ASSESSMENTS so it is never
    # generated automatically. The step that checks an activity is allowed to
    # refuse, and a refusal nobody asked for is noise.
    "activity": ("Hands-on activity", "activity_note", "Activity"),
}

# How a child is asked to show what they understood. It is a property of the
# child, not a setting of the platform: a family can want narration for the
# seven-year-old who cannot write much yet and a quiz for the twelve-year-old,
# and neither choice is ours to make.
ASSESSMENTS = {
    "quiz": ["quiz"],
    "narration": ["narration"],
    "both": ["quiz", "narration"],
}
#: What everyone gets, whatever they are assessed by.
ALWAYS = ["story"]

#: The guide is the adult's, so it is not in MATERIALS — but the delete has to
#: reach it too, and forgetting it there is how an orphan note gets left behind.
ADULT_ONLY = ["guide_note"]


def materials_for(assessment: str | None) -> list[str]:
    """What gets written for a child assessed this way.

    A profile from before the column existed carries nothing, and reading it as
    a quiz is what keeps such a child from getting no assessment at all — the
    same default migration 011 writes into the row. An unknown value is read the
    same way, because the alternative is a child with no assessment and no error
    either.
    """
    return ALWAYS + ASSESSMENTS.get(assessment or "quiz", ["quiz"])


def fields_for(assessment: str | None) -> list[str]:
    """The columns a week of this child's is stored in."""
    return [MATERIALS[k][1] for k in materials_for(assessment)]


def every_field() -> list[str]:
    """Every column any week could have a note in, the adult's guide included.

    Used by the delete, which must not depend on how this particular child is
    assessed: they may have been set to quiz for a term and to narration after,
    and both notes are theirs.
    """
    return ADULT_ONLY + [field for _, field, _ in MATERIALS.values()]


def ready(week: dict, assessment: str | None) -> bool:
    """Whether this week is something the child could sit down to today.

    Asked of what this child is actually given, not of a fixed list: a child on
    narration has no quiz and never will, and reading that as "not ready" would
    have left their whole course looking unprepared.
    """
    return all(week.get(field) for field in fields_for(assessment))
