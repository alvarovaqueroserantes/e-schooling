"""The subject's dated events, gathered from its sources and verified.

The reading of it is in `timeline.py`; this is the part that talks to a model and
to the database. Three steps, and the middle one is the point:

1. find the passages of every source that contain a date, and show the model
   only those;
2. **throw away every entry whose date the source does not say.** Literal, not
   fuzzy — a date is a short exact string;
3. draw what survived, and print how many did not.

Per subject and not per week: a timeline of one week is four events, and what a
family wants to see is the shape of the term.

Usage:
    generate_timeline.py --unit curriculum_unit:xxx
    generate_timeline.py --unit curriculum_unit:xxx --dry-run
"""

from __future__ import annotations

import argparse
import re
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import timeline as _timeline  # noqa: E402
from anchor_citations import get  # noqa: E402
from generate_guide import execute, fetch_one, save_note  # noqa: E402
from migrate import record_id, rows, sql  # noqa: E402
from progress import Reporter, print_progress  # noqa: E402

#: One entry: `<date> | <what happened>`. Anything that is not this shape is not
#: an entry — the same strictness the syllabus parser uses, for the same reason.
LINE = re.compile(r"^\s*([^|\n]{2,40}?)\s*\|\s*(.+?)\s*$", re.MULTILINE)

# One source per request. The whole subject at once would not fit in the context
# and would take a quarter of an hour; a source is the natural unit anyway,
# because a source is what its dates have to be verified against.


def timeline_input(transcript: str) -> str:
    """What one source sends: its dated passages and nothing else.

    A function of its own so a comparison between models sends exactly this.
    """
    return "\n\n---\n\n".join(_timeline.passages(transcript))


def parse(output: str) -> list[dict]:
    """The model's lines, without the ones that are not lines."""
    out = []
    for date, what in LINE.findall(output or ""):
        if _timeline.when(date) is None:
            # No date, no entry. The verification below would drop it anyway;
            # dropping it here keeps the count honest about what was rejected
            # for being undated versus for being invented.
            continue
        out.append({"date": date.strip(), "what": what.strip(" .*")})
    return out


def generate(unit_id: str, dry_run: bool = False,
             report: Reporter | None = None) -> dict:
    """Reads every source of the subject and returns the verified timeline."""
    say = report or print_progress
    unit = fetch_one(f"SELECT * FROM {record_id(unit_id)};")
    weeks = rows(
        "SELECT week, source.id AS source, source.title AS title, "
        f"source.full_text AS transcript FROM curriculum_week "
        f"WHERE unit = {record_id(unit_id)} ORDER BY week;"
    )
    if not weeks:
        raise SystemExit("this subject has no weeks yet")

    transformation = next(
        t for t in get("/api/transformations") if t["name"] == "Timeline"
    )
    sources = {str(w["source"]): (w.get("transcript") or "") for w in weeks}
    titles = {str(w["source"]): w.get("title") for w in weeks}

    proposed: list[dict] = []
    started = time.time()
    with_dates = [w for w in weeks if _timeline.passages(w.get("transcript") or "")]
    say(f"{len(with_dates)} of {len(weeks)} sources mention a date", 0, len(with_dates) or 1)
    for done, week in enumerate(with_dates, 1):
        found = _timeline.passages(week.get("transcript") or "")
        output = execute(
            transformation["id"], timeline_input(week.get("transcript") or ""), report=say
        )
        for entry in parse(output):
            proposed.append({**entry, "source": str(week["source"]),
                             "title": titles.get(str(week["source"]))})
        say(f"  week {week['week']}: {len(found)} dated passages", done, len(with_dates))

    kept, dropped = _timeline.keep(proposed, sources)
    say(
        f"  {time.time() - started:.0f}s | {len(kept)} events kept, "
        f"{len(dropped)} dropped for a date the source does not say",
        len(with_dates) or 1, len(with_dates) or 1,
    )
    page = _timeline.draw(
        kept, subject=unit.get("subject") or "Subject", dropped=len(dropped)
    )
    if dry_run:
        for entry in kept:
            say(f"  {entry['date']:>12}  {entry['what'][:66]}")
        return {"events": len(kept), "dropped": len(dropped), "note_of": None}

    note_id = save_note(
        str(unit["notebook"]),
        f"Timeline — {unit.get('subject', '')[:44]}",
        "\n".join(f"- **{e['date']}** — {e['what']}" for e in kept) or "No dated events.",
    )
    # Linked from the subject rather than found by title later: the relation
    # between a note and its notebook is upstream's own graph edge, and looking
    # it up that way is exactly where the shared-material check tripped in phase
    # 4.
    sql(f"UPDATE {record_id(unit_id)} SET timeline_note = {record_id(note_id)};")
    say(f"  saved as a note: {note_id}")
    return {"events": len(kept), "dropped": len(dropped), "note_of": note_id,
            "page": page}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--unit", required=True)
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()
    generate(args.unit, dry_run=args.dry_run)
    return 0


if __name__ == "__main__":
    sys.exit(main())
