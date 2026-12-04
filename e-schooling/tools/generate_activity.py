"""Something to do with the hands, out of what is already in the house.

The last of the five formats document 17 asks for, and the only one where the
guard cannot be anchoring. Every other check in this product asks "does the
source support this?", and for an activity that is beside the point: "use a
candle" is not wrong about the material, it is wrong about a kitchen with a
seven-year-old in it.

The guard lives in `safe_materials.py` and is an **allow-list**, for the reason
written there: a ban-list is a negative and there is always one more dangerous
thing nobody listed. Here is what this file adds to it:

**Refusal is the whole answer, not a retry.** An activity that asks for something
off the list is thrown away and the reasons are handed back. It is not
regenerated hoping for better, and it is certainly not trimmed to fit — trimming
would leave step four saying "now heat it" with nothing to heat it with, which
still reads like an activity.

**The reasons are kept.** "Refused: asks for a candle" is worth more to the adult
than silence, and it is the only way anybody would notice the list needs a word
adding to it.

Usage:
    generate_activity.py --unit curriculum_unit:xxx --week 3
    generate_activity.py --unit curriculum_unit:xxx --week 3 --dry-run
"""

from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import safe_materials  # noqa: E402
from anchor_citations import get, relevant_excerpt  # noqa: E402
from generate_guide import execute, fetch_one, profile_block, save_note  # noqa: E402
from migrate import record_id, rows, sql  # noqa: E402
from progress import Reporter, print_progress  # noqa: E402

#: How many times to ask again after a refusal.
#:
#: Two, and then it stops. A model that has reached for the hob twice is not
#: going to find the paper-and-string version on the fifth try, and a loop that
#: keeps asking until something passes is a loop that eventually gets an unsafe
#: activity past a list with a hole in it. Refusing is a fine outcome.
TRIES = 3


def activity_input(profile: dict, subject: str | None, objective: str | None,
                   excerpt: str) -> str:
    """What an activity sends: the profile, the week's objective, the excerpt.

    A function of its own so a comparison between models sends exactly this.
    """
    return (
        f"{profile_block(profile, subject, None)}\n"
        f"Objective for this session: {objective}\n\n"
        f"---\nTRANSCRIPT\n\n{excerpt}"
    )


def generate(unit_id: str, week: int, dry_run: bool = False,
             report: Reporter | None = None) -> dict:
    """Writes one activity for a week, or says why it would not."""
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

    transformation = next(
        t for t in get("/api/transformations") if t["name"] == "Hands-on activity"
    )
    text = activity_input(
        profile, unit.get("subject"), row.get("objective"),
        relevant_excerpt(row.get("transcript") or "", row.get("objective") or ""),
    )

    started = time.time()
    refused: list[str] = []
    for attempt in range(1, TRIES + 1):
        output = execute(transformation["id"], text, report=say)
        if not output:
            raise SystemExit("the transformation returned nothing")
        refused = safe_materials.refuse(output)
        if not refused:
            say(f"  {time.time() - started:.0f}s | safe on attempt {attempt}", 2, 2)
            if dry_run:
                say("\n" + output)
                return {"activity": None, "attempts": attempt}
            note_id = save_note(
                str(unit["notebook"]),
                f"Activity — week {int(week)} of {unit.get('subject', '')[:40]}",
                output,
            )
            sql(f"UPDATE {row['id']} SET activity_note = {record_id(note_id)};")
            say(f"  saved as a note: {note_id}")
            return {"activity": note_id, "attempts": attempt}
        say(f"  attempt {attempt} refused: {'; '.join(refused[:3])}", attempt, TRIES)

    # Not a failure to hide. The material may simply not have a paper-and-string
    # activity in it, and saying so beats an activity nobody checked.
    say("no safe activity after 3 tries; nothing saved")
    return {"activity": None, "refused": refused, "attempts": TRIES}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--unit", required=True)
    ap.add_argument("--week", type=int, required=True)
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()
    generate(args.unit, args.week, dry_run=args.dry_run)
    return 0


if __name__ == "__main__":
    sys.exit(main())
