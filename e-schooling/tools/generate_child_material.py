"""Generates what the child reads: a story and a quiz, per approved week.

Until now the child was served the teaching guide with the adult parts filtered
out. You could see on screen how badly it fitted: they were reading "Assessment:
by the end of the session the student will be able to..." and [VERIFIED] tags.
Filtering a document written for an adult is not the same as writing one for a
child.

Document 02 already saw it coming: *Educational story* and *Levelled quiz* as
artefacts of their own. This generates them.

Unlike the teaching guide, **no citations are anchored here**. A story with
"[12:04]" every two sentences is not a story. Traceability lives in the adult's
guide, which is what decides whether the material is any good; the child gets
something readable.

Usage:
    generate_child_material.py --unit curriculum_unit:xxx
    generate_child_material.py --unit curriculum_unit:xxx --only story
"""

from __future__ import annotations

import argparse
import random
import re
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from anchor_citations import get, relevant_excerpt  # noqa: E402
from formats import MATERIALS, materials_for  # noqa: E402
from generate_guide import execute, fetch_one, profile_block, save_note  # noqa: E402
from learning_brief import brief_of, planning_context  # noqa: E402
from migrate import rows, sql  # noqa: E402
from progress import Reporter, print_progress  # noqa: E402

# Five different formats for the same thing, and counting: "a) text", "A) text",
# "**a**) text", "   A. text" with indentation... The variety never ends, and
# that is why what really protects here is not this expression but the guards: if
# what is there is not understood, it is not touched.
OPTION = re.compile(r"^(\s*\(?)\**([a-cA-C])\**([).])\s+(.+?)\s*$")
QUESTION = re.compile(r"^\s*\**\s*(\d+)[.)]")
# The model alternates answer formats and keeps finding new ones: "1. a) text",
# "1. **b - text**", "1. (b) \u201ctext\u201d \u2014 reason". All of them are handled, and the
# separator is kept so the line can be rewritten exactly as it came.
ANSWER = re.compile(
    r"^(\s*\**\s*(\d+)[.)]\s*\**\s*\(?)([a-cA-C])(\**)(\)|\s*[\u2013\u2014-])(\s*)(.*)$"
)
# And a third, from the day the answers stopped being one line and became a block
# per question: `3. Correct: (b) "the laborers were paid in bread and beer"`,
# with one line per wrong option underneath.
ANSWER_BLOCK = re.compile(
    r"(?i)^(\s*\**\s*(\d+)[.)]\s*\**\s*correct(?:\s+(?:answer|option))?"
    r"\s*\**\s*:?\s*\**\s*\(?)([a-c])(\)?)(.*)$"
)
# A reference to a wrong option inside that block, same shape without the word.
REFERENCE = re.compile(r"^(\s*[-*]?\s*\**\s*\()([a-cA-C])(\))(.*)$")
# The option's own text, repeated next to its letter.
#
# The prompt asks for it, and the reason is the whole reliability of this
# section: the model gets its own letters wrong. It wrote “Correct: (a) — the
# speaker likens myth-making to renovating a house” under a question whose (a)
# was “Baking bread”. With the text there the letter is a hint and the text is
# the answer, so a confusion like that is corrected instead of propagated into a
# key an adult marks with.
QUOTE = re.compile(r"[\u201c\u201d\"']([^\u201c\u201d\"']{4,})[\u201c\u201d\"']")
# Where the answer key starts. It used to be the substring "solucion", which went
# quiet the day the prompt turned English: the section stopped being found, and
# `shuffle_options` failed safe by not shuffling at all — so every quiz kept the
# correct answer wherever the model had put it, which is the bias the shuffle
# exists to break. Silent, and only visible by reading six quizzes in a row.
#
# Anchored to the start of the line, unlike the substring it replaces, because
# "answer" is ordinary quiz vocabulary in a way "solucion" never was: an open
# question reading "Answer in one sentence" would otherwise cut the quiz in half
# and leave every question below it unshuffled.
ANSWERS_HEADING = re.compile(
    r"(?i)^\s*(?:#{1,4}\s*|\*\*)?\s*(?:answers?(?:\s+key)?|solutions?|soluciones)\b"  # english-guard: allow
)


def strip_emphasis(quiz: str) -> str:
    """Unmarks the options the model puts in bold.

    Sometimes it highlights precisely the correct one — it happened on three
    questions of one quiz — and then nothing has to be read to get it right. It
    is only formatting, so removing it cannot break the content.
    """
    out = []
    for line in quiz.split("\n"):
        m = OPTION.match(line)
        if m:
            out.append(
                f"{m.group(1)}{m.group(2)}{m.group(3)} "
                f"{m.group(4).strip('*').strip()}"
            )
        else:
            out.append(line)
    return "\n".join(out)


def normalized(text: str) -> str:
    """An option's text, stripped of everything that is not the words.

    Comparing the answers against the options means comparing two copies the
    model wrote separately, and it does not copy them byte for byte: the
    emphasis moves, the punctuation at the end comes and goes.
    """
    return re.sub(r"[^a-z0-9]+", " ", text.lower()).strip()


def shuffle_options(quiz: str, say: Reporter | None = None) -> str:
    """Spreads out the position of the correct answer.

    Asking the model does not work: even with the instruction explicit in the
    prompt it kept putting the correct one at 'a' three times out of four. A
    child spots that pattern before the content and answers by position.

    It is a mechanical job, so it is done here. The correct option is identified
    by its TEXT — which the answer key repeats — and not by its letter, which is
    precisely what we are about to change.

    When the answers cannot be read it abstains, and **says so**. Abstaining is
    right; abstaining quietly is how this went unnoticed for six quizzes the last
    time the prompt changed shape underneath it.
    """
    lines = quiz.split("\n")
    cut = next(
        (i for i, line in enumerate(lines) if ANSWERS_HEADING.search(line)),
        len(lines),
    )

    # Text of each question's correct option, per the answers section.
    correct: dict[str, str] = {}
    # The letter the model itself declares correct. More reliable than matching
    # by text: in the answers it paraphrases the option instead of repeating it,
    # and then it is not recognised and the question is left unshuffled with its
    # original letter — exactly the bias we were trying to remove.
    correct_letter: dict[str, str] = {}
    for line in lines[cut:]:
        m = ANSWER_BLOCK.match(line)
        if m:
            correct_letter[m.group(2)] = m.group(3).lower()
            quoted = QUOTE.search(m.group(5))
            if quoted:
                correct[m.group(2)] = quoted.group(1)
            continue
        m = ANSWER.match(line)
        if m:
            correct_letter[m.group(2)] = m.group(3).lower()
            correct[m.group(2)] = re.split(r"\s+[\u2013\u2014-]\s+", m.group(7).strip())[0].strip(' *"\u201c\u201d')

    # If the answers cannot be read, NOTHING is shuffled. Reordering the options
    # without being able to update the correct letter leaves a quiz where the
    # answer points at something else: worse than doing nothing, and silent with
    # it. It happened once, with an answer format the regex did not cover.
    numbered = {
        m.group(1) for m in (QUESTION.match(line) for line in lines[:cut]) if m
    }
    if not correct_letter or len(correct_letter) < min(4, len(numbered)):
        (say or print_progress)(
            "    the answers could not be read: options left in the order the "
            "model chose them"
        )
        return quiz

    uppercase_options = any(
        m.group(2).isupper()
        for m in (OPTION.match(line) for line in lines[:cut])
        if m
    )
    rng = random.Random(hash(quiz) & 0xFFFF)

    # Shuffling each question on its own guarantees nothing: the correct one can
    # land on the same letter three times running, which is precisely the pattern
    # we wanted to avoid. So the positions are dealt out evenly — each letter as
    # many times as the number of questions allows — and only the order of that
    # deal is randomised.
    numbers_with_options = []
    current = None
    for line in lines[:cut]:
        p_ = QUESTION.match(line)
        if p_:
            current = p_.group(1)
        elif OPTION.match(line) and current and current not in numbers_with_options:
            numbers_with_options.append(current)

    targets: list[int] = []
    while len(targets) < len(numbers_with_options):
        deal = list(range(3))
        rng.shuffle(deal)
        targets += deal
    target_position = dict(zip(numbers_with_options, targets))

    new_letters: dict[str, str] = {}
    # Where every option of a question ended up, old letter to new. The answers
    # refer to the wrong ones by letter to say what picking them would mean, and
    # those references have to travel with the options they describe.
    moved: dict[str, dict[str, str]] = {}
    # The same thing keyed by the option's own text, which is what the answers
    # are checked against: the letter the model wrote is only the fallback.
    by_text: dict[str, dict[str, str]] = {}
    out, block, number = [], [], None

    def flush():
        nonlocal block, number
        if not block:
            return
        if number and len(block) >= 2:
            texts = [b[3] for b in block]
            expected = correct.get(number, "")
            current_letters = [b[1].lower() for b in block]
            idx = next(
                (i for i, t in enumerate(texts)
                 if expected and normalized(t) == normalized(expected)),
                None,
            )
            if idx is None and number in correct_letter:
                # With no text match, the declared letter is trusted.
                letter = correct_letter[number]
                idx = current_letters.index(letter) if letter in current_letters else None
            if idx is not None:
                destination = min(target_position.get(number, 0), len(texts) - 1)
                # The permutation is carried as positions, not as texts: two
                # options that happen to read the same would otherwise be
                # indistinguishable and the mapping would point at the wrong one.
                others = [i for i in range(len(texts)) if i != idx]
                rng.shuffle(others)
                order = others[:destination] + [idx] + others[destination:]
                letters = "ABC" if uppercase_options else "abc"
                indent, separator = block[0][0], block[0][2]
                for pos, origin in enumerate(order):
                    out.append(f"{indent}{letters[pos]}{separator} {texts[origin]}")
                moved[number] = {
                    current_letters[origin]: letters[pos]
                    for pos, origin in enumerate(order)
                }
                by_text[number] = {
                    normalized(texts[origin]): letters[pos]
                    for pos, origin in enumerate(order)
                }
                new_letters[number] = letters[destination]
                block = []
                return
        out.extend(f"{a}{b}{sep} {c}" for a, b, sep, c in block)
        block = []

    for i, line in enumerate(lines):
        if i >= cut:
            break
        m = OPTION.match(line)
        if m:
            block.append((m.group(1), m.group(2), m.group(3), m.group(4)))
            continue
        flush()
        p_ = QUESTION.match(line)
        if p_:
            number = p_.group(1)
        out.append(line)
    flush()

    def relocated(number: str | None, letter: str, rest: str) -> str:
        """Where the option this line is about ended up.

        The text wins over the letter. The model gets its own letters wrong, and
        when it does, trusting the letter writes that mistake into a key an adult
        is going to mark with.
        """
        if not number:
            return letter
        quoted = QUOTE.search(rest)
        if quoted:
            found = by_text.get(number, {}).get(normalized(quoted.group(1)))
            if found:
                return found if letter.islower() else found.upper()
        found = moved.get(number, {}).get(letter.lower())
        return (found if letter.islower() else found.upper()) if found else letter

    # Reading the answers and then finding no options to move is the same
    # failure as not reading the answers, and it arrives the same way: the model
    # writes the options in a shape this file has not seen before. It happened
    # with "(a) text", which the option pattern did not match, and the quiz came
    # out with the correct answer wherever the model had left it.
    if not new_letters:
        (say or print_progress)(
            "    the options could not be read: left in the order the model "
            "chose them"
        )
        return quiz

    # Rewrite the answers with the new letters: the correct one, and every
    # reference to a wrong one in the lines under it.
    current = None
    for line in lines[cut:]:
        m = ANSWER_BLOCK.match(line)
        if m:
            current = m.group(2)
            letter = relocated(current, m.group(3), m.group(5))
            out.append(f"{m.group(1)}{letter}{m.group(4)}{m.group(5)}")
            continue
        m = ANSWER.match(line)
        if m:
            current = m.group(2)
            one_line = new_letters.get(current)
            out.append(
                f"{m.group(1)}{one_line}{m.group(4)}{m.group(5)}{m.group(6)}{m.group(7)}"
                if one_line
                else line
            )
            continue
        m = REFERENCE.match(line)
        if m and current:
            letter = relocated(current, m.group(2), m.group(4))
            out.append(f"{m.group(1)}{letter}{m.group(3)}{m.group(4)}")
            continue
        out.append(line)
    return "\n".join(out)


def week_material_input(profile: dict, subject: str | None, objective: str,
                        excerpt: str, brief: dict | None = None) -> str:
    """What a story, a quiz or a narration sends for one week.

    The depth for the child's age always comes before the objective. When a
    learning brief exists, its goal and evidence come before the objective too.

    The same text for all three, on purpose: they are three readings of one
    session. A function of its own so a comparison between models sends
    exactly this.
    """
    context = planning_context(profile, brief)
    return (
        f"{profile_block(profile, subject, None)}\n"
        + (f"{context}\n" if context else "")
        + f"Objective for this session: {objective}\n\n"
        f"---\nTRANSCRIPT\n\n{excerpt}"
    )


def generate(
    unit_id: str,
    only_kind: str | None = None,
    only_week: int | None = None,
    redo: bool = False,
    report: Reporter | None = None,
) -> dict:
    """Generates story and quiz for the approved weeks. Returns the count."""
    say = report or print_progress

    unit = fetch_one(f"SELECT * FROM {unit_id};")
    profile = fetch_one(f"SELECT * FROM {unit['student_profile']};")
    transformations = {t["name"]: t for t in get("/api/transformations")}
    brief = brief_of(unit_id)

    weeks = rows(
        f"SELECT * FROM curriculum_week WHERE unit = {unit_id} ORDER BY week;"
    )
    pending = [
        w
        for w in weeks
        if w.get("approved") and (not only_week or w["week"] == only_week)
    ]
    unapproved = sum(1 for w in weeks if not w.get("approved"))
    if unapproved:
        say(f"{unapproved} unapproved weeks, skipped")
    if not pending:
        say("nothing to generate")
        return {"generated_items": 0, "unapproved": unapproved}

    if only_kind:
        wanted = [only_kind]
    else:
        # Generating what this child is never going to be shown is a minute of
        # the laptop's GPU spent on nothing, per week, per child.
        wanted = materials_for(profile.get("assessment"))
    total = len(pending) * len(wanted)
    say(f"material for a student aged {profile['age']}\n", 0, total)

    done, generated_items = 0, 0
    for week_row in pending:
        source = get(f"/api/sources/{week_row['source']}")
        transcript = source.get("full_text") or ""
        base = week_material_input(
            profile, unit["subject"], week_row["objective"],
            relevant_excerpt(transcript, week_row["objective"]),
            brief,
        )
        for key in wanted:
            name, field, label = MATERIALS[key]
            if week_row.get(field) and not redo:
                done += 1
                say(f"  week {week_row['week']:2} | {label}: already exists", done, total)
                continue
            started = time.time()
            say(f"week {week_row['week']}: writing the {label.lower()}", done, total)
            out = execute(transformations[name]["id"], base, report=say)
            done += 1
            if not out:
                say(
                    f"  week {week_row['week']:2} | {label}: the model returned nothing",
                    done, total,
                )
                continue
            if key == "quiz":
                out = shuffle_options(strip_emphasis(out), say)
            note_id = save_note(
                str(unit["notebook"]),
                f"{label} · Week {week_row['week']} — {source['title'][:44]}",
                out,
            )
            sql(f"UPDATE {week_row['id']} SET {field} = {note_id};")
            generated_items += 1
            say(
                f"  week {week_row['week']:2} | {label:6} | {time.time() - started:4.0f}s | "
                f"{len(out):5} chars",
                done, total,
            )
    return {"generated_items": generated_items, "unapproved": unapproved}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--unit", required=True)
    ap.add_argument("--only", choices=list(MATERIALS), help="generate just this one")
    ap.add_argument("--week", type=int)
    ap.add_argument("--redo", action="store_true")
    args = ap.parse_args()
    generate(args.unit, only_kind=args.only, only_week=args.week, redo=args.redo)
    return 0


if __name__ == "__main__":
    sys.exit(main())
