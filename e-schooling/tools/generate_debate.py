"""Two sides of something the material genuinely leaves open.

Document 17 asks for a debate format and says where it will pay off: "two
positions on something disputed, which is where the reference channel's material
has plenty to give". It is right about that, and the reason is already in the
database — every guide since phase B tags its ideas, and forty-three of them
across this installation's twelve guides carry `[DISPUTED: reason]`.

**So the model never chooses what is controversial.** It is handed a claim that
the anchoring step already marked, with the reason, and asked for the two cases.
Asking a model what is disputable here would always produce something, and a
manufactured argument in a nine-year-old's material teaches that a settled thing
is open — which is the opposite of the job and looks like nothing at all from the
outside.

And it is allowed to disagree. If, having read the source, the material does not
actually leave the claim open, the prompt asks it to say `NOT REALLY DISPUTED`
and stop. That answer is kept and shown rather than retried, because a debate
that could not be written honestly is a fact about the material and the adult
should have it.

Usage:
    generate_debate.py --unit curriculum_unit:xxx --week 3
    generate_debate.py --unit curriculum_unit:xxx --week 3 --list
"""

from __future__ import annotations

import argparse
import re
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import disputed  # noqa: E402
from anchor_citations import get, relevant_excerpt  # noqa: E402
from generate_guide import execute, fetch_one, profile_block, save_note  # noqa: E402
from migrate import record_id, rows, sql  # noqa: E402
from progress import Reporter, print_progress  # noqa: E402

#: The model's own way of refusing, which the prompt asks for by name. Kept and
#: shown rather than retried: "the material does not really leave this open" is
#: something the adult wants to know about their material.
REFUSED = re.compile(r"(?im)^\s*NOT\s+REALLY\s+DISPUTED\s*:\s*(.+?)\s*$")


def input_for(profile: dict, subject: str | None, idea: dict, transcript: str) -> str:
    """What the model is given: the profile, the claim, the reason, the source."""
    return (
        f"{profile_block(profile, subject, None)}\n\n"
        f"THE CLAIM UNDER DEBATE\n{idea['claim']}\n\n"
        f"WHY IT WAS FLAGGED AS DISPUTED\n{idea['reason']}\n\n"
        f"---\nTRANSCRIPT\n\n{relevant_excerpt(transcript, idea['claim'])}"
    )


def candidates(unit_id: str, week: int) -> list[dict]:
    """What this week's guide left open, for the adult to choose between."""
    found = rows(
        "SELECT guide_note.content AS guide FROM curriculum_week "
        f"WHERE unit = {record_id(unit_id)} AND week = {int(week)};"
    )
    return disputed.found_in(found[0].get("guide") or "") if found else []


def generate(unit_id: str, week: int, claim: str | None = None,
             dry_run: bool = False, report: Reporter | None = None) -> dict:
    """Writes the debate for one week. Nothing to debate is a real answer."""
    say = report or print_progress
    unit = fetch_one(f"SELECT * FROM {record_id(unit_id)};")
    profile = fetch_one(f"SELECT * FROM {unit['student_profile']};")

    weeks = rows(
        "SELECT *, source.full_text AS transcript FROM curriculum_week "
        f"WHERE unit = {record_id(unit_id)} AND week = {int(week)};"
    )
    if not weeks:
        raise SystemExit(f"week {week} is not in this subject")
    row = weeks[0]
    if not row.get("guide_note"):
        raise SystemExit("that week has no guide yet, so nothing has been flagged")

    ideas = candidates(unit_id, week)
    idea = disputed.chosen_from(ideas, claim)
    if not idea:
        # Not a failure. A week whose material leaves nothing open has nothing
        # to debate, and inventing one is the thing this format exists to avoid.
        say("nothing in this week's guide is marked as disputed: no debate")
        return {"debate": None, "why": "nothing disputed", "candidates": len(ideas)}

    say(f"debating: {idea['claim'][:70]}", 0, 2)
    transformation = next(
        t for t in get("/api/transformations") if t["name"] == "Debate"
    )
    started = time.time()
    output = execute(
        transformation["id"],
        input_for(profile, unit.get("subject"), idea, row.get("transcript") or ""),
        report=say,
    )
    if not output:
        raise SystemExit("the transformation returned nothing")

    refused = REFUSED.search(output)
    if refused:
        say(f"  {time.time() - started:.0f}s | the model says it is not really open", 2, 2)
        say(f"  {refused.group(1)}")
        return {
            "debate": None,
            "why": refused.group(1),
            "claim": idea["claim"],
            "candidates": len(ideas),
        }

    say(f"  {time.time() - started:.0f}s | {len(output)} chars", 2, 2)
    if dry_run:
        say("\n" + output)
        return {"debate": None, "claim": idea["claim"], "candidates": len(ideas)}

    note_id = save_note(
        str(unit["notebook"]),
        f"Debate — week {int(week)} of {unit.get('subject', '')[:40]}",
        output,
    )
    sql(f"UPDATE {row['id']} SET debate_note = {record_id(note_id)};")
    say(f"  saved as a note: {note_id}")
    return {"debate": note_id, "claim": idea["claim"], "candidates": len(ideas)}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--unit", required=True)
    ap.add_argument("--week", type=int, required=True)
    ap.add_argument("--claim", help="which of the disputed claims; the first by default")
    ap.add_argument("--list", action="store_true", help="just show what is disputed")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    if args.list:
        for idea in candidates(args.unit, args.week):
            print(f"- {idea['claim']}\n    because {idea['reason']}")
        return 0

    generate(args.unit, args.week, args.claim, dry_run=args.dry_run)
    return 0


if __name__ == "__main__":
    sys.exit(main())
