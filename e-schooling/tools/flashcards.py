"""Cards for review, and the weeks that come back.

Document 17 asks for question-and-answer cards from each week, **cumulative**:
week 7's deck carries week 3's, which is how review works. Printable, because a
good number of these families work on paper.

Two decisions do most of the work here, and both are about not making claims.

**The cards are derived, not written.** The obvious move is a prompt that turns a
guide into cards, and it is the wrong one. The quiz already exists, it is already
question-and-answer, and since phase 3 its key carries the correct option's own
text next to the letter. So a card is the question on the front and that text on
the back — content that has already been through the shuffle, the answer-key
guard and the marking notes. Generating fresh cards would put new, unverified
assertions in a child's hands; deriving them inherits everything the quiz earned.
It is cheaper too, but that is not the reason.

**The spacing is a function of time, not of the child.** A card comes back one,
two, four and eight weeks after it appeared — expanding intervals, computed from
the week number alone. Real spaced repetition schedules on whether the child got
it right, and this platform does not know that: it records that a week was
taught, never how it went, and it refuses to grade. A schedule that pretended to
know would be inventing the one measurement the whole project declines to take.

So the honest claim is small and true: **this card is here because time passed**,
not because anybody thinks you have forgotten it.
"""

from __future__ import annotations

import html
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from generate_child_material import (  # noqa: E402
    ANSWER,
    ANSWER_BLOCK,
    ANSWERS_HEADING,
    QUOTE,
)

#: How long after a week appears its cards come back, in weeks. Doubling, which
#: is the shape every expanding-interval scheme agrees on, and stopping at eight
#: because a course is thirty weeks and a card that returns at week sixteen has
#: outlived the term it belonged to.
AFTER = (1, 2, 4, 8)

#: Emphasis, on a card that has nowhere to put it.
#:
#: The front is one line of text, not a document: `*supposed*` printed with its
#: asterisks is a question that looks broken, and the reader has no way to know
#: the stars were ours rather than the teacher's.
EMPHASIS = [
    (re.compile(r"\*\*([^*]+)\*\*"), r"\1"),
    (re.compile(r"(?<!\*)\*([^*]+)\*(?!\*)"), r"\1"),
    (re.compile(r"`([^`]+)`"), r"\1"),
]


def plain(text: str) -> str:
    for pattern, instead in EMPHASIS:
        text = pattern.sub(instead, text)
    return text.strip()


#: The line under a correct answer that explains it. Worth keeping on the back of
#: the card: "because the source says the workers were paid in bread and beer" is
#: the half that makes the answer stick.
WHY = re.compile(r"(?i)^\s*why\s*[:—–-]\s*(.+?)\s*$")


def question_of(quiz: str, number: str) -> str | None:
    """The text of one numbered question, from the part the child reads."""
    lines = quiz.split("\n")
    cut = next(
        (i for i, line in enumerate(lines) if ANSWERS_HEADING.search(line)),
        len(lines),
    )
    wanted = re.compile(rf"^\s*\**\s*{re.escape(number)}[.)]\s*\**\s*(.+?)\s*\**\s*$")
    for line in lines[:cut]:
        found = wanted.match(line)
        if found:
            return found.group(1).strip(" *")
    return None


def cards_from(quiz: str) -> list[dict]:
    """The cards a quiz yields: its questions, with the answer's own words.

    Only the multiple-choice ones. The two open questions at the end carry no
    answer on purpose — they are there to be talked about — and a card with a
    blank back is not a card.

    A quiz whose key cannot be read yields nothing, and says nothing: the caller
    counts what came back. Guessing at a back would put a wrong answer in a
    child's hand, which is the one outcome worth avoiding entirely.
    """
    lines = (quiz or "").split("\n")
    cut = next(
        (i for i, line in enumerate(lines) if ANSWERS_HEADING.search(line)),
        len(lines),
    )
    out: list[dict] = []
    current: dict | None = None
    for line in lines[cut:]:
        block = ANSWER_BLOCK.match(line)
        one_line = None if block else ANSWER.match(line)
        if block or one_line:
            number = (block or one_line).group(2)  # type: ignore[union-attr]
            rest = block.group(5) if block else one_line.group(7)  # type: ignore[union-attr]
            quoted = QUOTE.search(rest or "")
            answer = (quoted.group(1) if quoted else (rest or "")).strip(" .*—-")
            front = question_of(quiz, number)
            # Both halves or nothing. A card missing either one is a card that
            # teaches whoever turns it over that the deck is not to be trusted.
            current = (
                {
                    "number": int(number),
                    "front": plain(front),
                    "back": plain(answer),
                    "why": None,
                }
                if front and answer
                else None
            )
            if current:
                out.append(current)
            continue
        if current is not None and current.get("why") is None:
            why = WHY.match(line)
            if why:
                current["why"] = plain(why.group(1))
    return out


def due(week: int, taught: list[int]) -> list[int]:
    """Which weeks' cards belong in this week's deck, this one included.

    Only weeks that were actually taught come back. A card from a week nobody
    got to is not review, it is homework arriving early.
    """
    have = {int(w) for w in taught}
    wanted = {week} | {week - back for back in AFTER}
    return sorted(w for w in wanted if w in have and w <= week)


def deck(week: int, quizzes: dict[int, str], taught: list[int]) -> tuple[list[dict], list[int]]:
    """This week's cards, and the weeks that were due but had none to give."""
    cards: list[dict] = []
    empty: list[int] = []
    for number in due(week, taught):
        found = cards_from(quizzes.get(number) or "")
        if not found:
            empty.append(number)
            continue
        cards += [{**card, "week": number, "new": number == week} for card in found]
    return cards, empty


def render(cards: list[dict], *, subject: str, week: int, child: str,
           empty: list[int] | None = None) -> str:
    """The deck as a page that prints two cards to a row, front above back.

    Cut lines and not a fold: a fold needs the back mirrored, and the first
    person to print one double-sided gets every answer upside down.
    """
    empty = empty or []
    pieces = []
    for card in cards:
        mark = "new" if card.get("new") else "again"
        label = "this week" if card.get("new") else f"week {card['week']}"
        why = (
            f"<p class='why'>{html.escape(str(card['why']))}</p>"
            if card.get("why")
            else ""
        )
        pieces.append(
            f"<article class='card {mark}'>"
            f"<p class='from'>{html.escape(label)}</p>"
            f"<p class='front'>{html.escape(str(card['front']))}</p>"
            f"<p class='back'>{html.escape(str(card['back']))}</p>"
            f"{why}</article>"
        )
    note = (
        "<p class='note'>Weeks with nothing to make cards from: "
        + html.escape(", ".join(str(n) for n in empty))
        + ". A week is only in a deck if its quiz could be read.</p>"
        if empty
        else ""
    )
    if not cards:
        note += "<p class='note'>Nothing to review yet.</p>"
    return _page(
        f"<header><h1>{html.escape(subject)} — review at week {int(week)}</h1>"
        f"<p class='who'>{html.escape(child)} · {len(cards)} cards</p></header>"
        f"{note}<div class='deck'>{''.join(pieces)}</div>"
    )


def _page(body: str) -> str:
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="robots" content="noindex, nofollow">
<title>Review cards</title>
<style>
 :root {{ --ink:#2b2b2b; --forest:#1e4d3b; --muted:#5a6b66; --line:#e3e0d8;
          --tint:#edf3f0; }}
 * {{ box-sizing:border-box; }}
 body {{ font-family:-apple-system,system-ui,sans-serif; color:var(--ink);
         line-height:1.5; max-width:52rem; margin:0 auto; padding:2rem 1.5rem;
         background:#fff; }}
 h1 {{ font-family:ui-serif,Georgia,serif; color:var(--forest); font-size:1.4rem;
       margin:0; }}
 .who, .note {{ color:var(--muted); font-size:.9rem; margin:.3rem 0 0; }}
 .deck {{ display:grid; grid-template-columns:repeat(auto-fill,minmax(15rem,1fr));
          gap:.75rem; margin-top:1.4rem; }}
 .card {{ border:1px dashed var(--line); border-radius:.4rem; padding:.8rem .9rem; }}
 /* A card that has come back looks different from a new one, in the border and
    in the words: "week 3" is what tells you why it is here. */
 .card.again {{ background:var(--tint); }}
 .from {{ color:var(--muted); font-size:.7rem; text-transform:uppercase;
          letter-spacing:.04em; margin:0 0 .35rem; }}
 .front {{ margin:0 0 .5rem; font-weight:600; }}
 .back {{ margin:0; color:var(--forest); }}
 .why {{ margin:.35rem 0 0; font-size:.85rem; color:var(--muted); }}
 @media print {{
   body {{ padding:0; max-width:none; font-size:10pt; }}
   .card {{ break-inside:avoid; background:none; }}
   .deck {{ gap:.5rem; }}
 }}
</style></head><body>{body}</body></html>"""
