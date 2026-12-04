"""Generates the teaching guide for every approved week of a unit.

It closes the chain phase 4 asks for: the sequencer decides what gets taught each
week and this produces the material for each session.

It only works on **approved** weeks. That is document 03's gate: the AI proposes
and the adult decides, and nothing reaches the child without their having seen it
first. An unapproved week is skipped, not generated "just in case".

It is resumable: a week that already has a guide is not regenerated unless
asked.

Usage:
    generate_week_guides.py --unit curriculum_unit:xxx
    generate_week_guides.py --unit curriculum_unit:xxx --redo
"""

from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from anchor_citations import anchor, get, relevant_excerpt  # noqa: E402
from generate_guide import execute, fetch_one, profile_block, save_note  # noqa: E402
from learning_brief import brief_of, planning_context  # noqa: E402
from migrate import rows, sql  # noqa: E402
from progress import Reporter, print_progress  # noqa: E402


def week_guide_input(profile: dict, subject: str | None, objective: str,
                     excerpt: str, brief: dict | None = None) -> str:
    """What one week's guide sends: the profile, the week's objective, the excerpt.

    The depth for the child's age is always supplied. When there is a learning
    brief, it accompanies that guidance so the guide serves the parent's goal
    instead of covering the whole source.

    A function of its own so a comparison between models sends exactly this.
    """
    context = planning_context(profile, brief)
    return (
        f"{profile_block(profile, subject, None)}\n"
        + (f"{context}\n" if context else "")
        + f"Objective for this session, set by the syllabus: {objective}\n\n"
        f"---\nTRANSCRIPT\n\n{excerpt}"
    )


def weeks_of(unit_id: str) -> list[dict]:
    return rows(f"SELECT * FROM curriculum_week WHERE unit = {unit_id} ORDER BY week;")


def generate(
    unit_id: str,
    redo: bool = False,
    only_week: int | None = None,
    report: Reporter | None = None,
) -> dict:
    """Generates the pending guides and returns the count.

    `report` receives the progress. It exists so that whoever calls this from a
    service can show it on screen without parsing console output: the expensive
    lesson of this project is that parsing loosely structured text needs guards,
    and here it is enough for whoever knows to simply say.
    """
    say = report or print_progress

    unit = fetch_one(f"SELECT * FROM {unit_id};")
    profile = fetch_one(f"SELECT * FROM {unit['student_profile']};")
    transformation = next(
        t for t in get("/api/transformations") if t["name"] == "Teaching guide"
    )

    brief = brief_of(unit_id)
    weeks = weeks_of(unit_id)
    if not weeks:
        raise SystemExit(
            "this unit has no plan. Run sequence_curriculum.py first"
        )

    pending, skipped = [], {"unapproved": 0, "already_had": 0}
    for week in weeks:
        if only_week and week["week"] != only_week:
            continue
        if not week.get("approved"):
            skipped["unapproved"] += 1
            continue
        if week.get("guide_note") and not redo:
            skipped["already_had"] += 1
            continue
        pending.append(week)

    if skipped["unapproved"]:
        say(
            f"{skipped['unapproved']} unapproved weeks, skipped. "
            f"Approve them with sequence_curriculum.py --approve"
        )
    if skipped["already_had"]:
        say(f"{skipped['already_had']} weeks already have a guide (use --redo to regenerate)")
    if not pending:
        return {"generated_guides": 0, **skipped}

    total = len(pending)
    say(f"generating {total} guides for a student aged {profile['age']}\n", 0, total)
    generated_guides = 0
    for done, week in enumerate(pending):
        source = get(f"/api/sources/{week['source']}")
        transcript = source.get("full_text") or ""
        started = time.time()
        say(f"week {week['week']}: reading “{source['title'][:40]}”", done, total)
        # That week's objective goes into the prompt: the guide is not generated
        # over the source in the abstract, but towards where the plan points it.
        # With the whole transcript the model loses the structure if it is long.
        # It gets what is relevant to the objective; the later anchoring still
        # uses the full transcript, so the citations lose no precision.
        focused = relevant_excerpt(transcript, week["objective"])
        text = week_guide_input(profile, unit["subject"], week["objective"], focused,
                                brief)
        output = execute(transformation["id"], text, report=say,
                         expects_evidence=True)
        if not output:
            say(f"  week {week['week']}: the model returned nothing, skipped", done, total)
            continue
        anchored, stats = anchor(output, transcript)
        # A guide with no anchored idea has no traceability: the model skipped
        # the structure and there is no way to tell whether what it says comes
        # from the source. It is saved anyway — it has useful content — but with
        # a warning, and the warning inside the note itself so the adult sees it
        # while reviewing.
        if stats["ideas"] == 0:
            say(
                f"  week {week['week']:2} | WARNING: 0 ideas recognised, no citations. "
                f"The model ignored the structure; regenerate it with --redo --week {week['week']}",
                done, total,
            )
            anchored = (
                "> **Unverified.** The model did not follow the structure, so "
                "no claim could be anchored to the transcript. Check the "
                "content before using it.\n\n" + anchored
            )
        note_id = save_note(
            str(unit["notebook"]),
            f"Week {week['week']} — {source['title'][:52]}",
            f"**Objective for the week:** {week['objective']}\n\n{anchored}",
        )
        sql(f"UPDATE {week['id']} SET guide_note = {note_id};")
        generated_guides += 1
        say(
            f"  week {week['week']:2} | {time.time() - started:4.0f}s | "
            f"ideas {stats['ideas']} anchored {stats['anchored']} "
            f"unsupported {stats['unsupported']} | {source['title'][:38]}",
            done + 1, total,
        )
    return {"generated_guides": generated_guides, **skipped}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--unit", required=True)
    ap.add_argument("--redo", action="store_true", help="regenerate even if a guide exists")
    ap.add_argument("--week", type=int, help="only this week")
    args = ap.parse_args()
    generate(args.unit, redo=args.redo, only_week=args.week)
    return 0


if __name__ == "__main__":
    sys.exit(main())
