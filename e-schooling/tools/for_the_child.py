"""What a child may see, and what never leaves the adult's side.

This lived in `server/app.py`, next to the page that renders it, which was right
while a page was the only way anything reached a child. It is not any more: the
same material can be read out loud now, and audio generated from the raw note
would read the answer key to the child in a pleasant voice.

That is the whole reason for the move. The guard is not attached to the page, it
is attached to *the child*, and every surface that reaches one goes through here.
Keeping it where only one caller could see it would have made "remember to strip
it" a thing to remember, and four separate places have already drifted in this
codebase by relying on somebody remembering.

Both vocabularies are handled on purpose. The product is English-native, and
material generated before it turned so is still in the database; it is this same
guard that keeps that material from reaching a child, and those branches come out
when it is regenerated, not before.
"""

from __future__ import annotations

import re

# -------------------------------------------------------------- child

# Sections that are for the adult and must not reach the child: how they are
# going to be assessed, the script for the session, and above all the warnings,
# which discuss which parts of the material are disputable and how to qualify
# them.
#
# The Spanish alternatives are not dead weight. Material generated before the
# product turned English-native is still sitting in the database, and it is the
# same guard that keeps it from reaching a child. They come out when that
# material is regenerated, and not before.
ADULT_ONLY = re.compile(
    r"(?i)^\s*#{0,4}\s*\**\s*(\d+[.)]\s*)?"
    r"(how we will know|session sequence|warnings|assessment"
    r"|como sabremos|cómo sabremos|secuencia de la sesi|advertencias|evaluaci)"  # english-guard: allow
)

# Where the part written for the adult begins, in the shapes the model writes it:
# `## Answers`, `### Answers`, `**Answers**`.
#
# There are two of these now. The quiz ends with its answer key; the narration
# ends with what the adult should listen for, which is the same thing wearing
# different clothes — a list of what the child is supposed to say, sitting under
# the invitation to say it in their own words. Reaching the child, it would turn
# a narration into a reading comprehension test with the answers printed.
#
# Spanish stays for the material generated before the product turned
# English-native.
ANSWERS = re.compile(
    r"(?i)^\s*(#{1,4}\s*|\*\*)\s*"
    r"(answers|answer key|what to listen for|soluciones)\b"  # english-guard: allow
)
# A line that announces the answer, wherever it has ended up.
#
# Cutting at the heading assumes the model put the key under the heading. Asking
# it for a line per wrong option — which is the useful half for whoever marks —
# made it start writing “Correct answer: **A** — the transcript says…” directly
# under the question instead, and that survives the cut: the child reads the
# answer three lines above where they were supposed to think of it.
#
# So the cut is not enough on its own. This is the same rule as everywhere else
# in this layer: the guard does not get to assume the model behaved.
#
# Anchored to the start of the line and to the colon that makes it an
# announcement, because “Answer in one sentence” is a question and must survive.
REVEALS = re.compile(
    r"(?i)^\s*[-*>]?\s*\**\s*"
    r"(correct(\s+(answer|option|letter))?|answer|respuesta correcta|soluci[oó]n"  # english-guard: allow
    r"|wrong\s+[a-e]\b|incorrect\s+options?)"
    r"\**\s*[:\u2014\u2013-]"
)

# Verification apparatus: reliability tags and citations with their minute. They
# are what lets the adult trust the guide; to the child they are only clutter.
APPARATUS = re.compile(
    r"\[(?:VERIFIED|DISPUTED[^\]]*|UNSUPPORTED[^\]]*"
    r"|VERIFICABLE|DISCUTIDO[^\]]*|SIN RESPALDO[^\]]*)\]"
)


def without_answer_key(text: str) -> str:
    """The quiz without its answer key, and the narration without what the adult
    is listening for.

    Both are generated for the child and both end with a section that is not:
    the correct letters, or the list of what the child is supposed to say. They
    were going through whole, and the exercise stopped being an exercise.

    Two cuts, because one is not enough. The section at the end is cut where it
    starts — along with the separator above it, or a stray rule is left behind —
    and then any line that announces an answer higher up is dropped, because the
    model does not always keep the key where it was asked to.
    """
    lines = text.split("\n")
    kept = lines
    for i, line in enumerate(lines):
        if ANSWERS.match(line):
            while i > 0 and not lines[i - 1].strip(" -*_"):
                i -= 1
            kept = lines[:i]
            break
    kept = [ln for ln in kept if not REVEALS.match(ln)]
    # Material with nothing to strip comes out byte for byte as it went in. A
    # guard that also tidies is a guard whose effect you cannot read off a diff.
    return text if kept == lines else "\n".join(kept).rstrip()


def for_the_child(text: str) -> str:
    """Strips from the material whatever was meant for the adult."""
    out, skipping = [], False
    for line in text.split("\n"):
        is_heading = bool(re.match(r"^\s*(#{1,4}\s|\*\*[^*]+\*\*\s*$|\d+[.)]\s+\*\*)", line))
        if is_heading:
            skipping = bool(ADULT_ONLY.match(line))
        if skipping:
            continue
        # Citations come as blockquotes; they are the evidence, not the content.
        if line.lstrip().startswith(">"):
            continue
        out.append(APPARATUS.sub("", line).rstrip())
    return "\n".join(out)


# Minimal Markdown conversion. No library is used because what comes in are
# generated guides with a known structure, and because everything is escaped
# first: the content comes from a model and must not be able to inject HTML.
