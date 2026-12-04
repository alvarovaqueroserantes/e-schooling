"""A record of what was taught: what, when, with what material and towards what.

Document 09 marks it as the feature that adds the most value for the least
effort, and it is right about one thing: **this data already exists**. Every week
of the syllabus stores its objective, its source and the date its material was
generated. Keeping the record stops being a separate task and becomes a
by-product of using the platform normally.

That matters because in several places it is compulsory. New York requires a plan
at the start of the year, four quarterly reports of hours and content, and an
annual assessment; Pennsylvania and Ohio require portfolio review by a certified
evaluator. Families agree it is the most hated part.

Usage:
    portfolio.py --student student_profile:xxx
    portfolio.py --student student_profile:xxx -o report.md
"""

from __future__ import annotations

import argparse
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from migrate import rows  # noqa: E402


def as_date(value) -> str:
    return str(value)[:10] if value else "—"


def build(student_id: str) -> str:
    students = rows(f"SELECT * FROM {student_id};")
    if not students:
        raise SystemExit(f"cannot find {student_id}")
    student = students[0]

    units = rows(
        "SELECT *, notebook.name AS notebook_name FROM curriculum_unit "
        f"WHERE student_profile = {student_id};"
    )

    # What was taught, as opposed to what was prepared. Until this existed the
    # report printed the generation date under a column headed "Date", which for
    # a document whose purpose is to say what was taught is the wrong field said
    # with confidence.
    taught: dict[str, dict] = {}
    # Sessions that belong to no week: a museum, a book on the sofa, a sitting
    # with a sibling around material that is only in the sibling's syllabus.
    # Keyed by nothing and counted separately, because filing them under a week
    # would be inventing one and dropping them would be the record undercounting
    # — which is the same failure this whole report was written to fix, pointing
    # the other way.
    loose: list[dict] = []
    for s in rows(
        "SELECT *, week.id AS week_id, source.title AS material, "
        "together.id AS together FROM learning_session "
        f"WHERE student_profile = {student_id} ORDER BY happened_on;"
    ):
        if not s.get("week_id"):
            loose.append({
                "on": as_date(s.get("happened_on")),
                "minutes": s.get("minutes"),
                "material": s.get("material"),
                "together": bool(s.get("together")),
                "note": s.get("note"),
            })
            continue
        key = str(s["week_id"])
        prev = taught.get(key)
        minutes = (prev or {}).get("minutes")
        taught[key] = {
            # The first sitting is the date; a week spread over two days is one
            # week taught, not two.
            "on": as_date((prev or s).get("happened_on")),
            "minutes": (minutes or 0) + (s.get("minutes") or 0) or None,
        }

    out = [
        f"# Activity record — {student['name']}",
        "",
        f"**Age:** {student['age']} · **Language:** {student.get('language', '—')}",
        "",
        "Generated automatically from the material actually produced and from what "
        "was marked as taught. Each row is a session with its objective, the source "
        "it rests on, and the date it was taught.",
        "",
    ]

    prepared = done = 0
    minutes_total = 0
    unmeasured = 0
    by_month: dict[str, int] = defaultdict(int)
    minutes_by_subject: dict[str, int] = defaultdict(int)
    reading: list[tuple[str, str, str]] = []

    for unit in units:
        weeks = rows(
            "SELECT *, source.title AS source, source.full_text AS text "
            f"FROM curriculum_week WHERE unit = {unit['id']} ORDER BY week;"
        )
        ready = [s for s in weeks if s.get("approved") and s.get("guide_note")]
        unit_done = [s for s in weeks if str(s["id"]) in taught]
        out += [
            f"## {unit['subject']}",
            "",
            f"{'An' if str(unit['weeks']).startswith(('8', '11', '18')) else 'A'} "
            f"{unit['weeks']}-week unit · notebook “{unit.get('notebook_name')}” · "
            f"{len(ready)} of {len(weeks)} sessions prepared · "
            f"**{len(unit_done)} taught**",
            "",
            "| Week | Taught | Minutes | Objective | Source | Material |",
            "|---|---|---|---|---|---|",
        ]
        for week in weeks:
            if not week.get("approved"):
                continue
            prepared += 1
            record = taught.get(str(week["id"]))
            if record:
                done += 1
                by_month[record["on"][:7]] += 1
                if record["minutes"]:
                    minutes_total += record["minutes"]
                    minutes_by_subject[unit["subject"]] += record["minutes"]
                else:
                    unmeasured += 1

            material = []
            if week.get("guide_note"):
                material.append("guide")
            if week.get("story_note"):
                material.append("story")
            if week.get("quiz_note"):
                material.append("quiz")
            # The video URL is on the first line of the source's text.
            first = (week.get("text") or "").split("\n", 1)[0]
            url = first.replace("Video: ", "").strip() if first.startswith("Video: ") else ""
            # Nothing is truncated. This report is what gets shown to an
            # evaluator in the states that require it, and an objective cut off
            # mid-word — "...and its relation to socie" — documents badly the
            # very thing it is meant to document. The vertical bar does have to
            # be replaced: it would split the table cell.
            title = str(week.get("source") or "").replace("|", "/")
            source = f"[{title}]({url})" if url else title
            if record:
                reading.append((record["on"], title, unit["subject"]))
            out.append(
                f"| {week['week']} | {record['on'] if record else '—'} | "
                f"{record['minutes'] if record and record['minutes'] else '—'} | "
                f"{week['objective'].replace('|', '/')} | {source} | "
                f"{', '.join(material) or '—'} |"
            )
        out.append("")

    # What was taught away from the syllabus. It goes in the report because it
    # happened, and it goes in its own section because it is not a week of a
    # plan and printing it as one would say something untrue.
    if loose:
        out += [
            "## Taught outside the syllabus",
            "",
            "Sessions recorded by the adult that do not belong to a planned week: "
            "material worked with a sibling, a book, an outing.",
            "",
            "| Date | Material | Minutes | With | Notes |",
            "|---|---|---|---|---|",
        ]
        for item in loose:
            done += 1
            by_month[item["on"][:7]] += 1
            if item["minutes"]:
                minutes_total += item["minutes"]
                minutes_by_subject["Outside the syllabus"] += item["minutes"]
            else:
                unmeasured += 1
            title = str(item["material"] or "—").replace("|", "/")
            if item["material"]:
                reading.append((item["on"], title, "Outside the syllabus"))
            out.append(
                f"| {item['on']} | {title} | {item['minutes'] or '—'} | "
                f"{'the family' if item['together'] else '—'} | "
                f"{str(item['note'] or '—').replace('|', '/')} |"
            )
        out.append("")

    # The reading log, which several states ask for by title and which costs
    # nothing here: every week already records the source it drew on.
    if reading:
        out += ["## Reading log", "", "| Date | Material | Subject |", "|---|---|---|"]
        out += [f"| {on} | {title} | {subject} |" for on, title, subject in sorted(reading)]
        out.append("")

    out += [
        "## Summary",
        "",
        f"- Sessions prepared and approved: **{prepared}**",
        f"- Sessions taught: **{done}**",
        f"- Units: **{len(units)}**",
    ]
    if minutes_total:
        hours = minutes_total / 60
        out.append(f"- Time recorded: **{hours:.1f} h** ({minutes_total} min)")
        for subject in sorted(minutes_by_subject):
            m = minutes_by_subject[subject]
            out.append(f"  - {subject}: {m / 60:.1f} h")
    # Said rather than estimated. A guide carries its own per-step estimates and
    # adding them up would fill this in nicely, but an hour count nobody entered
    # is a guess dressed as a measurement — in a document a family may have to
    # defend in front of an evaluator.
    if unmeasured:
        out.append(
            f"- Sessions taught with no time recorded: **{unmeasured}** "
            "(not estimated: only what was entered is counted)"
        )
    if by_month:
        out.append("- Spread by month:")
        for month in sorted(by_month):
            out.append(f"  - {month}: {by_month[month]} sessions")
    out += [
        "",
        "---",
        "",
        "*This report covers the material prepared and approved by the responsible "
        "adult, and what was marked as taught. Time is only counted where somebody "
        "entered it; it is never estimated from the material.*",
    ]
    return "\n".join(out)



def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--student", required=True)
    ap.add_argument("-o", "--out")
    args = ap.parse_args()

    report = build(args.student)
    if args.out:
        Path(args.out).write_text(report, encoding="utf-8")
        print(f"written: {args.out}")
    else:
        print(report)
    return 0


if __name__ == "__main__":
    sys.exit(main())
