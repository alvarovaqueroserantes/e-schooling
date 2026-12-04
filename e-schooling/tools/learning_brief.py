"""The learning brief: what a unit is for, agreed with the parent before planning.

The project lead tested the plans and found two things wrong with them. They
ignored the child's age (a 12- and a 17-year-old learning about pyramids got
the same weeks) and they covered "everything" in the sources, because nobody
had said what the child should get out of them.

So a unit can now carry a brief, built the way a consultant would build it:

  1. the parent states a **goal** (what the child should learn) and a
     **reason** (why it matters to them);
  2. the "Learning consultant" prompt reads those with the child's profile and
     asks three to five short follow-up questions;
  3. the parent answers, and the "Learning brief" prompt consolidates it all
     into four sections: goal, prior knowledge, expected outcome and how the
     parent will know it was learned;
  4. the parent can edit that text, and the sequencer and the week generators
     read it (`planning_context`).

A unit with no brief gets no goal text from `brief_block`. Weekly generators
still receive the child's age depth; the subject and objective remain their
focus unless the parent adds a brief.

Both prompts answer in one-line-per-item shapes (`QUESTION 1 | ...`,
`GOAL | ...`) because a local model follows those reliably and they parse with
a strict rule. Whatever does not parse is reported, and the brief falls back to
the parent's own words rather than to nothing.

Usage:
    learning_brief.py --unit curriculum_unit:xxx --goal "..." --reason "..."
    learning_brief.py --unit curriculum_unit:xxx --answer "..." --answer "..."
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from anchor_citations import get  # noqa: E402
from generate_guide import execute, fetch_one, profile_block  # noqa: E402
from migrate import rows  # noqa: E402
from progress import Reporter, print_progress  # noqa: E402

#: The transformation names, as in the prompts' `name:` headers. Immutable.
CONSULTANT = "Learning consultant"
BRIEF = "Learning brief"

MAX_QUESTIONS = 5

QUESTION_LINE = re.compile(
    r"^\s*QUESTION\s+(\d{1,2})\s*\|\s*(.+?)\s*$", re.IGNORECASE | re.MULTILINE
)
SECTION_LINE = re.compile(
    r"^\s*\**(GOAL|PRIOR KNOWLEDGE|OUTCOME|EVIDENCE)\**\s*\|\s*(.+?)\s*$",
    re.IGNORECASE | re.MULTILINE,
)

#: The brief's sections, from the model's key to the label the parent reads.
SECTIONS: tuple[tuple[str, str], ...] = (
    ("GOAL", "Goal"),
    ("PRIOR KNOWLEDGE", "Prior knowledge"),
    ("OUTCOME", "Expected outcome"),
    ("EVIDENCE", "How you will know"),
)

# How long each piece may be. A brief is a paragraph, not an essay, and every
# character of it is sent with every week of the plan.
GOAL_LIMIT = 600
ANSWER_LIMIT = 600
BRIEF_LIMIT = 2000


def depth_for(age: int | None) -> str:
    """How deep a plan should go at this age, said in things the child does.

    Stated in the input rather than left to the model because "match the
    ambition to the age" was already in the sequencer's prompt and the plans
    still came out the same for twelve and seventeen.
    """
    if not age:
        return ""
    if age <= 8:
        band = ("concrete and story-led: who, what, where; one idea per "
                "session; no abstract causes")
    elif age <= 11:
        band = ("concrete first, then a simple why: describe, order and "
                "compare; short explanations")
    elif age <= 14:
        band = ("causes and consequences: explain why things happened, compare "
                "sources and begin to use evidence")
    else:
        band = ("analysis and judgement: weigh competing interpretations, use "
                "evidence and its limits, connect to wider themes")
    return f"Depth for a {age}-year-old: {band}"


def consultant_input(profile: dict, subject: str, goal: str,
                     reason: str | None) -> str:
    """What the consultant sends: the profile, the subject, goal and reason."""
    return (
        f"{profile_block(profile, subject, None)}\n\n"
        f"GOAL: {goal.strip()}\n"
        f"REASON: {(reason or '').strip() or 'Not stated'}"
    )


def brief_input(profile: dict, subject: str, goal: str, reason: str | None,
                questions: list[str], answers: list[str]) -> str:
    """What the consolidation sends: the consultant's input plus the answers."""
    pairs = []
    for i, question in enumerate(questions):
        answer = (answers[i] or "").strip() if i < len(answers) else ""
        pairs.append(f"Q: {question}\nA: {answer or 'Not answered'}")
    return (
        f"{consultant_input(profile, subject, goal, reason)}\n\n"
        "QUESTIONS AND ANSWERS\n\n" + ("\n\n".join(pairs) or "None asked")
    )


def parse_questions(output: str) -> tuple[list[str], list[str]]:
    """The follow-up questions, and what was wrong with the output.

    The `QUESTION n |` lines first. A model that ignored the shape but still
    wrote questions is read line by line for sentences ending in `?`, and that
    is reported: questions are better than none, and the parent sees them all.
    """
    warnings: list[str] = []
    found = [m.group(2).strip(" *") for m in QUESTION_LINE.finditer(output)]
    if not found:
        found = [
            re.sub(r"^\s*(?:[-*•]|\d{1,2}[.)])\s*", "", line).strip(" *")
            for line in output.splitlines()
            if line.strip().rstrip("*").endswith("?")
        ]
        if found:
            warnings.append(
                "the consultant ignored the QUESTION format; questions read "
                "from lines ending in ?"
            )
    questions: list[str] = []
    for q in found:
        if q and q.lower() not in {x.lower() for x in questions}:
            questions.append(q[:300])
    if len(questions) > MAX_QUESTIONS:
        warnings.append(
            f"{len(questions)} questions, keeping the first {MAX_QUESTIONS}"
        )
        questions = questions[:MAX_QUESTIONS]
    return questions, warnings


def parse_brief(output: str) -> tuple[str, list[str]]:
    """The four sections as the text the parent reviews, and what is missing."""
    found: dict[str, str] = {}
    for match in SECTION_LINE.finditer(output):
        found.setdefault(match.group(1).upper(), match.group(2).strip(" *"))
    warnings = [
        f"the brief has no {key} line" for key, _ in SECTIONS if key not in found
    ]
    if not found:
        return "", warnings
    text = "\n".join(
        f"{label}: {found.get(key, 'Not stated')}" for key, label in SECTIONS
    )
    return text, warnings


def fallback_brief(goal: str, reason: str | None, questions: list[str],
                   answers: list[str]) -> str:
    """The parent's own words, arranged, for when the model gave nothing usable."""
    lines = [f"Goal: {goal.strip()}"]
    if reason and reason.strip():
        lines.append(f"Why it matters: {reason.strip()}")
    for i, question in enumerate(questions):
        if i < len(answers) and answers[i] and answers[i].strip():
            lines.append(f"{question} {answers[i].strip()}")
    return "\n".join(lines)


def brief_block(brief: dict | None) -> str:
    """The brief as the plan's models see it, or nothing without one.

    The consolidated text when there is one; before that, the goal and the
    reason the parent typed, which already say more than no brief at all.
    """
    if not brief:
        return ""
    text = (brief.get("brief") or "").strip()
    if not text:
        goal = (brief.get("goal") or "").strip()
        if not goal:
            return ""
        text = f"Goal: {goal}"
        reason = (brief.get("reason") or "").strip()
        if reason:
            text += f"\nWhy it matters: {reason}"
    return (
        "LEARNING BRIEF (agreed with the parent)\n"
        f"{text[:BRIEF_LIMIT]}\n"
        "Every objective must serve this brief. Leave out what the source "
        "covers that the brief does not need."
    )


def planning_context(profile: dict, brief: dict | None) -> str:
    """What a plan or a week adds to the profile: the depth line and the brief."""
    parts = [depth_for(profile.get("age")), brief_block(brief)]
    return "\n\n".join(p for p in parts if p)


def focus_of(subject: str, brief: dict | None) -> str:
    """What the sources are ranked against: the subject, sharpened by the goal."""
    goal = ((brief or {}).get("goal") or "").strip()
    return f"{subject}. {goal}" if goal else subject


# ------------------------------------------------------------------- storage


def literal(value) -> str:
    """A string or a list as a SurrealQL literal. JSON's quoting is SurrealQL's."""
    return json.dumps(value, ensure_ascii=False)


def brief_of(unit_id: str) -> dict | None:
    found = rows(f"SELECT * FROM learning_brief WHERE unit = {unit_id} LIMIT 1;")
    return found[0] if found else None


def _write(unit_id: str, fields: dict) -> dict:
    assignments = ", ".join(
        f"{key} = {'NONE' if value is None else literal(value)}"
        for key, value in fields.items()
    )
    existing = brief_of(unit_id)
    if existing:
        written = rows(f"UPDATE {existing['id']} SET {assignments};")
    else:
        written = rows(f"CREATE learning_brief SET unit = {unit_id}, {assignments};")
    return written[0] if written else {**(existing or {}), **fields}


def transformation_id(name: str) -> str:
    found = next((t for t in get("/api/transformations") if t["name"] == name), None)
    if not found:
        raise SystemExit(
            f"the “{name}” transformation is not registered. "
            "Run transformations.py to sync the prompts"
        )
    return found["id"]


# ------------------------------------------------------------------ the steps


def ask(unit_id: str, goal: str, reason: str | None = None,
        report: Reporter | None = None) -> dict:
    """Step 1: stores goal and reason, and the consultant's questions.

    Starting again replaces the questions, the answers and the brief: they were
    about the old goal.
    """
    say = report or print_progress
    goal = (goal or "").strip()[:GOAL_LIMIT]
    if not goal:
        raise SystemExit("a learning goal is needed")
    reason = (reason or "").strip()[:GOAL_LIMIT] or None
    unit = fetch_one(f"SELECT * FROM {unit_id};")
    profile = fetch_one(f"SELECT * FROM {unit['student_profile']};")

    say("the consultant is reading the goal...", 0, 2)
    output = execute(
        transformation_id(CONSULTANT),
        consultant_input(profile, unit["subject"], goal, reason),
        report=say,
    )
    questions, warnings = parse_questions(output or "")
    for w in warnings:
        say(f"  warning: {w}", 1, 2)
    if not questions:
        say("  the consultant asked nothing; the brief will use the goal as it is", 1, 2)
    _write(unit_id, {"goal": goal, "reason": reason, "questions": questions,
                     "answers": [], "brief": None})
    say(f"  {len(questions)} questions for the parent", 2, 2)
    return {"questions": len(questions), "warnings": warnings}


def consolidate(unit_id: str, answers: list[str],
                report: Reporter | None = None) -> dict:
    """Step 2: the answers in, the brief out, ready for the parent to edit."""
    say = report or print_progress
    current = brief_of(unit_id)
    if not current or not current.get("goal"):
        raise SystemExit("this unit has no learning goal yet")
    questions = list(current.get("questions") or [])
    answers = [(a or "").strip()[:ANSWER_LIMIT] for a in answers][: len(questions)]
    unit = fetch_one(f"SELECT * FROM {unit_id};")
    profile = fetch_one(f"SELECT * FROM {unit['student_profile']};")

    say("writing the learning brief...", 0, 2)
    output = execute(
        transformation_id(BRIEF),
        brief_input(profile, unit["subject"], current["goal"],
                    current.get("reason"), questions, answers),
        report=say,
    )
    text, warnings = parse_brief(output or "")
    for w in warnings:
        say(f"  warning: {w}", 1, 2)
    fell_back = not text
    if fell_back:
        say("  nothing usable came back; the brief is the parent's own words", 1, 2)
        text = fallback_brief(current["goal"], current.get("reason"), questions, answers)
    _write(unit_id, {"answers": answers, "brief": text[:BRIEF_LIMIT]})
    say("  brief ready for review", 2, 2)
    return {"fell_back": fell_back, "warnings": warnings}


def edit(unit_id: str, text: str) -> dict:
    """The parent's own version of the brief. Theirs wins; nothing regenerates it."""
    if not brief_of(unit_id):
        raise SystemExit("this unit has no learning goal yet")
    text = (text or "").strip()[:BRIEF_LIMIT]
    return _write(unit_id, {"brief": text or None})


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--unit", required=True)
    ap.add_argument("--goal")
    ap.add_argument("--reason")
    ap.add_argument("--answer", action="append", default=None)
    args = ap.parse_args()
    if args.goal:
        ask(args.unit, args.goal, args.reason)
    if args.answer is not None:
        consolidate(args.unit, args.answer)
    current = brief_of(args.unit)
    if current:
        for i, q in enumerate(current.get("questions") or [], 1):
            print(f"{i}. {q}")
        if current.get("brief"):
            print("\n" + current["brief"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
