"""The product's vocabulary, over the data that already exists.

This is the BFF from phase B. It invents no data: it reads the same rows the
database already holds — the curriculum units, their weeks, the notes with the
guides, the stories and the quizzes — and hands them back in the product's words
instead of the inherited project's.

| Open Notebook | eSchooling |
|---|---|
| notebook      | subject |
| source        | material |
| note (insight)| guide · story · quiz |

It also does two jobs here, once, that every client would otherwise repeat:

1. **Resolving the citations.** `anchor_citations.py` leaves the quote as text —
   a blockquote line with its timestamp — because that reads well in any
   Markdown viewer. But making it *clickable* means turning `[12:34]` into a
   link to second 754 of the origin, and that needs to know the source, which is
   the server's business.

2. **Cutting the guide into blocks.** The frontend never receives Markdown it
   has to interpret — that would force a renderer and open the door to injecting
   HTML from text a model wrote — but a list of already classified blocks.

What this module does NOT do yet is write: phase B is read-only. The actions
(adding material, sequencing, approving, generating) are phase C.
"""

from __future__ import annotations

import os
import re
import secrets
import sys
from datetime import date
from pathlib import Path

from fastapi import HTTPException

sys.path.insert(0, str(Path(__file__).parent))
import ask as _ask  # noqa: E402
import check_material  # noqa: E402
import flashcards  # noqa: E402
import formats as _formats  # noqa: E402
import planning  # noqa: E402
import schedule as _schedule  # noqa: E402
import sessions as _sessions  # noqa: E402
import spaced_recall as _spaced_recall  # noqa: E402
import tasks  # noqa: E402

sys.path.insert(0, str(Path(__file__).parent.parent / "tools"))
import generate_activity  # noqa: E402
import generate_child_material  # noqa: E402
import generate_debate  # noqa: E402
import generate_family_lesson  # noqa: E402
import generate_timeline  # noqa: E402
import generate_week_guides  # noqa: E402
import ingest_documents  # noqa: E402
import ingest_folder  # noqa: E402
import ingest_web  # noqa: E402
import ingest_youtube  # noqa: E402
import learning_brief  # noqa: E402
import marks as _marks  # noqa: E402
import onclient  # noqa: E402
import portfolio  # noqa: E402
import read_aloud  # noqa: E402
import recommend_subjects  # noqa: E402
import sequence_curriculum  # noqa: E402
import session_sheet  # noqa: E402
import settings  # noqa: E402
import source_fit as _source_fit  # noqa: E402
import syllabus_map  # noqa: E402
import timeline as _timeline  # noqa: E402
from migrate import record_id, rows, sql  # noqa: E402


def validated(identifier: str) -> str:
    """A RecordID that arrived in the URL, checked before it is interpolated.

    Identifiers are not quoted in SurrealQL, so escaping quotes protects against
    nothing: without this, a `curriculum_unit:x; DELETE curriculum_week;` in the
    path would run in full.
    """
    try:
        return record_id(identifier)
    except ValueError:
        raise HTTPException(400, "invalid identifier") from None

def child_link(token: str) -> str:
    """The address a child opens, built from `ESCHOOLING_PUBLIC_URL`.

    Served by this same service under `/learn/`, which the edge routes here. The
    host changes on deployment, so it is never written by hand; and it is read
    from `settings` when the link is built, not copied into a constant of its
    own, which is how this file used to hold a second default for the same
    address.
    """
    return f"{settings.PUBLIC_URL}/learn/{token}"


#: The bytes of the token a child gets in with. In one place and not in the two
#: where it used to be generated, because whoever checks it needs the number too
#: — and a check with its own copy of the number is a check that rejects the
#: good tokens the day somebody changes one of the two.
#:
#: 24 bytes are 32 characters of URL-safe base64.
TOKEN_BYTES = 24


def escaped(value: str) -> str:
    """Escapes a string literal. NOT for identifiers."""
    return str(value).replace("\\", "\\\\").replace('"', '\\"')


# ------------------------------------------------------------------- family


def guardian_of(account: dict) -> str:
    """The adult this account's data belongs to.

    Every account has its own, and one is created if it has none. It used to
    adopt whichever single adult was in the database, as a bridge while there was
    only one family. It took setting it up to see it: registering a second
    account left it linked to the first one's adult, and it saw their children by
    name and age. It was not only reading them — it took them over.
    """
    linked = account.get("guardian")
    if linked:
        return str(linked)

    # The name comes from the email until the family sets their own. It is a
    # first name for the interface, not data that travels anywhere.
    nickname = str(account.get("email") or "family").split("@")[0][:60]
    created_row = rows(f'CREATE guardian SET name = "{escaped(nickname)}";')[0]
    rows(f"UPDATE {account['id']} SET guardian = {created_row['id']};")
    return str(created_row["id"])


def students_of(guardian: str) -> list[dict]:
    return rows(f"SELECT * FROM student_profile WHERE guardian = {guardian} ORDER BY age;")


def public_student(student: dict, with_counts: bool = False) -> dict:
    """The profile as the family sees it.

    The name does appear: it is their child and it is their data. What never
    leaves here towards a model is a different matter, settled where it belongs,
    in `profile_block()`.
    """
    counts = {}
    if with_counts:
        units = units_of(str(student["id"]))
        counts = {
            "subjects": len(units),
            "materials": sum(how_many_sources(str(u["notebook"])) for u in units),
        }
    return {
        **counts,
        "id": str(student["id"]),
        "name": student.get("name"),
        "age": student.get("age"),
        "description": student.get("description"),
        "language": student.get("language"),
        "assessment": student.get("assessment") or "quiz",
        "interests": student.get("interests") or [],
        "has_access": bool(student.get("access_token")),
        "link": (
            child_link(student["access_token"])
            if student.get("access_token")
            else None
        ),
    }


# --------------------------------------------------------------- subjects


def units_of(student_id: str) -> list[dict]:
    return rows(
        "SELECT *, notebook.name AS notebook_name FROM curriculum_unit "
        f"WHERE student_profile = {student_id};"
    )


def weeks_of(unit_id: str) -> list[dict]:
    return rows(
        f"SELECT * FROM curriculum_week WHERE unit = {unit_id} ORDER BY week;"
    )


# The inherited endpoint caps at 100 per page and answers 422 if asked for more.
PAGE_SIZE = 100


def how_many_sources(notebook_id: str) -> int:
    """How many sources a subject's notebook has.

    The inherited API is asked instead of the database because the relation
    between notebook and source is its own, and reproducing how it stores that
    here would tie us to an internal detail that can change without notice.

    It pages because a real notebook goes past the cap: the one in this house has
    96, from a channel of 96 videos, so the next one already overflows.
    """
    total, offset = 0, 0
    while True:
        listing = onclient.get(
            f"/api/sources?notebook_id={notebook_id}&limit={PAGE_SIZE}&offset={offset}"
        )
        sources = listing if isinstance(listing, list) else listing.get("sources", [])
        total += len(sources)
        if len(sources) < PAGE_SIZE:
            return total
        offset += len(sources)


def unit_summary(unit: dict, student: dict, breaks: list[_schedule.Break]) -> dict:
    weeks = weeks_of(str(unit["id"]))
    # Asked of what this child is actually given: one on narration has no
    # quiz and never will, and the fixed pair this used to ask for would
    # have read their whole course as unprepared.
    assessment = student.get("assessment")
    ready = [s for s in weeks if _formats.ready(s, assessment)]
    pending = [s for s in weeks if not s.get("approved")]
    # Prepared and taught are different numbers, and the screen that shows only
    # the first one is the reason this exists.
    taught = _sessions.for_unit(str(unit["id"]))
    # Who it shares the material with. Worth saying: it changes what adding a
    # video means (the sibling gets it too) and what deleting means.
    siblings = [
        u for u in rows(
            f"SELECT id, subject, student_profile.name AS student FROM curriculum_unit "
            f"WHERE notebook = {record_id(str(unit['notebook']))};"
        )
        if str(u["id"]) != str(unit["id"])
    ]
    return {
        "id": str(unit["id"]),
        "name": unit.get("subject") or unit.get("notebook_name") or "Untitled",
        "student": {"id": str(student["id"]), "name": student.get("name")},
        "shared_with": [
            {"id": str(u["id"]), "name": u.get("subject"), "student": u.get("student")}
            for u in siblings
        ],
        "weeks": len(weeks),
        # `weeks` is how many exist; `weeks_planned` is how many were asked for
        # when sequencing. Both are returned because they do not always match.
        "weeks_planned": int(unit.get("weeks") or 0) or None,
        "materials": how_many_sources(str(unit["notebook"])),
        # The watched folder, so the screen can say what is being looked at and
        # when it was last looked at. `folder_scanned` is the useful half:
        # “nothing came in” and “nobody looked” are different, and only one of
        # them is a reason to go and check the folder by hand.
        "folder": unit.get("folder") or None,
        "watching": bool(unit.get("watch_folder")),
        "folder_scanned": str(unit["folder_scanned"]) if unit.get("folder_scanned") else None,
        "approved_count": sum(1 for s in weeks if s.get("approved")),
        "with_guide": sum(1 for s in weeks if s.get("guide_note")),
        "ready": len(ready),
        "taught": len(taught),
        "first_pending": (
            {"number": pending[0]["week"], "objective": pending[0].get("objective")}
            if pending
            else None
        ),
        # When this one is worked, which week is next, and where the pace lands.
        # Never a date a week was "supposed" to happen on: see `schedule.py`.
        "schedule": planning.outlook(unit, weeks, taught, breaks, assessment),
        "source_fit_gaps": unit.get("source_fit_gaps") or [],
        "source_fit_report": unit.get("source_fit_report") or [],
        "source_fit_reading": unit.get("source_fit_reading") or [],
        "source_fit_checked_at": (
            str(unit["source_fit_checked_at"])
            if unit.get("source_fit_checked_at") else None
        ),
    }


# --------------------------------------------------------------- citations

# What `anchor_citations.py` writes. Two shapes, and the second matters as much
# as the first: it is the one warning that the model made something up.
# The mark's shape comes from `marks.py` rather than being written out again
# here. It was written out again here, and that is exactly how a pattern goes
# stale: a vocabulary that lives in two places drifts in one of them, silently,
# and the citations simply stop being recognised.
CITATION = re.compile(
    r'^>\s*"(?P<text>.*)"\s*\[(?P<mark>' + _marks.BODY + r')\]'
    r"\s*_\((?:similarity|parecido) (?P<similarity>[\d.]+)\)_\s*$"  # english-guard: allow
)
UNSUPPORTED_LINE = re.compile(
    r"^>\s*\*\*\[(?:UNSUPPORTED|SIN RESPALDO)\s*[—-]\s*(?:similarity|parecido) "  # english-guard: allow
    r"(?P<similarity>[\d.]+)\]\*\*\s*(?P<text>.*)$"
)
# Both vocabularies are read; only one is written. Guides generated before the
# product turned English-native still carry the Spanish tags, and they have to
# keep rendering as what they are until they are regenerated.
RELIABILITY = re.compile(r"\[(VERIFIED|DISPUTED|VERIFICABLE|DISCUTIDO)([^\]]*)\]")  # english-guard: allow
LEVEL = {
    "verified": "verified",
    "verificable": "verified",  # english-guard: allow
    "disputed": "disputed",
    "discutido": "disputed",  # english-guard: allow
}
HEADING = re.compile(r"^(#{1,6})\s*(.+)$")
# A whole line in bold is a heading, even without hashes. Guides write half
# their sections that way — "**Assessment**" — and treating them as paragraphs
# leaves the guide with no structure: anyone reading it with a screen reader
# cannot jump from section to section.
BOLD_HEADING = re.compile(r"^\*\*([^*]+)\*\*:?$")
# A whole line in italics is the model commenting on what it just wrote, not
# content of the guide. It is marked as an aside so it reads as what it is, and
# the asterisks come off on the way, which would otherwise print.
ASIDE = re.compile(r"^[*_]\((.+)\)[*_]$|^\*([^*]+)\*$")
BULLET = re.compile(r"^\s*[-*]\s+(.+)$")
NUMBERED = re.compile(r"^\s*\d+[.)]\s+(.+)$")
# A Markdown table row. The activity record uses it, being tabular by nature:
# one row per session with its date, its objective and its source.
TABLE_ROW = re.compile(r"^\s*\|(.+)\|\s*$")
SEPARATOR = re.compile(r"^[\s|:-]+$")


def normalise(text: str) -> str:
    """Fixes the odd spaces the model puts in.

    It writes U+202F (narrow no-break space) between ordinary words — "the Epic
    of Gilgamesh" — and on screen everything runs together. It is swapped for the
    normal-width no-break space: it keeps the useful property (that "45 min" does
    not split at the end of a line) and it reads properly.
    """
    return (text or "").replace("\u202f", "\u00a0")


def seconds(mark: str) -> int:
    parts = [int(p) for p in mark.split(":")]
    while len(parts) < 3:
        parts.insert(0, 0)
    return parts[0] * 3600 + parts[1] * 60 + parts[2]


def origin_of(source_text: str, source_id: str | None = None) -> dict | None:
    """Where a source came from, and how to open it at a given point.

    A video knows its own address. A document is a file this service keeps, so
    the address is one of ours — which is also where the family check happens:
    the file is not on a public path.
    """
    where = _marks.origin(source_text)
    if not where:
        return None
    if where["kind"] in ("document", "book") and source_id:
        kept = rows(f"SELECT path FROM source_file WHERE source = {record_id(source_id)};")
        if kept:
            where["file_url"] = f"/api/material/{source_id}/file"
    return where


def blocks(text: str, origin: dict | None = None) -> list[dict]:
    """The guide in blocks: headings, paragraphs, bullets and resolved quotes.

    It is classified here instead of in the browser for two reasons. The first is
    that a model wrote the text, and turning it into HTML on the client would
    hand it a way to inject markup. The second is that a quote can only become a
    link if you know the source, and that is the server's.
    """
    out: list[dict] = []
    table: list[list[str]] = []

    def flush_table() -> None:
        """Flushes the accumulated table. The first row is the header."""
        nonlocal table
        if table:
            out.append({
                "kind": "table",
                "header": table[0],
                "rows": table[1:],
            })
            table = []

    for line in normalise(text).split("\n"):
        if not line.strip():
            flush_table()
            continue

        created_row = TABLE_ROW.match(line)
        if created_row:
            cells = [c.strip() for c in created_row.group(1).split("|")]
            # The dashed line separates header from body; it is not content.
            if not SEPARATOR.match(created_row.group(1)):
                table.append(cells)
            continue
        flush_table()

        quote = CITATION.match(line.strip())
        if quote:
            where = _marks.read(quote["mark"]) or {}
            out.append({
                "kind": "quote",
                "text": quote["text"],
                # The label is what the reader sees — "12:34" or "p. 47" — and
                # it is not always the raw mark.
                "mark": where.get("label", quote["mark"]),
                # What kind of place this is, so the browser can say “open at
                # the minute” over a video and not over a chapter. It reads the
                # mark rather than guessing from which fields came back full.
                "position": where.get("kind"),
                # And what kind of thing it came from, because a video and a
                # recording share the mark `[12:34]` and do not share a verb:
                # one is opened and the other is played.
                "source": (origin or {}).get("kind"),
                "seconds": where.get("seconds"),
                "page": where.get("page"),
                "similarity": float(quote["similarity"]),
                # The passage goes to the link because a web page opens at the
                # words rather than at the section: the browser searches for
                # them on arrival, so the quote *is* the address.
                "link": _marks.link(
                    quote["mark"],
                    origin,
                    (origin or {}).get("file_url"),
                    quote["text"],
                ),
            })
            continue

        warning = UNSUPPORTED_LINE.match(line.strip())
        if warning:
            out.append({
                "kind": "unsupported",
                "text": warning["text"].strip(),
                "similarity": float(warning["similarity"]),
            })
            continue

        # The reliability tag travels as a field, not inside the text: that way
        # the frontend can render it as a badge and not as a stray bracket.
        reliability_mark = RELIABILITY.search(line)
        reliability = None
        if reliability_mark:
            reliability = {
                "level": LEVEL[reliability_mark.group(1).lower()],
                "nuance": reliability_mark.group(2).strip(" :—-") or None,
            }
            line = RELIABILITY.sub("", line)

        clean = line.strip()
        if not clean.strip(" *#>-—_"):
            continue

        heading = HEADING.match(clean)
        if heading:
            out.append({
                "kind": "heading",
                "level": min(len(heading.group(1)), 4),
                "text": heading.group(2).strip(" *"),
            })
            continue

        aside_line = ASIDE.match(clean)
        if aside_line:
            out.append({
                "kind": "aside",
                "text": (aside_line.group(1) or aside_line.group(2) or "").strip(),
            })
            continue

        bold = BOLD_HEADING.match(clean)
        if bold:
            out.append({"kind": "heading", "level": 3, "text": bold.group(1).strip()})
            continue

        bullet = BULLET.match(clean) or NUMBERED.match(clean)
        if bullet:
            out.append({
                "kind": "bullet",
                "text": bullet.group(1).strip(),
                "reliability": reliability,
            })
            continue

        if clean.startswith(">"):
            out.append({"kind": "aside", "text": clean.lstrip("> ").strip()})
            continue

        out.append({
            "kind": "paragraph",
            "text": clean,
            "reliability": reliability,
        })
    flush_table()
    return out


def note_of(reference) -> dict | None:
    if not reference:
        return None
    records = rows(f"SELECT title, content, created FROM {reference};")
    if not records:
        return None
    return {
        "heading": records[0].get("title"),
        "content": records[0].get("content") or "",
        "created": str(records[0].get("created") or "")[:10],
    }


# ---------------------------------------------------------------- endpoints


def today(account: dict) -> dict:
    """What the family sits down to today, and what is waiting for the adult.

    Two different lists, kept apart on purpose. `on_today` is the child's
    morning: the subjects worked today, each with the first week nobody has
    taught. `pending` is the adult's queue: weeks waiting to be approved.

    The screen used to show only the second and call it "today", which is a
    to-do list wearing the wrong name.
    """
    guardian = guardian_of(account)
    breaks = planning.breaks_of(guardian)
    day = date.today()
    children, pending, on_today = [], [], []
    for student in students_of(guardian):
        subjects = []
        for unit in units_of(str(student["id"])):
            summary = unit_summary(unit, student, breaks)
            subjects.append(summary)
            if summary["first_pending"]:
                pending.append({
                    "subject": summary["name"],
                    "subject_id": summary["id"],
                    "student": student.get("name"),
                    **summary["first_pending"],
                })
            plan = summary["schedule"]
            if plan["on_today"] and plan["due"]:
                on_today.append({
                    "subject": summary["name"],
                    "subject_id": summary["id"],
                    "student": student.get("name"),
                    "student_id": str(student["id"]),
                    **plan["due"],
                })
        children.append({**public_student(student), "subjects": subjects})
    return {
        "children": children,
        "pending": pending,
        "on_today": on_today,
        # Named, so the screen can say “Christmas” instead of going blank on a
        # day the family deliberately took off.
        "resting": _schedule.resting(day, breaks),
        "date": str(day),
    }


def children(account: dict) -> list[dict]:
    guardian = guardian_of(account)
    # With counts: before deleting someone, the screen needs to say how many
    # subjects and how many materials go with them.
    return [public_student(a, with_counts=True) for a in students_of(guardian)]


def subjects(account: dict) -> list[dict]:
    guardian = guardian_of(account)
    breaks = planning.breaks_of(guardian)
    out = []
    for student in students_of(guardian):
        for unit in units_of(str(student["id"])):
            out.append(unit_summary(unit, student, breaks))
    return out


def subject(account: dict, unit_id: str) -> dict:
    unit_id = validated(unit_id)
    unit = _unit_of_the_account(account, unit_id)
    student = rows(f"SELECT * FROM {unit['student_profile']};")[0]
    detail = unit_summary(unit, student, planning.breaks_of(guardian_of(account)))

    every = weeks_of(unit_id)
    blocks = {
        str(b["id"]): b
        for b in rows(
            f"SELECT * FROM curriculum_block WHERE unit = {unit_id} ORDER BY position;"
        )
    }
    # Which weeks are already taught, so the syllabus can say what a week is
    # waiting on rather than only that it depends on something.
    done = set(_sessions.for_unit(unit_id))
    reviews = _spaced_recall.for_unit(unit_id)

    weeks = []
    for week in every:
        sources = rows(f"SELECT * FROM {week['source']};")
        source = sources[0] if sources else {}
        provenance = _source_fit.provenance(source)
        block = blocks.get(str(week.get("block") or ""))
        builds_on = [int(n) for n in (week.get("builds_on") or [])]
        weeks.append({
            "number": week["week"],
            "objective": week.get("objective"),
            "rationale": week.get("rationale"),
            "approved": bool(week.get("approved")),
            "unit": (
                {
                    "position": block["position"],
                    "title": block.get("title"),
                    "idea": block.get("idea"),
                }
                if block
                else None
            ),
            "builds_on": builds_on,
            # Named rather than left as a flag: "this needs weeks 2 and 3, and
            # neither has been taught" is something an adult can act on, and
            # a red mark is not. Nothing is blocked by it — the plan is a
            # suggestion the family may reorder.
            "waiting_on": [n for n in builds_on if n not in done],
            "review": reviews.get(int(week["week"])),
            "source_fit": (
                {
                    "status": week.get("source_fit_status"),
                    "mark": week.get("source_fit_mark"),
                    "quote": week.get("source_fit_quote"),
                    "explanation": week.get("source_fit_explanation"),
                }
                if week.get("source_fit_status") else None
            ),
            "material": {
                "heading": _source_fit.source_title(source),
                **provenance,
                "family_notes": _source_fit.is_family_notes(source),
                "reading_level": week.get("source_reading_level"),
                "reading_explanation": week.get("source_reading_explanation"),
                **(origin_of(source.get("full_text") or "", str(week["source"])) or {}),
            },
            "has": {
                "guide": bool(week.get("guide_note")),
                "story": bool(week.get("story_note")),
                "quiz": bool(week.get("quiz_note")),
                "narration": bool(week.get("narration_note")),
                "debate": bool(week.get("debate_note")),
                "activity": bool(week.get("activity_note")),
            },
        })
    return {
        **detail,
        "syllabus": weeks,
        "units": [
            {
                "position": b["position"],
                "title": b.get("title"),
                "idea": b.get("idea"),
            }
            for b in sorted(blocks.values(), key=lambda b: b["position"])
        ],
    }


def week(account: dict, unit_id: str, number: int) -> dict:
    unit_id = validated(unit_id)
    unit = _unit_of_the_account(account, unit_id)
    records = rows(
        f"SELECT * FROM curriculum_week WHERE unit = {unit_id} AND week = {number};"
    )
    if not records:
        raise HTTPException(404, "that week does not exist in this subject")
    week = records[0]

    sources = rows(f"SELECT * FROM {week['source']};")
    source = sources[0] if sources else {}
    provenance = _source_fit.provenance(source)
    origin = origin_of(source.get("full_text") or "", str(week["source"]))

    guide = note_of(week.get("guide_note"))
    story = note_of(week.get("story_note"))
    quiz = note_of(week.get("quiz_note"))
    narration = note_of(week.get("narration_note"))
    debate = note_of(week.get("debate_note"))
    activity = note_of(week.get("activity_note"))
    student = (
        rows(f"SELECT name, assessment FROM {unit['student_profile']};") or [{}]
    )[0]
    review_row = _spaced_recall.for_week(
        str(week["id"]), str(unit["student_profile"])
    )

    return {
        "subject": {
            "id": str(unit["id"]),
            "name": unit.get("subject") or unit.get("notebook_name"),
        },
        "student": {
            "id": str(unit["student_profile"]),
            "name": student.get("name"),
            # Named here rather than spread from the row: the frontend types it
            # as one of three values, and a profile written before the column
            # existed carries none. Same default as everywhere else.
            "assessment": student.get("assessment") or "quiz",
        },
        "number": week["week"],
        "objective": week.get("objective"),
        "rationale": week.get("rationale"),
        "approved": bool(week.get("approved")),
        "material": {
            "heading": _source_fit.source_title(source),
            **provenance,
            "family_notes": _source_fit.is_family_notes(source),
            "reading_level": week.get("source_reading_level"),
            "reading_explanation": week.get("source_reading_explanation"),
            **(origin or {}),
        },
        "source_fit": (
            {
                "status": week.get("source_fit_status"),
                "mark": week.get("source_fit_mark"),
                "quote": week.get("source_fit_quote"),
                "explanation": week.get("source_fit_explanation"),
            }
            if week.get("source_fit_status") else None
        ),
        "review": _spaced_recall.public(review_row) if review_row else None,
        "guide": {**guide, "blocks": blocks(guide["content"], origin)} if guide else None,
        "story": {**story, "blocks": blocks(story["content"])} if story else None,
        "quiz": {**quiz, "blocks": blocks(quiz["content"])} if quiz else None,
        "narration": (
            {**narration, "blocks": blocks(narration["content"])} if narration else None
        ),
        "debate": (
            {**debate, "blocks": blocks(debate["content"])} if debate else None
        ),
        "activity": (
            {**activity, "blocks": blocks(activity["content"])} if activity else None
        ),
        # What actually happened, which until now the product had no way of
        # knowing: it could say when the guide was written and nothing else.
        "sessions": _sessions.for_unit(unit_id).get(int(number), []),
    }


def records(account: dict, student_id: str) -> dict:
    student_id = validated(student_id)
    guardian = guardian_of(account)
    theirs = {str(a["id"]) for a in students_of(guardian)}
    if student_id not in theirs:
        raise HTTPException(404, "that child does not belong to this account")
    markdown = portfolio.build(student_id)
    return {"markdown": markdown, "blocks": blocks(markdown)}


def _unit_of_the_account(account: dict, unit_id: str) -> dict:
    """The unit, after checking it belongs to this family.

    Without this, anyone with a session could read another family's subject by
    changing the identifier in the URL. Today there is only one family, but the
    check is written now: adding it later is how checks get forgotten.
    """
    guardian = guardian_of(account)
    records = rows(
        "SELECT *, notebook.name AS notebook_name FROM curriculum_unit "
        f"WHERE id = {unit_id} AND student_profile.guardian = {guardian};"
    )
    if not records:
        raise HTTPException(404, "subject not found")
    return records[0]


# ------------------------------------------------------------------ writing
#
# Phase C. Everything below changes data, and three of these actions take
# minutes, so they are not settled inside the request: they are queued, and the
# identifier of a task the screen polls is returned instead.


def create_child(account: dict, data: dict) -> dict:
    guardian = guardian_of(account)
    fields = [
        f"guardian = {guardian}",
        f'name = "{escaped(data["name"])}"',
        f"age = {int(data['age'])}",
        f'language = "{escaped(data.get("language") or "en-US")}"',
        # How this child is asked to show what they understood. Refused rather
        # than defaulted if it is not one of the three: a typo here would decide
        # silently that a Charlotte Mason family gets multiple choice.
        f'assessment = "{escaped(data.get("assessment") or "quiz")}"',
    ]
    if data.get("description"):
        fields.append(f'description = "{escaped(data["description"])}"')
    if data.get("interests"):
        items = ", ".join(f'"{escaped(i)}"' for i in data["interests"])
        fields.append(f"interests = [{items}]")
    created_row = rows(f"CREATE student_profile SET {', '.join(fields)};")[0]
    # The link is created with the profile: a child without one cannot open
    # anything, and forcing a second step only gets it forgotten.
    token = secrets.token_urlsafe(TOKEN_BYTES)
    rows(f'UPDATE {created_row["id"]} SET access_token = "{token}";')
    return public_student(rows(f"SELECT * FROM {created_row['id']};")[0])


def create_subject(account: dict, data: dict) -> dict:
    """Notebook, unit and linked profile, in a single action.

    Separately they are an inherited `POST /api/notebooks` and a `CREATE
    curriculum_unit` of our own. To whoever uses it, it is one thing: "a new
    subject for this child", and that difference is half the reason the BFF
    exists.

    With `material_of`, the subject **shares another one's notebook** instead of
    creating its own. It is what document 09 asks for: two siblings of different
    ages want the same channel and the same books, each at their own level.
    Without it, giving that material to the second child means downloading it all
    over again — this very database already holds four videos duplicated by doing
    exactly that — and leaves two copies ageing separately.

    What is not shared is the syllabus: each unit has its own, sequenced against
    its child's profile. The material is the same; what is taught from it, and
    how, is not.
    """
    student_id = validated(data["student"])
    guardian = guardian_of(account)
    theirs = {str(a["id"]) for a in students_of(guardian)}
    if student_id not in theirs:
        raise HTTPException(404, "that child does not belong to this account")

    name = (data.get("name") or "").strip()
    weeks = int(data.get("weeks") or 8)
    if not name:
        raise HTTPException(400, "the subject needs a name")
    if not 1 <= weeks <= 52:
        raise HTTPException(400, "weeks run from 1 to 52")

    if data.get("material_of"):
        # The source subject is checked to belong to this family before the new
        # one is allowed to read its material.
        original = _unit_of_the_account(account, validated(data["material_of"]))
        notebook_id = record_id(str(original["notebook"]))
    else:
        notebook = onclient.post(
            "/api/notebooks",
            {
                "name": name,
                "description": data.get("description")
                or f"{name} material for eSchooling",
            },
        )
        notebook_id = record_id(str(notebook["id"]))

    unit = rows(
        f"CREATE curriculum_unit SET notebook = {notebook_id}, "
        f"student_profile = {student_id}, "
        f'subject = "{escaped(name)}", weeks = {weeks};'
    )[0]
    student = rows(f"SELECT * FROM {student_id};")[0]
    return unit_summary(
        rows(f"SELECT *, notebook.name AS notebook_name FROM {unit['id']};")[0],
        student,
        planning.breaks_of(guardian_of(account)),
    )


# ------------------------------------------------------------- the calendar


def breaks(account: dict) -> list[dict]:
    return planning.list_breaks(guardian_of(account))


def add_break(account: dict, data: dict) -> dict:
    return planning.add_break(guardian_of(account), data)


def forget_break(account: dict, break_id: str) -> dict:
    return planning.forget_break(guardian_of(account), break_id)


def set_rhythm(account: dict, unit_id: str, data: dict) -> dict:
    """Which days a subject is worked. Scope checked above, as ever."""
    unit = _unit_of_the_account(account, validated(unit_id))
    return planning.set_rhythm(unit, data)


def add_material(account: dict, unit_id: str, urls: list[str]) -> dict:
    """Queues the ingest of the pasted links into the subject's notebook.

    A family pastes what it has, and what it has is a mix: some videos, an
    article, a museum page. Sorting them here rather than asking the adult to
    sort them into two boxes is most of the point — the two go to different
    loaders, take wildly different lengths of time, and fail differently, but
    none of that is the adult's problem to model.
    """
    unit_id = validated(unit_id)
    unit = _unit_of_the_account(account, unit_id)

    cleaned = [u.strip() for u in urls if u.strip()]
    if not cleaned:
        raise HTTPException(400, "you have not pasted any links")
    videos = [u for u in cleaned if ingest_youtube.video_id(u)]
    pages = [u for u in cleaned if u not in videos and ingest_web.is_page(u)]
    unreadable = [u for u in cleaned if u not in videos and u not in pages]
    if unreadable:
        # Rejected before queueing: finding out twenty minutes in that a link
        # was mistyped is a silly way to lose the time.
        raise HTTPException(
            400,
            f"{len(unreadable)} of these are not links at all: "
            + ", ".join(unreadable[:3]),
        )
    # Refused here too, and for the same reason, but this one is not a typo:
    # it is an address that would send this server somewhere only this server
    # can reach. `ingest_web` checks it again at fetch time, because a redirect
    # is a second chance to go somewhere else.
    unsafe = [(u, ingest_web.reachable(u)) for u in pages]
    blocked = [(u, why) for u, why in unsafe if why]
    if blocked:
        raise HTTPException(400, f"{blocked[0][0]} cannot be read: {blocked[0][1]}")

    notebook = str(unit["notebook"])
    task = tasks.create(
        "material",
        account,
        _said(videos, pages, str(unit.get("subject"))),
        target=unit_id,
    )

    def both(report) -> dict:
        # In this order because the videos are the slow half: the pages are in
        # before the family has finished reading the first progress line, and a
        # subject with something in it is a subject they can start working on.
        out: dict = {}
        if pages:
            out |= _web_result(ingest_web.ingest(pages, notebook, report=report))
        if videos:
            out |= _ingest_result(
                ingest_youtube.ingest(videos, notebook, report=report)
            )
        return out

    tasks.launch(task, both)
    return {"task": task}


def _said(videos: list[str], pages: list[str], subject: str) -> str:
    """What the task calls itself while it runs.

    Named for what was actually pasted, because the two take very different
    amounts of time — twenty videos is ten minutes of deliberate waiting and
    twenty pages is under a minute — and a line saying “20 links” leaves the
    adult unable to tell which kind of wait this is.
    """
    parts = []
    if videos:
        parts.append(f"{len(videos)} video{'s' if len(videos) != 1 else ''}")
    if pages:
        parts.append(f"{len(pages)} page{'s' if len(pages) != 1 else ''}")
    return f"Adding {' and '.join(parts)} to “{subject}”"


def _web_result(res) -> dict:
    """A web run, counted for the one line the finished task gets.

    `_summarize` renders whichever of these is not zero, so a clean run says
    “pages read: 4” and nothing else. A refusal and a failure stay apart: one
    is an address this server would not go to, the other is a page that would
    not load, and the family can do something about the second.
    """
    return {
        "pages read": len(res.ok),
        "addresses refused": len(res.refused),
        "pages that failed": len(res.error),
    }


def add_documents(account: dict, unit_id: str, saved: list[dict]) -> dict:
    """Queues the ingest of some uploaded documents into the subject's notebook.

    Separate from `add_material` because the two fail differently and say so
    differently: a link can be mistyped, a file can be a scan with no text in it.
    Folding them into one function would produce an error message that has to
    hedge about which of the two happened.
    """
    unit_id = validated(unit_id)
    unit = _unit_of_the_account(account, unit_id)
    if not saved:
        raise HTTPException(400, "you have not added any files")

    notebook = str(unit["notebook"])
    files = list(saved)
    # The product uploads one file per request now, and "Reading 1 documents"
    # is what every one of those tasks would otherwise have been called.
    what = (
        f"“{str(files[0].get('filename') or 'a document')[:80]}”"
        if len(files) == 1
        else f"{len(files)} documents"
    )
    task = tasks.create(
        "material",
        account,
        f"Adding {what} to “{unit.get('subject')}”",
        target=unit_id,
    )
    tasks.launch(
        task,
        lambda report: ingest_documents.ingest(files, notebook, report=report),
    )
    return {"task": task}


# ------------------------------------------------- material already on disk

#: The one folder the product may read from, if the household has set one. It
#: is deliberately not “any path the browser sends”: the BFF runs as a person
#: with a home directory in it, and a text field that reaches `open()` is a
#: file-reading endpoint no matter how friendly the label is.
#:
#: Unset, the product path is simply off and the terminal tool still works,
#: which is the right default for something nobody asked for yet.
ROOT = os.environ.get("ESCHOOLING_MATERIAL_ROOT", "").strip()


def folder_under_root(relative: str) -> Path:
    """One folder inside the configured root, or a refusal.

    `..` is the obvious attempt and `resolve()` is what actually answers it,
    because it settles symlinks too — a link inside the root pointing at `/`
    would otherwise pass a string check and open the disk.
    """
    if not ROOT:
        raise HTTPException(
            400,
            "no material folder is configured on this machine "
            "(ESCHOOLING_MATERIAL_ROOT)",
        )
    root = Path(ROOT).expanduser().resolve()
    asked = (root / (relative or "").lstrip("/")).resolve()
    if asked != root and root not in asked.parents:
        raise HTTPException(404, "not found")
    if not asked.is_dir():
        raise HTTPException(404, "not found")
    return asked


def folders(account: dict) -> dict:
    """The folders the adult may choose from, if there are any.

    Listed rather than typed. A dropdown of what is there cannot be turned into
    a path, and it also spares the family from copying a path out of Finder,
    which for a Drive folder is forty characters of `CloudStorage`.
    """
    if not ROOT:
        return {"root": None, "folders": []}
    root = Path(ROOT).expanduser().resolve()
    if not root.is_dir():
        return {"root": str(root), "folders": [], "missing": True}
    out = []
    for path in sorted(root.rglob("*")):
        if not path.is_dir() or path.is_symlink():
            continue
        relative = path.relative_to(root)
        # Two levels is a chooser; the whole tree is a file browser, and this
        # is not one.
        if len(relative.parts) > 2 or relative.parts[0].startswith("."):
            continue
        out.append(str(relative))
    return {"root": str(root), "folders": out}


def watch_folder(account: dict, unit_id: str, on: bool) -> dict:
    """Turns the watching of an already-chosen folder on or off.

    Its own action rather than a field of the scan, because turning it off is
    something an adult does *later* — when the term ends, or when the folder
    turned out to be the one with everything in it.
    """
    unit_id = validated(unit_id)
    unit = _unit_of_the_account(account, unit_id)
    if not unit.get("folder"):
        raise HTTPException(400, "this subject has no folder chosen")
    sql(f"UPDATE {unit_id} SET watch_folder = {'true' if on else 'false'};")
    return {"watching": on, "folder": unit.get("folder")}


def add_folder(
    account: dict,
    unit_id: str,
    relative: str,
    download: bool = False,
    watch: bool = True,
) -> dict:
    """Queues a scan of one folder under the root into the subject's notebook.

    Scanning again is normal and safe: a file already read is recognised by its
    contents, so the second run over the same folder loads only what is new.
    """
    unit_id = validated(unit_id)
    unit = _unit_of_the_account(account, unit_id)
    folder = folder_under_root(relative)
    # Remembered, so the watcher knows what to look at. Choosing a folder and
    # leaving the switch on is the whole of opting in.
    sql(
        f'UPDATE {unit_id} SET folder = "{escaped(relative)}", '
        f"watch_folder = {'true' if watch else 'false'};"
    )

    task = tasks.create(
        "material",
        account,
        f"Reading “{relative or Path(ROOT).name}” for “{unit.get('subject')}”",
        target=unit_id,
    )
    tasks.launch(
        task,
        lambda report: folder_result(
            ingest_folder.ingest(
                folder, str(unit["notebook"]), download=download, report=report
            )
        ),
    )
    return {"task": task}


def folder_result(res: dict) -> dict:
    """A scan, counted for the one line the finished task gets.

    “already there” is not noise: on the second scan it is the whole answer, and
    without it a task that says “Done.” and nothing else looks like it failed.
    """
    return {
        "loaded": res.get("loaded", 0),
        "already there": res.get("already", 0),
        "left in the cloud": len(res.get("cloud") or []),
        "could not be read": len(res.get("failed") or []),
    }


def material_file(account: dict, source_id: str) -> dict:
    """The stored file of a document source, if it belongs to this family.

    The uploads folder is not on a public path, and this is the only way out of
    it. The check is the same one as everywhere else: the source has to hang off
    a notebook this family's subjects use.
    """
    source_id = validated(source_id)
    if source_id not in set(notebooks_sources(account)):
        raise HTTPException(404, "not found")
    kept = rows(f"SELECT * FROM source_file WHERE source = {source_id};")
    if not kept:
        raise HTTPException(404, "not found")
    return {
        "path": kept[0]["path"],
        "filename": kept[0]["filename"],
        "media_type": kept[0]["media_type"],
    }


def sources_of(notebook_id: str) -> list[dict]:
    """The material in one notebook, with its titles.

    The relation between notebook and source is upstream's, and it is a graph
    edge rather than a column — which is why this is the only shape of query
    that finds it and why it is written down once instead of at each call site.
    """
    return [
        {"id": str(r["in"]), "title": r.get("title")}
        for r in rows(
            f"SELECT in, in.title AS title FROM reference "
            f"WHERE out = {record_id(notebook_id)};"
        )
    ]


def notebooks_sources(account: dict) -> list[str]:
    """Every source id this family may read. The scope, decided above."""
    out: list[str] = []
    for notebook in notebooks_of_the_account(account):
        out += [r["id"] for r in sources_of(notebook)]
    return out


def _ingest_result(res) -> dict:
    return {
        "videos loaded": len(res.ok),
        "no transcript": len(res.without_transcript),
        "videos that failed": len(res.error),
    }


def sequence(account: dict, unit_id: str) -> dict:
    unit_id = validated(unit_id)
    unit = _unit_of_the_account(account, unit_id)
    task = tasks.create(
        "syllabus",
        account,
        f"Drafting the syllabus for “{unit.get('subject')}”",
        target=unit_id,
    )
    tasks.launch(
        task,
        lambda report: sequence_curriculum.sequence(unit_id, report=report),
    )
    return {"task": task}


# ------------------------------------------------------------ learning brief
#
# The consultant step before the plan: goal and reason in, a few questions out,
# answers in, a brief out that the parent can edit. The two model calls take
# seconds to a minute on a local model, so they are tasks like the syllabus;
# reading and editing the brief are immediate.


def public_brief(record: dict | None) -> dict:
    record = record or {}
    return {
        "goal": record.get("goal") or "",
        "reason": record.get("reason") or "",
        "questions": list(record.get("questions") or []),
        "answers": list(record.get("answers") or []),
        "brief": record.get("brief") or "",
    }


def brief(account: dict, unit_id: str) -> dict:
    unit_id = validated(unit_id)
    _unit_of_the_account(account, unit_id)
    return public_brief(learning_brief.brief_of(unit_id))


def ask_consultant(account: dict, unit_id: str, goal: str, reason: str | None) -> dict:
    unit_id = validated(unit_id)
    unit = _unit_of_the_account(account, unit_id)
    task = tasks.create(
        "brief-questions",
        account,
        f"Thinking about what “{unit.get('subject')}” is for",
        target=unit_id,
    )
    tasks.launch(
        task,
        lambda report: learning_brief.ask(unit_id, goal, reason, report=report),
    )
    return {"task": task}


def answer_consultant(account: dict, unit_id: str, answers: list[str]) -> dict:
    unit_id = validated(unit_id)
    unit = _unit_of_the_account(account, unit_id)
    if not learning_brief.brief_of(unit_id):
        raise HTTPException(409, "state the learning goal first")
    task = tasks.create(
        "brief",
        account,
        f"Writing the learning brief for “{unit.get('subject')}”",
        target=unit_id,
    )
    tasks.launch(
        task,
        lambda report: learning_brief.consolidate(unit_id, answers, report=report),
    )
    return {"task": task}


def edit_brief(account: dict, unit_id: str, text: str) -> dict:
    unit_id = validated(unit_id)
    _unit_of_the_account(account, unit_id)
    if not learning_brief.brief_of(unit_id):
        raise HTTPException(409, "state the learning goal first")
    learning_brief.edit(unit_id, text)
    return public_brief(learning_brief.brief_of(unit_id))


def session_sheet_for(account: dict, unit_id: str, number: int) -> str:
    """The week's guide as the sheet you take to the table."""
    unit_id = validated(unit_id)
    unit = _unit_of_the_account(account, unit_id)
    found = rows(
        "SELECT *, guide_note.content AS guide, source.title AS material "
        f"FROM curriculum_week WHERE unit = {unit_id} AND week = {int(number)};"
    )
    if not found or not found[0].get("guide"):
        raise HTTPException(404, "that week has no guide yet")
    student = rows(f"SELECT name FROM {unit['student_profile']};")
    page, _ = session_sheet.build(
        found[0]["guide"],
        subject=unit.get("subject") or "Subject",
        week=int(number),
        child=(student[0].get("name") if student else "") or "",
        material=found[0].get("material"),
    )
    return page


def material_check(account: dict, unit_id: str | None = None) -> dict:
    """How the material measures up, and what is worth a second look.

    Read-only and cheap — it is arithmetic over notes already stored, no model
    and no embeddings — so it answers in the request rather than through a task.
    """
    if unit_id:
        unit_id = validated(unit_id)
        _unit_of_the_account(account, unit_id)
        return check_material.look(unit_id)

    # Without a subject it is the whole family's, and asked subject by subject
    # rather than in one query: the scope has to be this family's, and the
    # command's own query has no column to filter by.
    counted = {"ideas": 0, "anchored": 0, "unsupported": 0, "disputed": 0,
               "spanish": 0}
    weeks: list = []
    to_look_at: list = []
    for student in students_of(guardian_of(account)):
        for unit in units_of(str(student["id"])):
            part = check_material.look(str(unit["id"]))
            for key in counted:
                counted[key] += part[key]
            weeks += part["weeks"]
            to_look_at += part["to_look_at"]
    return {**counted, "weeks": weeks, "to_look_at": to_look_at}


def stop_task(account: dict, task_id: str) -> dict:
    """Asks one of this family's tasks to stop.

    The scope check is the same as reading it: somebody else's task answers the
    same 404 as one that does not exist, because its title carries a subject's
    name and confirming it exists is already telling them something.
    """
    if tasks.find(validated(task_id), account) is None:
        raise HTTPException(404, "not found")
    return tasks.stop(validated(task_id))


def make_activity(account: dict, unit_id: str, number: int) -> dict:
    """Something to do with the hands. The step that checks it may refuse."""
    unit_id = validated(unit_id)
    unit = _unit_of_the_account(account, unit_id)
    task = tasks.create(
        "activity", account,
        f"Looking for an activity for week {int(number)} of “{unit.get('subject')}”",
        target=unit_id,
    )
    tasks.launch(
        task,
        lambda report: generate_activity.generate(unit_id, int(number), report=report),
    )
    return {"task": task}


def build_timeline(account: dict, unit_id: str) -> dict:
    """The subject's dated events, gathered and verified. A minute or two."""
    unit_id = validated(unit_id)
    unit = _unit_of_the_account(account, unit_id)
    task = tasks.create(
        "timeline", account,
        f"Gathering the dates in “{unit.get('subject')}”",
        target=unit_id,
    )
    tasks.launch(task, lambda report: generate_timeline.generate(unit_id, report=report))
    return {"task": task}


def timeline_page(account: dict, unit_id: str) -> str:
    """The stored timeline as a page that prints.

    Rebuilt from the note rather than kept as HTML: the note is what the adult
    can edit, and a page that ignored their edits would be a second copy going
    quietly out of date.
    """
    unit_id = validated(unit_id)
    unit = _unit_of_the_account(account, unit_id)
    if not unit.get("timeline_note"):
        raise HTTPException(404, "this subject has no timeline yet")
    found = rows(f"SELECT content FROM {unit['timeline_note']};")
    if not found:
        raise HTTPException(404, "this subject has no timeline yet")
    entries = []
    for line in (found[0].get("content") or "").split("\n"):
        parts = line.lstrip("- ").split(" — ", 1)
        if len(parts) == 2:
            date = parts[0].strip("* ")
            entries.append({"date": date, "what": parts[1], "year": _timeline.when(date)})
    return _timeline.draw(entries, subject=unit.get("subject") or "Subject")


def disputed_in(account: dict, unit_id: str, number: int) -> list[dict]:
    """What this week's guide left open, for the adult to pick a debate from.

    The list is the whole point: which of them is worth arguing is a judgement
    no pattern could make — it was tried and measured — so it goes to the person
    who decides what gets taught.
    """
    unit_id = validated(unit_id)
    _unit_of_the_account(account, unit_id)
    return generate_debate.candidates(unit_id, int(number))


def debate_week(account: dict, unit_id: str, number: int, claim: str | None) -> dict:
    """Writes the debate for one week. A minute or two."""
    unit_id = validated(unit_id)
    unit = _unit_of_the_account(account, unit_id)
    task = tasks.create(
        "debate", account,
        f"Setting up the debate for week {int(number)} of “{unit.get('subject')}”",
        target=unit_id,
    )
    tasks.launch(
        task,
        lambda report: generate_debate.generate(
            unit_id, int(number), claim, report=report
        ),
    )
    return {"task": task}


def review_deck(account: dict, unit_id: str, number: int) -> str:
    """This week's cards, with the earlier weeks that come back with them.

    The weeks that come back are the ones actually taught, which is why this
    reads the sessions: a card from a week nobody got to is not review, it is
    homework arriving early.
    """
    unit_id = validated(unit_id)
    unit = _unit_of_the_account(account, unit_id)
    weeks = rows(
        "SELECT week, quiz_note.content AS quiz FROM curriculum_week "
        f"WHERE unit = {unit_id} ORDER BY week;"
    )
    quizzes = {int(w["week"]): (w.get("quiz") or "") for w in weeks}
    taught = sorted(_sessions.for_unit(unit_id))
    student = rows(f"SELECT name FROM {unit['student_profile']};")
    cards, empty = flashcards.deck(int(number), quizzes, taught)
    return flashcards.render(
        cards,
        subject=unit.get("subject") or "Subject",
        week=int(number),
        child=(student[0].get("name") if student else "") or "",
        empty=empty,
    )


def spoken(note_id: str) -> dict | None:
    """The audio of a note, if it has been made. Scope is the caller's."""
    found = rows(f"SELECT * FROM spoken_note WHERE note = {record_id(note_id)};")
    if not found:
        return None
    return {
        "seconds": found[0].get("seconds"),
        "voice": found[0].get("voice"),
        "path": found[0].get("path"),
    }


def read_week_aloud(account: dict, unit_id: str, number: int, part: str) -> dict:
    """Queues the reading of one of this week's notes. A minute or so per story."""
    unit_id = validated(unit_id)
    unit = _unit_of_the_account(account, unit_id)
    if part not in _formats.MATERIALS:
        raise HTTPException(400, "that is not material a child can be given")
    column = _formats.MATERIALS[part][1]
    found = rows(
        f"SELECT {column} AS note FROM curriculum_week "
        f"WHERE unit = {unit_id} AND week = {int(number)};"
    )
    if not found or not found[0].get("note"):
        raise HTTPException(404, "that week has no such material yet")
    note_id = str(found[0]["note"])

    task = tasks.create(
        "audio", account,
        f"Reading week {int(number)} of “{unit.get('subject')}” aloud",
        target=unit_id,
    )
    tasks.launch(
        task, lambda report: read_aloud.speak_note(note_id, report=report)
    )
    return {"task": task}


def audio_file(account: dict, note_id: str) -> dict:
    """Where the audio of a note is, once the family has been checked.

    A note is reachable if it is the material of a week of one of their
    subjects. Asked as one query for the same reason as everywhere else: two
    steps answer differently for "does not exist" and "not yours".
    """
    identifier = record_id(validated(note_id))
    columns = " OR ".join(f"{c} = {identifier}" for c in _formats.every_field())
    theirs = rows(
        f"SELECT id FROM curriculum_week WHERE ({columns}) "
        f"AND unit.student_profile.guardian = {guardian_of(account)} LIMIT 1;"
    )
    if not theirs:
        raise HTTPException(404, "not found")
    found = spoken(str(identifier))
    if not found:
        raise HTTPException(404, "not found")
    return found


def subject_map(account: dict, unit_id: str) -> str:
    """The course as one drawing. Reads what the syllabus screen already reads.

    Deliberately built on `subject()` rather than on its own queries: the map and
    the list have to be the same course, and two readers of the same rows drift
    the moment one of them learns about a field the other does not.
    """
    detail = subject(account, validated(unit_id))
    return syllabus_map.draw(
        detail.get("name") or "Subject", detail["syllabus"], detail["units"]
    )


# ------------------------------------------- what your material could become


def _notebooks_with_names(account: dict) -> list[dict]:
    """Every notebook this family teaches from, with what they call it."""
    seen: dict[str, dict] = {}
    for student in students_of(guardian_of(account)):
        for unit in units_of(str(student["id"])):
            seen.setdefault(
                str(unit["notebook"]),
                {
                    "id": str(unit["notebook"]),
                    "name": unit.get("notebook_name") or unit.get("subject"),
                },
            )
    return list(seen.values())


def suggestions(account: dict) -> list[dict]:
    """What the material already loaded could be taught as.

    Read from the last run rather than computed here: computing it means
    embedding every source and a call to the model, close to a minute, and a
    screen that takes a minute to load is a screen nobody opens twice.
    """
    guardian = guardian_of(account)
    out = []
    for notebook in _notebooks_with_names(account):
        found = rows(
            f"SELECT * FROM subject_suggestion WHERE notebook = {record_id(notebook['id'])} "
            f"AND guardian = {guardian} ORDER BY position;"
        )
        out.append({
            **notebook,
            "materials": how_many_sources(notebook["id"]),
            "asked_on": str(found[0].get("created") or "") if found else None,
            "groups": [
                {
                    "name": g.get("name"),
                    "size": g.get("size"),
                    "tightness": g.get("tightness"),
                    "examples": g.get("examples") or [],
                }
                for g in found
            ],
        })
    return out


def suggest_subjects(account: dict, notebook_id: str, wanted: int | None = None) -> dict:
    """Asks what this material could be taught as. Queues it: it takes a minute."""
    guardian = guardian_of(account)
    if notebook_id not in {str(n) for n in notebooks_of_the_account(account)}:
        raise HTTPException(404, "not found")
    identifier = record_id(notebook_id)

    task = tasks.create(
        "suggestions", account, "Grouping your material into possible subjects",
        target=notebook_id,
    )

    def job(report) -> dict:
        result = recommend_subjects.recommend(notebook_id, wanted, report=report)
        # Replaced whole, not merged: a suggestion is what the material says
        # today, and half of last week's answer beside half of this week's is
        # not an answer at all.
        sql(
            f"DELETE subject_suggestion WHERE notebook = {identifier} "
            f"AND guardian = {guardian};"
        )
        for position, item in enumerate(result.get("groups") or []):
            name = (
                f'name = "{escaped(item["name"])}", ' if item.get("name") else ""
            )
            examples = ", ".join(f'"{escaped(t)[:160]}"' for t in item.get("examples") or [])
            sql(
                f"CREATE subject_suggestion SET guardian = {guardian}, "
                f"notebook = {identifier}, {name}"
                f"size = {int(item['size'])}, "
                f"tightness = {float(item['tightness'])}, "
                f"examples = [{examples}], position = {position};"
            )
        return result

    tasks.launch(task, job)
    return {"task": task}


# --------------------------------------------------- teaching them together


def _their_children(account: dict) -> dict[str, dict]:
    return {str(a["id"]): a for a in students_of(guardian_of(account))}


def shared_materials(account: dict, notebook_id: str) -> list[dict]:
    """The material of one shared notebook, for choosing a sitting from.

    Scope checked the same way as everywhere: a notebook that is not one of this
    family's answers the same 404 as one that does not exist.
    """
    if notebook_id not in {str(n) for n in notebooks_of_the_account(account)}:
        raise HTTPException(404, "not found")
    return sorted(sources_of(notebook_id), key=lambda r: (r.get("title") or "").lower())


def teach_together(account: dict) -> dict:
    """Who could sit down together, and around what.

    Two children can be taught together when their subjects **share a notebook**
    — which is exactly the arrangement ADR 006 already supports and which the
    family set up on purpose. Offering material one of them has no access to
    would be offering a session that cannot happen.

    What comes back is a list per shared notebook, not per pair of children: the
    family picks the material first and who is in it second, which is the order
    they actually decide in.
    """
    children = _their_children(account)
    shared: dict[str, dict] = {}
    for student_id, student in children.items():
        for unit in units_of(student_id):
            notebook = str(unit["notebook"])
            entry = shared.setdefault(
                notebook,
                {
                    "notebook": notebook,
                    "name": unit.get("notebook_name") or unit.get("subject"),
                    "children": [],
                    "subjects": [],
                },
            )
            if not any(c["id"] == student_id for c in entry["children"]):
                entry["children"].append(
                    {"id": student_id, "name": student.get("name"), "age": student.get("age")}
                )
            entry["subjects"].append({"id": str(unit["id"]), "name": unit.get("subject")})
    return {
        "shared": [
            {**entry, "materials": how_many_sources(entry["notebook"])}
            for entry in shared.values()
            if len(entry["children"]) > 1
        ]
    }


def _lesson_of_the_account(account: dict, lesson_id: str) -> dict:
    guardian = guardian_of(account)
    found = rows(f"SELECT * FROM {validated(lesson_id)} WHERE guardian = {guardian};")
    if not found:
        raise HTTPException(404, "not found")
    return found[0]


def public_lesson(row: dict, children: dict[str, dict]) -> dict:
    return {
        "id": str(row["id"]),
        "source": str(row["source"]),
        "material": row.get("material"),
        "children": [
            {
                "id": str(s),
                "name": (children.get(str(s)) or {}).get("name"),
                "age": (children.get(str(s)) or {}).get("age"),
            }
            for s in row.get("students") or []
        ],
        "created": str(row.get("created") or ""),
        "has_guide": bool(row.get("guide_note")),
        "taught": bool(
            rows(f"SELECT id FROM learning_session WHERE together = {row['id']} LIMIT 1;")
        ),
    }


def family_lessons(account: dict) -> list[dict]:
    children = _their_children(account)
    return [
        public_lesson(row, children)
        for row in rows(
            f"SELECT *, source.title AS material FROM family_lesson "
            f"WHERE guardian = {guardian_of(account)} ORDER BY created DESC;"
        )
    ]


def family_lesson(account: dict, lesson_id: str) -> dict:
    row = _lesson_of_the_account(account, lesson_id)
    children = _their_children(account)
    material = rows(f"SELECT title, full_text FROM {row['source']};")
    source = material[0] if material else {}
    guide = note_of(row.get("guide_note"))
    origin = origin_of(source.get("full_text") or "", str(row["source"]))
    return {
        **public_lesson({**row, "material": source.get("title")}, children),
        "guide": (
            {**guide, "blocks": blocks(guide["content"], origin)} if guide else None
        ),
        "sessions": [
            _sessions.public(r)
            for r in rows(
                f"SELECT * FROM learning_session WHERE together = {row['id']} "
                "ORDER BY happened_on;"
            )
        ],
    }


def create_family_lesson(account: dict, data: dict) -> dict:
    """One material, several children. Queues the shared guide."""
    guardian = guardian_of(account)
    children = _their_children(account)
    chosen = [str(s) for s in (data.get("children") or [])]
    if len(chosen) < 2:
        raise HTTPException(400, "a family lesson needs at least two children")
    if any(c not in children for c in chosen):
        # Same shape of refusal as everywhere else: somebody else's child reads
        # as a child that does not exist.
        raise HTTPException(404, "not found")

    source_id = validated(str(data.get("source") or ""))
    # The material has to be reachable by every child in the sitting, which
    # means it lives in a notebook one of their subjects uses. Otherwise this
    # would offer a session that cannot happen.
    reachable = {
        str(u["notebook"]) for c in chosen for u in units_of(c)
    }
    # Which notebook a source sits in is upstream's own relation and it is not a
    # column on `source`: the first version of this check read `source.notebooks`
    # straight off the row, got NONE every time, and would have refused every
    # material there is. `sources_of` knows the one query that finds it.
    holders = {sid for nb in reachable for sid in [r["id"] for r in sources_of(nb)]}
    if source_id not in holders:
        raise HTTPException(
            409, "that material is not in a notebook these children share"
        )

    lesson = rows(
        f"CREATE family_lesson SET guardian = {guardian}, source = {source_id}, "
        f"students = [{', '.join(record_id(c) for c in chosen)}];"
    )[0]
    lesson_id = str(lesson["id"])

    names = ", ".join((children[c].get("name") or "?") for c in chosen)
    task = tasks.create(
        "family", account, f"Preparing a shared lesson for {names}", target=lesson_id
    )

    def job(report) -> dict:
        result = generate_family_lesson.generate(
            source_id, chosen, data.get("objective"), report=report
        )
        if result.get("note_of"):
            rows(f"UPDATE {lesson_id} SET guide_note = {record_id(result['note_of'])};")
        return result

    tasks.launch(task, job)
    return {"task": task, "lesson": lesson_id}


def record_family_lesson(account: dict, lesson_id: str, data: dict) -> dict:
    """One sitting, one action, one session per child.

    Per child and not one row for the family, because the record is per child:
    an evaluator asks how many hours *this* one was taught, and forty-five
    minutes with a sibling is forty-five minutes for each of them, not
    ninety for the household.

    Each session lands on that child's own week for this material when they have
    one, and on no week when they do not. The syllabi are sequenced separately,
    so two siblings rarely have the same video in the same week and often one of
    them does not have it at all — and that child sat through the lesson
    regardless.
    """
    row = _lesson_of_the_account(account, lesson_id)
    children = _their_children(account)
    source_id = str(row["source"])
    recorded = []
    for student in row.get("students") or []:
        student_id = str(student)
        if student_id not in children:
            continue
        weeks = rows(
            f"SELECT id FROM curriculum_week WHERE source = {record_id(source_id)} "
            f"AND unit.student_profile = {record_id(student_id)} LIMIT 1;"
        )
        recorded.append(
            _sessions.log_by_adult(
                str(weeks[0]["id"]) if weeks else None,
                student_id,
                {**data, "source": source_id, "together": lesson_id},
            )
        )
    return {"sessions": recorded}


def approve_week(account: dict, unit_id: str, number: int, approved: bool) -> dict:
    """Document 03's review gate: nothing reaches the child without passing here."""
    unit_id = validated(unit_id)
    _unit_of_the_account(account, unit_id)
    records = rows(
        f"SELECT id FROM curriculum_week WHERE unit = {unit_id} AND week = {int(number)};"
    )
    if not records:
        raise HTTPException(404, "that week does not exist in this subject")
    rows(f"UPDATE {records[0]['id']} SET approved = {str(bool(approved)).lower()};")
    return {"number": number, "approved": bool(approved)}


def generate_week(account: dict, unit_id: str, number: int, redo: bool = False) -> dict:
    """Guide, story and quiz for a week. Only if it is approved."""
    unit_id = validated(unit_id)
    unit = _unit_of_the_account(account, unit_id)
    records = rows(
        f"SELECT * FROM curriculum_week WHERE unit = {unit_id} AND week = {int(number)};"
    )
    if not records:
        raise HTTPException(404, "that week does not exist in this subject")
    if not records[0].get("approved"):
        raise HTTPException(409, "approve the week before generating its material")

    task = tasks.create(
        "week",
        account,
        f"Preparing week {number} of “{unit.get('subject')}”",
        target=unit_id,
    )

    # Three documents — guide, story and quiz — split across two tools that each
    # count their own. Without this the bar went "0 of 1" and then suddenly
    # "0 of 2", which looks like a bug even when it is not.
    def span(start_at: int):
        def report_within_span(report):
            def inner(message: str, done: int | None = None, total: int | None = None):
                report(message, start_at + (done or 0), 3)

            return inner

        return report_within_span

    def job(report) -> dict:
        guides = generate_week_guides.generate(
            unit_id, redo=redo, only_week=int(number), report=span(0)(report)
        )
        material = generate_child_material.generate(
            unit_id, only_week=int(number), redo=redo, report=span(1)(report)
        )
        return {
            "guides": guides.get("generated_guides", 0),
            "story and quiz": material.get("generated_items", 0),
        }

    tasks.launch(task, job)
    return {"task": task}


def ask_about_material(account: dict, text: str, subject: str | None = None) -> dict:
    """A question about the material, optionally narrowed to one subject.

    Unnarrowed, it searches all of this family's material and nobody else's.
    """
    if subject:
        unit = _unit_of_the_account(account, validated(subject))
        notebooks = [str(unit["notebook"])]
    else:
        # Unnarrowed does NOT mean "everything on the machine": it means all of
        # this family's material. The search used to reach anyone's notebooks,
        # and an answer could cite another household's video. It is the least
        # visible of the three leaks phase D had.
        notebooks = notebooks_of_the_account(account)
        if not notebooks:
            return _ask.no_material(text)
    return _ask.answer_question(text, notebooks)


def _student_of_the_account(account: dict, student_id: str) -> dict:
    """The student, after checking they belong to this family."""
    guardian = guardian_of(account)
    records = rows(
        f"SELECT * FROM student_profile WHERE id = {validated(student_id)} "
        f"AND guardian = {guardian};"
    )
    if not records:
        raise HTTPException(404, "that child does not belong to this account")
    return records[0]


def grant_access(account: dict, student_id: str) -> dict:
    student = _student_of_the_account(account, student_id)
    token = secrets.token_urlsafe(TOKEN_BYTES)
    rows(f'UPDATE {student["id"]} SET access_token = "{token}";')
    return {"link": child_link(token)}


def revoke_access(account: dict, student_id: str) -> dict:
    student = _student_of_the_account(account, student_id)
    rows(f"UPDATE {student['id']} SET access_token = NONE;")
    return {"revoked": True}


def delete_child(account: dict, student_id: str, with_material: bool = False) -> dict:
    """Deletes a child and everything personalised for them, in one action.

    Document 05 asks for it in writing: it has to be possible to delete what was
    generated. And it has to be one action, not a list of steps, because a delete
    that needs you to remember seven places leaves traces in six.

    The material — the videos with their transcripts — is the family's call, and
    that is why it is a parameter and not a rule of ours. Both paths have a real
    cost: keeping it leaves a notebook the product no longer knows how to teach,
    because its subject is gone; deleting it throws away hours of ingest that do
    not come back without downloading everything again. The screen says how many
    videos there are and lets them choose, which is the least you owe someone
    before something that cannot be undone.
    """
    student = _student_of_the_account(account, student_id)
    deleted = {"subjects": 0, "weeks": 0, "cards": 0, "materials": 0}

    for unit in rows(f"SELECT id FROM curriculum_unit WHERE student_profile = {student['id']};"):
        weeks = rows(f"SELECT * FROM curriculum_week WHERE unit = {unit['id']};")
        for week in weeks:
            # Every column, not the ones this child is assessed by today:
            # they may have been set to quiz for a term and to narration
            # after, and both notes are theirs to have erased.
            for field in _formats.every_field():
                note_of = week.get(field)
                if not note_of:
                    continue
                try:
                    onclient.delete(f"/api/notes/{note_of}")
                    deleted["cards"] += 1
                except Exception:
                    # A card that is already gone must not abort the delete:
                    # what matters is that nothing of the student is left.
                    pass
        rows(f"DELETE curriculum_week WHERE unit = {unit['id']};")
        notebook = rows(f"SELECT notebook FROM {unit['id']};")
        rows(f"DELETE {unit['id']};")
        deleted["weeks"] += len(weeks)
        deleted["subjects"] += 1
        if with_material and notebook:
            notebook_id = str(notebook[0]["notebook"])
            # If another subject uses the same notebook — a sibling studying
            # the same material — it is left alone. Deleting one child cannot
            # leave the other without their videos.
            shared = rows(
                f"SELECT id FROM curriculum_unit WHERE notebook = {record_id(notebook_id)};"
            )
            if shared:
                deleted["shared_material"] = len(shared)
                continue
            deleted["materials"] += how_many_sources(notebook_id)
            try:
                onclient.delete(f"/api/notebooks/{notebook_id}")
            except Exception:
                pass

    rows(f"DELETE {student['id']};")
    return {"deleted": student.get("name"), **deleted}


def _their_students(account: dict) -> set[str]:
    """The children of this family, as the scope for anything about sessions."""
    return {str(a["id"]) for a in students_of(guardian_of(account))}


def log_session(account: dict, unit_id: str, number: int, data: dict) -> dict:
    """The adult records a session: minutes, a date, or something off-screen.

    A record that only counts what passed through the software lies in the other
    direction: the museum, the walk, the book read on the sofa are teaching too.
    """
    unit_id = validated(unit_id)
    unit = _unit_of_the_account(account, unit_id)
    found = rows(
        f"SELECT id FROM curriculum_week WHERE unit = {unit_id} AND week = {int(number)};"
    )
    if not found:
        raise HTTPException(404, "that week does not exist in this subject")
    session = _sessions.log_by_adult(
        str(found[0]["id"]), str(unit["student_profile"]), data
    )
    _spaced_recall.ensure_schedule(
        str(found[0]["id"]),
        str(unit["student_profile"]),
        session.get("happened_on"),
    )
    return session


def review_week(account: dict, unit_id: str, number: int, outcome: str) -> dict:
    """Record the adult's oral-recall signal and schedule the next interval."""
    unit_id = validated(unit_id)
    unit = _unit_of_the_account(account, unit_id)
    found = rows(
        f"SELECT id FROM curriculum_week WHERE unit = {unit_id} "
        f"AND week = {int(number)};"
    )
    if not found:
        raise HTTPException(404, "that week does not exist in this subject")
    result = _spaced_recall.record_outcome(
        str(found[0]["id"]), str(unit["student_profile"]), outcome
    )
    if not result:
        raise HTTPException(409, "complete this week before scheduling its first review")
    return {"number": int(number), "review": result}


def amend_session(account: dict, session_id: str, data: dict) -> dict:
    """Correct a session. Wrong minutes in a record are worse than none."""
    return _sessions.amend(validated(session_id), _their_students(account), data)


def forget_session(account: dict, session_id: str) -> dict:
    """Delete a session that did not happen."""
    return _sessions.forget(validated(session_id), _their_students(account))


def notebooks_of_the_account(account: dict) -> list[str]:
    """The notebooks of every subject in this family."""
    guardian = guardian_of(account)
    notebooks = []
    for student in students_of(guardian):
        for unit in units_of(str(student["id"])):
            notebooks.append(str(unit["notebook"]))
    return notebooks
