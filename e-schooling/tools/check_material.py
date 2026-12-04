"""One command instead of reading six guides.

`quality.py` measures; this walks the database and prints. Per subject, because
that is the unit somebody decides to regenerate.

The output is meant to be boring. A report that always has something in it is a
report nobody reads, and then the one week that mattered goes past with the rest.

Usage:
    check_material.py
    check_material.py --unit curriculum_unit:xxx
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import quality  # noqa: E402
from migrate import record_id, rows  # noqa: E402


def look(unit_id: str | None = None) -> dict:
    """Every week's material, measured. Returns the counts and the complaints."""
    where = f"WHERE unit = {record_id(unit_id)} " if unit_id else ""
    weeks = rows(
        "SELECT week, unit.subject AS subject, guide_note.content AS guide, "
        f"quiz_note.content AS quiz FROM curriculum_week {where}ORDER BY week;"
    )
    looked = []
    for w in weeks:
        guide = quality.of_guide(w["guide"]) if w.get("guide") else None
        quiz = quality.of_quiz(w["quiz"]) if w.get("quiz") else None
        looked.append({
            "week": w["week"],
            "subject": w.get("subject"),
            "guide": guide,
            "quiz": quiz,
            "complaints": quality.complaints(guide, quiz),
        })
    return {
        "weeks": looked,
        "ideas": sum(x["guide"]["ideas"] for x in looked if x["guide"]),
        "anchored": sum(x["guide"]["anchored"] for x in looked if x["guide"]),
        "unsupported": sum(x["guide"]["unsupported"] for x in looked if x["guide"]),
        "disputed": sum(x["guide"]["disputed"] for x in looked if x["guide"]),
        "spanish": sum(
            1 for x in looked
            if (x["guide"] and x["guide"]["spanish"])
            or (x["quiz"] and x["quiz"]["spanish"])
        ),
        "to_look_at": [x for x in looked if x["complaints"]],
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--unit", help="just this subject")
    args = ap.parse_args()

    found = look(args.unit)
    print(
        f"{len(found['weeks'])} weeks · {found['ideas']} ideas · "
        f"{found['anchored']} anchored · {found['unsupported']} unsupported · "
        f"{found['disputed']} disputed"
    )
    if found["spanish"]:
        print(f"{found['spanish']} week(s) still in the old language")
    if not found["to_look_at"]:
        # The usual answer, and the one worth being able to trust.
        print("\nNothing worth looking at.")
        return 0
    print(f"\n{len(found['to_look_at'])} worth looking at:")
    for week in found["to_look_at"]:
        print(f"\n  week {week['week']} of “{week['subject']}”")
        for why in week["complaints"]:
            print(f"    - {why}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
