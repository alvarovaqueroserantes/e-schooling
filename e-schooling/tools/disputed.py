"""What the guide already marked as arguable.

A debate needs something genuinely disputed to be about, and the tempting way to
get one is to ask a model what is controversial here. That is the wrong door in
this project, and badly so: a model asked for a controversy will always find one,
and a manufactured argument in a nine-year-old's material is not a small
mistake — it teaches that a settled thing is open, which is the opposite of the
job.

The right door is already open. Since phase B every idea in a guide carries a
reliability tag, and `[DISPUTED: reason]` is put there by the anchoring step —
which compares the claim against the source rather than against the model's
opinion of it. Forty-three of them across twelve weeks of this installation.

So a debate is built on those, and **a week with none has nothing to debate**.
Saying so is the whole point: it is the difference between a format that finds
the arguable parts of the material and one that invents them.
"""

from __future__ import annotations

import re

#: An idea and the reason it is disputed. Both vocabularies, because material
#: generated before the product turned English-native is still in the database.
#:
#: The separator before the tag is a narrow no-break space in the stored guides,
#: not an ordinary one — hence `\s` and not " ".
#: The bullet needs its space. `[-*]` on its own eats one asterisk of `**Idea
#: 1.**`, which leaves the claim starting with a stray `*` — and then the label
#: pattern below never matches, so every claim came out as "Idea 1. …" with our
#: own numbering still on it. A bullet is a dash or a star *followed by a space*;
#: `**` is emphasis.
TAGGED = re.compile(
    r"^\s*(?:[-*]\s+|\d+[.)]\s*)?(.+?)\s*"
    r"\[(?:DISPUTED|DISCUTIDO)\s*:\s*([^\]]+)\]",
    re.MULTILINE,
)

#: How a guide labels an idea before saying it: `**Idea 1.**`, `**Idea.**`.
#: Stripped, because "Idea. The speaker argues…" is not a claim anybody can take
#: a side on — it is a claim with our own scaffolding still attached.
LABEL = re.compile(r"(?i)^\s*idea\s*\d*\s*[.:)]?\s*")

#: Anything that is emphasis rather than words.
EMPHASIS = re.compile(r"\*\*|__|`")


def found_in(guide: str) -> list[dict]:
    """The disputed ideas of one guide, with why each was marked.

    The claim comes back as it was written, minus our own scaffolding: the
    emphasis, and the "Idea 3." the guide numbers it with. Both because it is
    going to be read by a person and quoted back to a model, and neither wants
    asterisks or a label that was never part of the claim.

    The same claim tagged twice is one claim.
    """
    out: list[dict] = []
    seen: set[str] = set()
    for claim, reason in TAGGED.findall(guide or ""):
        claim = LABEL.sub("", EMPHASIS.sub("", claim)).strip(" .*—- ")
        reason = reason.strip()
        if not claim or not reason or claim.lower() in seen:
            continue
        seen.add(claim.lower())
        out.append({"claim": claim, "reason": reason})
    return out


def chosen_from(ideas: list[dict], claim: str | None = None) -> dict | None:
    """Which of them the debate is about. The adult decides; this only looks up.

    There was a filter here that tried to tell a claim two sides could argue from
    one that is merely unsupported, by the length of the reason. It was written,
    measured against the twelve guides of this installation, and removed: it threw
    out "construction theory" — an open question with real positions — and kept
    "interpretation by the speaker", which is the tag saying nobody backs this up.

    **There is no textual signal for that difference**, because the anchoring step
    that writes the tag is only asking whether the source supports the claim, not
    whether the world argues about it. Ten minutes of measuring beat an afternoon
    of tuning a threshold that was never going to work.

    So the judgement goes where document 01 already puts it: the adult decides
    what gets taught, and here they decide what is worth arguing about. This
    offers the candidates and looks up the one they picked.
    """
    if not ideas:
        return None
    if claim is None:
        return ideas[0]
    wanted = claim.strip().lower()
    for idea in ideas:
        if idea["claim"].lower() == wanted:
            return idea
    return None
