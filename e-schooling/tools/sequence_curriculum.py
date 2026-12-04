"""The curriculum sequencer: spreads a unit's sources across weeks.

This is phase 4 and the piece with the most uncertainty in the project.
Everything else is assembling things that already work; this is reasoning about
many sources and about time at once.

The scale problem drives the design. The channel's 96 transcripts come to some
473,000 tokens and the model holds 8,192: they do not fit, not remotely. So first
it RETRIEVES (which sources speak to this subject, by meaning) and only then
SEQUENCES over those, with a short descriptor of each. That scales to a catalogue
of any size.

The plan is stored structured in `curriculum_week` and a readable note is written
alongside. And it stops there: by document 03, the adult reviews the plan before
a single guide is generated.

Usage:
    sequence_curriculum.py --unit curriculum_unit:xxx
    sequence_curriculum.py --unit curriculum_unit:xxx --dry-run
"""

from __future__ import annotations

import argparse
import re
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import source_fit  # noqa: E402
from anchor_citations import cosine, embed, get  # noqa: E402
from generate_guide import execute, fetch_one, profile_block, save_note  # noqa: E402
from learning_brief import brief_of, focus_of, planning_context  # noqa: E402
from migrate import record_id, rows, sql  # noqa: E402
from progress import Reporter, print_progress  # noqa: E402

# One line of the plan. Parsed by a strict rule: whatever does not fit is
# reported instead of slipping through half-formed.
#
# `AFTER` is optional, and has to stay optional. It arrived with the blocks, and
# the model does not adopt a new field all at once — it writes some lines with it
# and some without for a while. A pattern that demanded it would stop matching
# half the plan, and the half it dropped would go missing with no error: exactly
# how the answer key stopped being shuffled, twice.
WEEK_LINE = re.compile(
    r"^\s*(?:WEEK|SEMANA)\s+(\d{1,2})\s*\|\s*(?:SOURCE|FUENTE)\s+(\d{1,3})"  # english-guard: allow
    r"\s*\|\s*(?:(?:GOAL|OBJECTIVE)\s+(\d{1,3})\s*\|\s*)?"  # english-guard: allow
    r"(?:(?:AFTER|TRAS)\s*([\d,\s]*|-)\s*\|\s*)?(.+?)\s*$",  # english-guard: allow
    re.IGNORECASE | re.MULTILINE,
)
# A block: several weeks that go together, with the idea that makes them one
# thing. `1-6` is the range of weeks it covers.
BLOCK_LINE = re.compile(
    r"^\s*(?:BLOCK|BLOQUE)\s+(\d{1,2})\s*\|\s*([^|]+?)\s*\|\s*"  # english-guard: allow
    r"(\d{1,2})\s*[-\u2013\u2014]\s*(\d{1,2})\s*(?:\|\s*(.+?))?\s*$",
    re.IGNORECASE | re.MULTILINE,
)
# How much text from each source goes into the catalogue. Enough to tell what
# the video is about without overflowing the context.
EXCERPT = 260


def notebook_sources(notebook_id: str) -> list[dict]:
    out, offset = [], 0
    while True:
        page = get(f"/api/sources?notebook_id={notebook_id}&limit=100&offset={offset}")
        items = page if isinstance(page, list) else page.get("sources", [])
        if not items:
            break
        out += items
        offset += len(items)
        if len(items) < 100:
            break
    return [get(f"/api/sources/{s['id']}") for s in out]


def descriptor(source: dict) -> str:
    """Title plus how the video opens: just enough to tell what it is about."""
    text = re.sub(r"\s+", " ", (source.get("full_text") or ""))
    text = re.sub(r"^Video: \S+\s*", "", text)
    text = re.sub(r"\[\d{1,2}:\d{2}(?::\d{2})?\]\s*", "", text)
    return f"{source_fit.source_title(source)}. {text[:EXCERPT]}"


def shortlist(sources: list[dict], subject: str, want: int) -> list[dict]:
    """The sources closest to the subject, by meaning."""
    descriptors = [descriptor(s) for s in sources]
    vectors = embed(descriptors)
    query = embed([subject])[0]
    ranked = sorted(
        ((cosine(query, v), i) for i, v in enumerate(vectors)), reverse=True
    )
    return [sources[i] for _, i in ranked[:want]]


def sequencer_input(profile: dict, subject: str, weeks: int,
                    candidates: list[dict], brief: dict | None = None,
                    supported: list[dict] | None = None) -> str:
    """What the sequencer sends: the profile with the unit's length, the depth
    for the child's age and the learning brief when there is one, then the
    numbered catalogue of the shortlisted sources.

    A function of its own so a comparison between models sends exactly this.
    """
    catalogue = "\n".join(
        f"{i}. {descriptor(s)}" for i, s in enumerate(candidates, 1)
    )
    context = planning_context(profile, brief)
    goals = source_fit.sequencer_block(supported or [])
    goal_block = (
        "---\nOBJECTIVES VERIFIED AGAINST THE FAMILY'S MATERIAL\n\n"
        "Use only these goals and their attached source numbers. Copy each goal "
        "verbatim and reference its goal number in the week line.\n\n"
        f"{goals}\n\n"
        if supported is not None
        else ""
    )
    return (
        f"{profile_block(profile, subject, weeks)}\n\n"
        + (f"{context}\n\n" if context else "")
        + goal_block
        + f"---\nCATALOGUE OF AVAILABLE SOURCES\n\n{catalogue}"
    )


def parse_blocks(output: str, weeks: int) -> tuple[list[dict], list[str]]:
    """The units a course is divided into, validated the same way the weeks are.

    A block whose range does not fit inside the course is dropped rather than
    clamped: a model that wrote weeks 1-40 of a 30-week course did not mean 1-30,
    it misread the brief, and quietly repairing it hides that.
    """
    blocks: list[dict] = []
    warnings: list[str] = []
    seen: set[int] = set()
    for match in BLOCK_LINE.finditer(output):
        position, title = int(match.group(1)), match.group(2).strip(" .*")
        first, last = int(match.group(3)), int(match.group(4))
        if position in seen:
            warnings.append(f"block {position} repeated, keeping the first")
            continue
        if not title:
            warnings.append(f"block {position} has no title, discarded")
            continue
        if not 1 <= first <= last <= weeks:
            warnings.append(
                f"block {position} covers weeks {first}-{last}, which is not "
                f"inside 1-{weeks}, discarded"
            )
            continue
        seen.add(position)
        blocks.append({
            "position": position,
            "title": title[:120],
            "idea": (match.group(5) or "").strip(" .*")[:400] or None,
            "first": first,
            "last": last,
        })
    blocks.sort(key=lambda b: b["position"])

    # Overlapping blocks would put a week in two units at once, and the week can
    # only hold one. Reported and dropped rather than silently letting the last
    # one win, which is what assigning by range would do.
    kept: list[dict] = []
    covered: set[int] = set()
    for block in blocks:
        span = set(range(block["first"], block["last"] + 1))
        clash = span & covered
        if clash:
            warnings.append(
                f"block {block['position']} “{block['title']}” overlaps weeks "
                f"{sorted(clash)}, discarded"
            )
            continue
        covered |= span
        kept.append(block)
    return kept, warnings


def block_of(week: int, blocks: list[dict]) -> int | None:
    """The position of the block that covers this week, if one does."""
    for block in blocks:
        if block["first"] <= week <= block["last"]:
            return block["position"]
    return None


def parse_plan(output: str, candidates: list[dict], weeks: int,
               blocks: list[dict] | None = None,
               supported: list[dict] | None = None) -> tuple[list[dict], list[str]]:
    """Turns the model's output into validated weeks.

    Everything is checked: that the source and verified-goal numbers exist,
    that their relationship matches the fit report, that the week is in range
    and that it is not repeated. Whatever does not pass is reported.
    """
    plan: list[dict] = []
    warnings: list[str] = []
    seen: set[int] = set()
    goals = {int(item["id"]): item for item in supported or []}
    for match in WEEK_LINE.finditer(output):
        week, index = int(match.group(1)), int(match.group(2))
        goal_number = int(match.group(3)) if match.group(3) else None
        after, objective = match.group(4), match.group(5)
        if not 1 <= week <= weeks:
            warnings.append(f"week {week} out of range (1-{weeks}), discarded")
            continue
        if week in seen:
            warnings.append(f"week {week} repeated, keeping the first")
            continue
        if not 1 <= index <= len(candidates):
            warnings.append(
                f"week {week}: source {index} does not exist in the catalogue "
                f"(1-{len(candidates)}), discarded"
            )
            continue
        fit = None
        if supported is not None:
            fit = goals.get(goal_number or -1)
            if fit is None:
                warnings.append(
                    f"week {week}: goal {goal_number or 'missing'} was not verified, discarded"
                )
                continue
            if int(fit["source_index"]) != index:
                warnings.append(
                    f"week {week}: source {index} does not support goal {goal_number}, discarded"
                )
                continue
            if " ".join(objective.strip(" .* ").split()).casefold() != (
                " ".join(str(fit["objective"]).split()).casefold()
            ):
                warnings.append(
                    f"week {week}: objective differs from verified goal {goal_number}, discarded"
                )
                continue
        seen.add(week)
        builds_on, complaint = depends(week, after)
        warnings += complaint
        plan.append({
            "week": week,
            "source": candidates[index - 1],
            "objective": fit["objective"] if fit else objective.strip(" .*"),
            "builds_on": builds_on,
            "block": block_of(week, blocks or []),
            "source_fit": fit,
        })
    return sorted(plan, key=lambda w: w["week"]), warnings


def depends(week: int, after: str | None) -> tuple[list[int], list[str]]:
    """Which earlier weeks this one builds on.

    Only earlier ones. A week that declares it builds on a later one is not a
    progression, it is a cycle, and following it would make the "you have not
    prepared week 3" warning point forwards for ever.
    """
    if not after or after.strip() in {"", "-"}:
        return [], []
    out: list[int] = []
    warnings: list[str] = []
    for piece in after.replace(" ", "").split(","):
        if not piece.isdigit():
            continue
        earlier = int(piece)
        if earlier >= week:
            warnings.append(
                f"week {week} says it builds on week {earlier}, which does not "
                f"come before it; ignored"
            )
            continue
        if earlier not in out:
            out.append(earlier)
    return sorted(out), warnings


def what_the_plan_says(plan: list[dict], blocks: list[dict], weeks: int) -> list[str]:
    """What came back that is not wrong, but is not worth much either.

    Both of these are legal plans that parse cleanly and store fine, and both are
    the model handing back the shape of the answer without the substance. Saying
    so is cheap; noticing it by reading eight rows of a table is not, and the
    person reading is the one deciding whether to re-sequence.

    Not warnings about the sequencer having failed — observations about what it
    produced. Kept apart from the discards for that reason.
    """
    notes: list[str] = []

    if weeks >= 6 and len(blocks) <= 1:
        notes.append(
            "the whole course came back as a single unit, which is the flat list "
            "with a title on it; re-sequencing usually splits it"
        )

    declared = [w for w in plan if w.get("builds_on")]
    chain = [w for w in declared if w["builds_on"] == [w["week"] - 1]]
    if len(declared) >= 4 and len(chain) == len(declared):
        notes.append(
            "every week declares it builds on the one before it, which says no "
            "more than the order already did"
        )
    return notes


def escape(value: str) -> str:
    return (
        value.replace("\\", "\\\\")
        .replace('"', '\\"')
        .replace("\r", "\\r")
        .replace("\n", "\\n")
    )


def update_fit_report(
    unit_id: str,
    gaps: list[str],
    reading: list[str],
    fit_report: list[dict] | None = None,
) -> None:
    """Keep the most recent check visible, including when it yields no plan."""
    unit_id = record_id(unit_id)
    gap_values = ", ".join(f'"{escape(item[:600])}"' for item in gaps)
    reading_values = ", ".join(f'"{escape(item[:400])}"' for item in reading)
    report_values = []
    for item in fit_report or []:
        fields = {
            "id": str(int(item["id"])),
            "objective": f'"{escape(str(item["objective"])[:300])}"',
            "status": f'"{escape(str(item["status"]))}"',
            "source_id": (
                f'"{escape(str(item["source_id"]))}"' if item.get("source_id") else "NONE"
            ),
            "source_title": (
                f'"{escape(str(item["source_title"])[:160])}"'
                if item.get("source_title") else "NONE"
            ),
            "mark": f'"{escape(str(item["mark"])[:160])}"' if item.get("mark") else "NONE",
            "quote": f'"{escape(str(item["quote"])[:240])}"' if item.get("quote") else "NONE",
            "explanation": f'"{escape(str(item["explanation"])[:500])}"',
            "reading_level": f'"{escape(str(item.get("reading_level") or "unknown"))}"',
            "reading_explanation": (
                f'"{escape(str(item.get("reading_explanation") or "")[:300])}"'
            ),
        }
        report_values.append(
            "{" + ", ".join(f"{key}: {value}" for key, value in fields.items()) + "}"
        )
    fit_values = ", ".join(report_values)
    sql(
        f"UPDATE {unit_id} SET source_fit_gaps = [{gap_values}], "
        f"source_fit_report = [{fit_values}], source_fit_reading = [{reading_values}], "
        "source_fit_checked_at = time::now();"
    )


def store(unit_id: str, plan: list[dict], rationale: str,
          blocks: list[dict] | None = None,
          source_gaps: list[str] | None = None,
          source_reading: list[str] | None = None,
          fit_report: list[dict] | None = None) -> None:
    """Replace the plan while preserving review state for unchanged weeks."""
    unit_id = record_id(unit_id)
    previous = rows(f"SELECT * FROM curriculum_week WHERE unit = {unit_id};")
    old_by_week = {int(row["week"]): row for row in previous}
    new_by_week = {int(item["week"]): item for item in plan}

    # Delete review schedules only for weeks removed from the new plan. Existing
    # week records stay in place so sessions and unchanged review schedules keep
    # pointing at the same record.
    for number, old in old_by_week.items():
        if number not in new_by_week:
            old_id = record_id(str(old["id"]))
            sql(f"DELETE spaced_review WHERE week = {old_id};")
            sql(f"DELETE {old_id};")
        else:
            old_id = record_id(str(old["id"]))
            sql(f"UPDATE {old_id} SET block = NONE;")
    sql(f"DELETE curriculum_block WHERE unit = {unit_id};")

    saved: dict[int, str] = {}
    for block in blocks or []:
        idea = (
            f'idea = "{escape(block["idea"])}", ' if block.get("idea") else ""
        )
        created = rows(
            f"CREATE curriculum_block SET unit = {unit_id}, "
            f"position = {block['position']}, "
            f'title = "{escape(block["title"])}", {idea}'
            f"created = time::now();"
        )
        if created:
            saved[block["position"]] = str(created[0]["id"])

    for week in plan:
        position = week.get("block")
        block_id = saved.get(position) if position is not None else None
        source = record_id(str(week["source"]["id"]))
        fit = week["source_fit"]
        old = old_by_week.get(int(week["week"]))
        unchanged = bool(
            old
            and str(old.get("source")) == source
            and old.get("objective") == week["objective"]
        )
        if old and not unchanged:
            sql(f"DELETE spaced_review WHERE week = {record_id(str(old['id']))};")

        assignments = [
            f"source = {source}",
            f'objective = "{escape(week["objective"])}"',
            f'rationale = "{escape(rationale[:400])}"',
            f"approved = {'true' if unchanged and old.get('approved') else 'false'}",
            f"source_fit_status = \"supported\"",
            f'source_fit_mark = "{escape(fit["mark"])}"',
            f'source_fit_quote = "{escape(fit["quote"])}"',
            f'source_fit_explanation = "{escape(fit["explanation"][:500])}"',
            f'source_reading_level = "{escape(fit.get("reading_level", "unknown"))}"',
            f'source_reading_explanation = "{escape(fit.get("reading_explanation", "")[:300])}"',
            f"block = {block_id}" if block_id else "block = NONE",
            f"builds_on = {week['builds_on']}" if week.get("builds_on") else "builds_on = []",
        ]
        note_fields = (
            "guide_note", "story_note", "quiz_note", "narration_note",
            "debate_note", "activity_note",
        )
        if old and not unchanged:
            assignments.extend(f"{name} = NONE" for name in note_fields)
        values = ", ".join(assignments)
        if old:
            sql(f"UPDATE {record_id(str(old['id']))} SET {values}, updated = time::now();")
        else:
            sql(
                f"CREATE curriculum_week SET unit = {unit_id}, week = {week['week']}, "
                f"{values}, created = time::now();"
            )

    update_fit_report(unit_id, source_gaps or [], source_reading or [], fit_report)


def render(unit: dict, profile: dict, plan: list[dict], rationale: str,
           warnings: list[str], blocks: list[dict] | None = None,
           remarks: list[str] | None = None,
           brief: dict | None = None,
           source_gaps: list[str] | None = None,
           source_reading: list[str] | None = None) -> str:
    lines = [
        f"# Syllabus: {unit['subject']}",
        "",
        f"**{unit['weeks']} weeks · student aged {profile['age']}**",
        "",
    ]
    # The brief the plan was shaped to, so the reviewer can check the weeks
    # against it without opening another screen.
    agreed = ((brief or {}).get("brief") or (brief or {}).get("goal") or "").strip()
    if agreed:
        lines += ["## Learning brief", ""]
        lines += [f"> {line}" if line.strip() else ">" for line in agreed.splitlines()]
        lines += [""]
    lines += [rationale.strip(), ""]

    def table(weeks: list[dict]) -> list[str]:
        out = [
            "| Week | Builds on | Objective | Source and provenance | Local support |",
            "|---|---|---|---|---|",
        ]
        for week in weeks:
            objective = week["objective"].replace("|", "/")
            details = source_fit.provenance(week["source"])
            title = source_fit.source_title(week["source"])[:80].replace("|", "/")
            provenance = "; ".join(
                f"{label}: {details[key]}"
                for key, label in (("author", "Author"), ("publisher", "Publisher"), ("date", "Date"))
            )
            citation = week.get("source_fit")
            evidence = (
                f"{citation['mark']} “{citation['quote']}”".replace("|", "/")
                if citation else "—"
            )
            after = ", ".join(str(n) for n in week.get("builds_on") or []) or "—"
            out.append(
                f"| {week['week']} | {after} | {objective} | {title}<br>{provenance} | {evidence} |"
            )
        return out

    if blocks:
        for block in blocks:
            inside = [w for w in plan if w.get("block") == block["position"]]
            if not inside:
                continue
            lines += [
                f"## {block['position']}. {block['title']} "
                f"(weeks {block['first']}–{block['last']})",
                "",
            ]
            if block.get("idea"):
                lines += [f"*{block['idea']}*", ""]
            lines += table(inside) + [""]
        # A week no block claimed still has to be reviewable: dropping it from
        # the note would hide it from the person the note exists for.
        loose = [w for w in plan if not w.get("block")]
        if loose:
            lines += ["## Weeks outside any unit", ""] + table(loose) + [""]
    else:
        lines += table(plan)
    if source_gaps:
        lines += ["", "## Objectives left out", ""]
        lines += [f"- {item}" for item in source_gaps]
    if source_reading:
        lines += [
            "",
            "## Reading fit (an advisory signal from selected passages)",
            "",
        ]
        lines += [f"- {item}" for item in source_reading]
    lines += [
        "",
        "---",
        "",
        "Review this plan before generating the guides. No week generates a guide "
        "until you approve it:",
        "",
        "```bash",
        "uv run python e-schooling/tools/sequence_curriculum.py \\",
        f"    --unit {unit['id']} --approve all",
        "```",
    ]
    if warnings:
        lines += ["", "## Sequencer warnings", ""]
        lines += [f"- {w}" for w in warnings]
    if remarks:
        lines += ["", "## Worth a second look", ""]
        lines += [f"- {r}" for r in remarks]
    return "\n".join(lines)


def approve(unit: str, weeks: str | list[int] | None = None) -> list[int] | str:
    """Document 03's review gate. Without this nothing is generated.

    `weeks` can be "all", a list of numbers, or None (equivalent to all).
    """
    if weeks is None or (isinstance(weeks, str) and weeks.strip().lower() == "all"):
        sql(f"UPDATE curriculum_week SET approved = true WHERE unit = {unit};")
        return "all"
    numbers = (
        [int(w) for w in weeks.split(",")] if isinstance(weeks, str) else list(weeks)
    )
    for w in numbers:
        sql(
            "UPDATE curriculum_week SET approved = true "
            f"WHERE unit = {unit} AND week = {w};"
        )
    return numbers


def sequence(
    unit_id: str,
    how_many_candidates: int | None = None,
    dry_run: bool = False,
    report: Reporter | None = None,
) -> dict:
    """Proposes the syllabus. It approves nothing: a person decides that."""
    say = report or print_progress

    unit = fetch_one(f"SELECT * FROM {unit_id};")
    profile = fetch_one(f"SELECT * FROM {unit['student_profile']};")

    sources = notebook_sources(str(unit["notebook"]))
    if not sources:
        raise SystemExit("this unit's notebook has no sources")
    want = min(how_many_candidates or unit["weeks"] * 3, len(sources))
    say(
        f"{len(sources)} sources in the notebook; {want} candidates ranked by affinity",
        0, 4,
    )

    # The brief is optional: a unit without one plans as before, plus the
    # depth line for the child's age.
    brief = brief_of(unit_id)
    if brief:
        say("  checking the learning brief against the family's material", 1, 4)
    candidates = shortlist(sources, focus_of(unit["subject"], brief), want)
    fit_sources = candidates[:source_fit.MAX_CANDIDATE_SOURCES]
    passages = source_fit.retrieve_passages(
        fit_sources, focus_of(unit["subject"], brief)
    )
    transformations = get("/api/transformations")
    if passages:
        fit_transformation = next(
            (t for t in transformations if t["name"] == "Source fit"), None
        )
        if not fit_transformation:
            raise SystemExit(
                "the Source fit transformation is not registered. "
                "Run transformations.py to sync the prompts"
            )
        fit_text = source_fit.transformation_input(
            unit["subject"], profile.get("age"), brief, fit_sources, passages,
            int(unit["weeks"]),
        )
        say("  checking objectives against retrieved source passages", 1, 4)
        fit_output = execute(fit_transformation["id"], fit_text, report=say)
        if not fit_output:
            raise SystemExit("the Source fit transformation returned nothing")
        fit_report = source_fit.parse_report(
            fit_output,
            fit_sources,
            passages,
            max_objectives=int(unit["weeks"]),
            age=profile.get("age"),
        )
    else:
        fit_report = {
            "objectives": [],
            "reading_signals": [
                f"Source {source_fit.source_title(source)[:100]}: "
                f"unknown for age {profile.get('age') or 'unknown'} — no locatable passage was found."
                for source in fit_sources
            ],
            "warnings": [],
        }

    supported = source_fit.supported_objectives(fit_report)
    source_gaps = source_fit.gaps(fit_report)
    if not fit_report["objectives"] and not passages:
        target = ((brief or {}).get("goal") or unit["subject"]).strip()
        source_gaps = [
            f"{target} — unsupported: no locatable passage was found in the candidate material."
        ]
    elif not fit_report["objectives"]:
        source_gaps = [
            "No objectives came back with a verifiable source citation. Add relevant material or adjust the learning goal."
        ]
    source_reading = fit_report["reading_signals"]
    for warning in fit_report["warnings"]:
        say(f"  source fit warning: {warning}", 2, 4)

    if not dry_run:
        update_fit_report(
            unit_id, source_gaps, source_reading, fit_report["objectives"]
        )
    if not supported:
        message = "No objective has enough source support to sequence."
        say(f"  {message} Add relevant material or adjust the learning goal.", 2, 4)
        if dry_run:
            say("\n" + "\n".join(source_gaps + source_reading))
        return {
            "weeks": 0,
            "units": 0,
            "warnings": fit_report["warnings"],
            "gaps": source_gaps,
            "note_of": None,
        }

    text = sequencer_input(
        profile, unit["subject"], unit["weeks"], candidates, brief, supported
    )
    transformation = next(
        (t for t in transformations if t["name"] == "Curriculum sequencer"), None
    )
    if not transformation:
        raise SystemExit("the Curriculum sequencer transformation is not registered")
    say(f"sequencing the verified objectives for “{unit['subject']}”...", 2, 4)
    started = time.time()
    output = execute(transformation["id"], text, report=say)
    if not output:
        raise SystemExit("the sequencer returned nothing")

    blocks, warnings = parse_blocks(output, unit["weeks"])
    plan, week_warnings = parse_plan(
        output, candidates, unit["weeks"], blocks, supported=supported
    )
    warnings += week_warnings
    # The arc of the unit: whatever the model wrote before the first structured
    # line, whichever kind of line that turned out to be.
    first = min(
        (m.start() for m in (BLOCK_LINE.search(output), WEEK_LINE.search(output)) if m),
        default=len(output),
    )
    rationale = output[:first].strip()[:600]
    say(
        f"  {time.time() - started:.0f}s | weeks planned: {len(plan)} of "
        f"{unit['weeks']} | units: {len(blocks)}",
        3, 4,
    )
    # A course with no blocks is the plain list of weeks it was yesterday, which
    # still works. Said out loud all the same: the difference is the whole point
    # of this pass, and finding out by looking at the note is worse.
    if not blocks:
        say("  no units read: the plan stays a flat list of weeks", 3, 4)
    for w in warnings:
        say(f"  warning: {w}", 3, 4)
    remarks = what_the_plan_says(plan, blocks, unit["weeks"])
    for r in remarks:
        say(f"  note: {r}", 3, 4)
    if not plan:
        say("\nmodel output, for diagnosis:")
        say(output[:600])
        raise SystemExit("the sequencer produced no usable week")

    note = render(
        unit, profile, plan, rationale, warnings, blocks, remarks, brief,
        source_gaps, source_reading,
    )
    if dry_run:
        say("\n" + note)
        return {"weeks": len(plan), "units": len(blocks), "warnings": warnings,
                "note_of": None}

    store(
        unit_id, plan, rationale, blocks, source_gaps, source_reading,
        fit_report["objectives"],
    )
    note_id = save_note(
        str(unit["notebook"]), f"Syllabus — {unit['subject']} ({unit['weeks']} weeks)", note
    )
    say(f"  plan saved and review note: {note_id}", 4, 4)
    say("  no guide is generated until you approve the plan")
    return {
        "weeks": len(plan),
        "units": len(blocks),
        "warnings": warnings + fit_report["warnings"],
        "gaps": source_gaps,
        "note_of": note_id,
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--unit", required=True)
    ap.add_argument("--candidates", type=int, help="sources to consider; 3x weeks by default")
    ap.add_argument("--approve", help="'all' or a list of weeks: 1,2,5")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    if args.approve:
        result = approve(args.unit, args.approve)
        print("every week approved" if result == "all"
              else f"weeks approved: {result}")
        return 0

    sequence(args.unit, how_many_candidates=args.candidates, dry_run=args.dry_run)
    return 0


if __name__ == "__main__":
    sys.exit(main())
