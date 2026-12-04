"""Measuring the material, and mostly measuring the things that have gone wrong.

The roadmap asks for automated quality metrics — "anchored ideas, unsupported,
length, language" — and notes that it has been done by hand three times. Doing it
by hand is not the problem, though. The problem is *when* it gets done by hand:
after somebody notices something looks off, which in this project has meant after
six quizzes shipped unshuffled and after a whole set of guides came out with zero
citations.

So this is not a generic dashboard. Every check here is a failure this codebase
has actually had, written down so it cannot happen a fourth time quietly:

  * **a guide with no anchored citations at all.** When the rename turned
    `parecido` into `similarity` inside a regex, anchoring silently produced
    nothing. Nothing errored. The guides just stopped citing, and it took reading
    six of them to notice.
  * **a guide with no ideas at all**, which is worse and which this file could
    not see until now. Every other check here asks “how many of the ideas…”, so
    a guide with none answered none of them and passed quietly. That is the
    exact shape of the truncation the context window was hiding: the model never
    receives the instructions, writes a plausible lesson with no reliability
    tags, and there is nothing for the anchoring to hold on to. It looks
    finished and it is evidence-free.
  * **an answer key above the heading.** Asking for richer marking notes made the
    model write "Correct answer: A" under the question, where the heading cut
    never reaches. The child read the answer three lines above where they were
    meant to think.
  * **a quiz that was never shuffled.** Twice: once when the answers section
    changed shape, once when the options did. Both times the correct answer
    stayed wherever the model put it, which is (a) far more often than chance.
  * **material still in the old language.** The product is English-native; what
    was made before that is still in the database, and knowing how much tells you
    what is worth regenerating.

Nothing here fixes anything. It counts, and says which week to look at.
"""

from __future__ import annotations

import re
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from for_the_child import ANSWERS, REVEALS  # noqa: E402

#: A citation the anchoring step wrote, in both vocabularies. The Spanish branch
#: is not decoration: losing it is precisely the bug this file watches for, and a
#: pattern that only knew the new word would report the old guides as uncited.
ANCHORED = re.compile(r"_\((?:similarity|parecido)\s+0?\.\d+\)_")
UNSUPPORTED = re.compile(r"\[UNSUPPORTED[^\]]*\]|\[SIN RESPALDO[^\]]*\]")
VERIFIED = re.compile(r"\[VERIFIED\]|\[VERIFICABLE\]")
DISPUTED = re.compile(r"\[DISPUTED[^\]]*\]|\[DISCUTIDO[^\]]*\]")

#: An idea of a guide: **any** line carrying a reliability tag.
#:
#: The marker is optional, and that is the whole correction. The first version
#: required a bullet, a number or bold at the start, and one guide in this
#: installation writes its ideas as bare lines — so it reported “0 ideas, 8
#: citations”, a shape that does not exist. A measurement that is confidently
#: wrong is worse than one that is missing, and this file is nothing but
#: measurements.
IDEA = re.compile(
    r"(?m)^\s*(?:[-*]\s+|\d+[.)]\s*|\*\*)?\S.*?"
    r"\[(?:VERIFIED|DISPUTED|UNSUPPORTED|VERIFICABLE|DISCUTIDO|SIN RESPALDO)"
)

#: The letter a quiz's answer key declares correct. Used only to see whether one
#: letter is winning more often than chance allows.
#:
#: Every shape the key has been written in, and there have been four:
#: `1. b) text`, `1. **B** – text`, `1. Correct: (b) "text"`, `1. (b) "text"`.
#: The emphasis around the letter is what the first version missed, so three
#: quizzes came back with no letters at all and were quietly exempt from the
#: shuffle check — the exact opposite of what this file is for.
CORRECT = re.compile(
    r"(?im)^\s*\**\s*\d+[.)]\s*\**\s*"
    r"(?:correct(?:\s+(?:answer|option))?\s*\**\s*:?\s*)?"
    r"\**\(?([a-c])\)?\**[\s–—).\"“]"
)

#: Words that are common in one language and absent from the other. A heuristic
#: and said to be one: it is looking for "is this the old Spanish material", not
#: identifying a language in general, and for that a dozen words are plenty.
SPANISH = re.compile(
    r"(?i)\b(que|para|con|los|las|una|del|por|como|pero|más|este|esta|cuando|"  # english-guard: allow
    r"porque|sobre|entre|desde|hasta|también|siempre)\b"  # english-guard: allow
)
ENGLISH = re.compile(
    r"(?i)\b(the|and|that|with|for|this|from|what|when|which|there|their|about|"
    r"would|could|because|between|always)\b"
)


#: Below this a guide is a stub — a heading, an error, a half-written note —
#: and “it has no ideas” says nothing about it. The shortest real guide measured
#: on this installation is a few hundred words.
ENOUGH_TO_JUDGE = 120


def looks_spanish(text: str) -> bool:
    """Whether this reads as the old Spanish material.

    A heuristic, and only ever asked of material long enough for the counts to
    mean something. It is not language identification — it is one question with
    two possible answers, which is a much easier thing to get right.
    """
    if len((text or "").split()) < 40:
        return False
    return len(SPANISH.findall(text)) > len(ENGLISH.findall(text))


def uneven(letters: list[str], most: float = 0.55) -> bool:
    """Whether one answer letter is winning more often than chance allows.

    Not proof that the shuffle failed — with four questions, three of one letter
    happens. It is a "look at this one", which is what the whole file is.

    The threshold is above a third and below a half of everything, because the
    real failures looked like *all four* on (a).
    """
    if len(letters) < 4:
        return False
    most_common = Counter(letters).most_common(1)[0][1]
    return most_common / len(letters) > most


def leaks(quiz: str) -> int:
    """Lines that announce an answer above the answer-key heading.

    The exact shape of the phase 3 regression: the guard cuts at the heading, and
    an answer written above it survives the cut. `REVEALS` is the guard's own
    pattern, so this measures the thing that is actually deployed rather than a
    second opinion about it.
    """
    lines = (quiz or "").split("\n")
    cut = next(
        (i for i, line in enumerate(lines) if ANSWERS.match(line)), len(lines)
    )
    return sum(1 for line in lines[:cut] if REVEALS.match(line))


def of_guide(text: str) -> dict:
    """What one guide is made of."""
    ideas = len(IDEA.findall(text or ""))
    return {
        "ideas": ideas,
        "anchored": len(ANCHORED.findall(text or "")),
        "unsupported": len(UNSUPPORTED.findall(text or "")),
        "verified": len(VERIFIED.findall(text or "")),
        "disputed": len(DISPUTED.findall(text or "")),
        "words": len((text or "").split()),
        "spanish": looks_spanish(text),
    }


def of_quiz(text: str) -> dict:
    """What one quiz is made of, and whether it gives itself away."""
    letters = [m.group(1).lower() for m in CORRECT.finditer(text or "")]
    return {
        "questions": len(letters),
        "leaked": leaks(text),
        "uneven": uneven(letters),
        "letters": "".join(letters),
        "words": len((text or "").split()),
        "spanish": looks_spanish(text),
    }


def complaints(guide: dict | None, quiz: dict | None) -> list[str]:
    """What is worth looking at, in the words of what went wrong before.

    Only things that have actually happened here. A list of every metric that
    could be off would be a list nobody reads, and this one is meant to be short
    and usually empty.
    """
    out: list[str] = []
    if guide:
        if not guide["ideas"] and guide["words"] > ENOUGH_TO_JUDGE:
            # The loudest of the lot, and until now the only failure this file
            # could not see. Every check below asks “how many of the ideas…”,
            # so a guide with *no* ideas answered none of them and passed in
            # silence — which is exactly the shape of the truncation bug: the
            # model loses the instructions, writes a plausible lesson with no
            # reliability tags, and nothing can be anchored to anything.
            out.append(
                f"{guide['words']} words and not one idea the model marked as "
                "verified or disputed — it did not follow the structure, so "
                "nothing in it is traceable to the source"
            )
        elif guide["ideas"] and not guide["anchored"]:
            out.append(
                f"{guide['ideas']} ideas and not one citation — anchoring produced "
                "nothing, which is silent when it happens"
            )
        elif guide["ideas"] > guide["anchored"] * 2 and guide["ideas"] > 3:
            out.append(
                f"{guide['anchored']} citations for {guide['ideas']} ideas: most of "
                "the guide rests on nothing you can check"
            )
        if guide["spanish"]:
            out.append("still in Spanish: made before the product turned English")
    if quiz:
        if quiz["leaked"]:
            out.append(
                f"{quiz['leaked']} line(s) give the answer away above the key, "
                "where the guard's cut does not reach"
            )
        if quiz["uneven"]:
            out.append(
                f"the correct answer is “{Counter(quiz['letters']).most_common(1)[0][0]}” "
                f"in {Counter(quiz['letters']).most_common(1)[0][1]} of "
                f"{quiz['questions']}: it may not have been shuffled"
            )
        if quiz["spanish"]:
            out.append("quiz still in Spanish")
    return out
