"""What actually happened: the sessions, and the one thing the child may write.

The platform could say when a guide was written and nothing about whether
anybody taught it. The activity record printed the generation date under a
column headed "Date", which for a document meant to show what was taught is the
wrong field stated confidently.

This module is the only place that writes a session, and it is deliberately the
only place, because the child's mark is the first write the child surface has
ever had. Everything it needs to refuse is refused here:

  * the week has to belong to a unit of that child — the token identifies a
    child, not a permission to write anywhere;
  * the week has to be approved, because an unapproved week is one the adult has
    not seen, and marking it done would record teaching that could not have
    happened;
  * and a week that does not exist and a week that is somebody else's answer the
    same 404, for the reason in `decisions/005`: telling them apart confirms
    the other one exists.

Minutes stay empty unless a person fills them in. The teaching guide carries its
own per-step estimates and it is tempting to add them up, but the expensive
failures in this project all have one shape — code that reads a model's output
and breaks quietly. An hour count nobody entered is a guess dressed as a
measurement, and the record it feeds is one somebody may have to defend.
"""

from __future__ import annotations

import sys
from pathlib import Path

from fastapi import HTTPException

sys.path.insert(0, str(Path(__file__).parent.parent / "tools"))
import spaced_recall  # noqa: E402
from formats import MATERIALS  # noqa: E402
from migrate import record_id, rows, sql  # noqa: E402

# What a session can be made of: the guide the adult worked through, plus every
# format the child could have been given. Derived and not written out, because
# the hand-written version went stale the day narration arrived — an adult
# recording "we did the narration" got a 400 and no explanation.
PARTS = ("guide", *MATERIALS)


def escaped(value: str) -> str:
    """Escapes a string literal. NOT for identifiers."""
    return str(value).replace("\\", "\\\\").replace('"', '\\"')


def _week_of_student(student_id: str, unit: str, number: int) -> dict:
    """The week, if it is this child's and the adult has approved it.

    One lookup, three conditions. Splitting it into "does it exist" and "is it
    yours" is what produces the leak that answers differently for each.
    """
    try:
        unit_id = record_id(unit if ":" in unit else f"curriculum_unit:{unit}")
    except ValueError:
        raise HTTPException(404, "not found") from None

    found = rows(
        f"SELECT * FROM curriculum_week WHERE unit = {unit_id} "
        f"AND week = {int(number)} AND approved = true "
        f"AND unit.student_profile = {student_id};"
    )
    if not found:
        raise HTTPException(404, "not found")
    return found[0]


def _open_session(week_id: str, student_id: str, logged_by: str) -> dict | None:
    """The session already open for this week, if the same author started one.

    A week is not one sitting. A child who reads the story on Monday and answers
    the questions on Tuesday has done one week, not two, so the second mark adds
    a part to the first session instead of inventing a second one. The adult's
    own entries are kept apart: they are for what happened away from a screen.
    """
    found = rows(
        f"SELECT * FROM learning_session WHERE week = {week_id} "
        f"AND student_profile = {student_id} "
        f'AND logged_by = "{escaped(logged_by)}" ORDER BY created DESC LIMIT 1;'
    )
    return found[0] if found else None


def mark_done(student: dict, unit: str, number: int, part: str | None = None) -> dict:
    """The child marks a week, or a piece of it, done.

    The only write the child surface has. It takes no free text on purpose: the
    child's page has no text input anywhere, and adding one here would open the
    door that `17-the-material-studio.md` closes deliberately.
    """
    if part is not None and part not in PARTS:
        raise HTTPException(400, "unknown part")

    student_id = record_id(str(student["id"]))
    week = _week_of_student(student_id, unit, number)
    week_id = record_id(str(week["id"]))

    current = _open_session(week_id, student_id, "child")
    already = (current or {}).get("parts") or []
    parts = sorted({*already, *([part] if part else [])})
    items = ", ".join(f'"{escaped(p)}"' for p in parts)

    if current:
        sql(f"UPDATE {current['id']} SET parts = [{items}];")
        row = rows(f"SELECT * FROM {current['id']};")[0]
    else:
        row = rows(
            f"CREATE learning_session SET week = {week_id}, "
            f"student_profile = {student_id}, parts = [{items}], "
            'logged_by = "child";'
        )[0]
    if part is None:
        spaced_recall.ensure_schedule(
            str(week_id), student_id, row.get("happened_on")
        )
    return public(row)


def child_marked(week_id: str, student_id: str) -> bool:
    """Whether the child has already marked this week, for the button's state.

    Read-only and cheap: the week page asks it on every render, and the answer
    decides between a button and a line saying it is done.
    """
    return bool(
        _open_session(record_id(week_id), record_id(student_id), "child")
    )


def public(row: dict) -> dict:
    return {
        "id": str(row["id"]),
        # A session without a week is not a mistake: a museum, a walk, a book on
        # the sofa, or a sitting with a sibling around material that is only in
        # the sibling's syllabus. The child was taught either way.
        "week": str(row["week"]) if row.get("week") else None,
        "source": str(row["source"]) if row.get("source") else None,
        "together": str(row["together"]) if row.get("together") else None,
        "student": str(row["student_profile"]),
        "happened_on": str(row.get("happened_on") or ""),
        "minutes": row.get("minutes"),
        "parts": row.get("parts") or [],
        "logged_by": row.get("logged_by"),
        "note": row.get("note"),
    }


def for_unit(unit_id: str) -> dict[int, list[dict]]:
    """Every session of a unit, by week number, for the adult's screens."""
    found = rows(
        "SELECT *, week.week AS number FROM learning_session "
        f"WHERE week.unit = {unit_id} ORDER BY happened_on;"
    )
    out: dict[int, list[dict]] = {}
    for row in found:
        out.setdefault(int(row["number"]), []).append(public(row))
    return out


def for_student(student_id: str) -> list[dict]:
    """Every session of one child, oldest first. What the record is built from.

    Sessions with no week come back too, with `number` and `unit` empty. Leaving
    them out would be the record undercounting — the same failure the whole of
    phase 1 went in to fix, pointing the other way.
    """
    return [
        {
            **public(row),
            "number": int(row["number"]) if row.get("number") is not None else None,
            "unit": str(row["unit"]) if row.get("unit") else None,
            "material": row.get("material"),
        }
        for row in rows(
            "SELECT *, week.week AS number, week.unit AS unit, "
            "source.title AS material "
            f"FROM learning_session WHERE student_profile = {student_id} "
            "ORDER BY happened_on;"
        )
    ]


def log_by_adult(week_id: str | None, student_id: str, data: dict) -> dict:
    """A session the adult records: minutes, a date, or something off-screen.

    The caller has already checked the week belongs to this family — that check
    lives with the account, not here. What this owns is the shape of a session.

    `week_id` may be None. The schema's own comment always said this was for "a
    museum, a walk, a book read on the sofa", and none of those three is a week
    of anybody's syllabus; requiring one meant the museum got filed as week 4 of
    History. `data["source"]` says what it was about instead, and the caller has
    checked that too.

    Kept separate from the child's row on purpose. The two are not equally
    reliable and a record that hides which is which cannot be judged by whoever
    has to read it.
    """
    student_id = record_id(student_id)
    fields = [f"student_profile = {student_id}", 'logged_by = "adult"']
    if week_id:
        fields.append(f"week = {record_id(week_id)}")
    if data.get("source"):
        fields.append(f"source = {record_id(str(data['source']))}")
    if data.get("together"):
        fields.append(f"together = {record_id(str(data['together']))}")
    if data.get("minutes") is not None:
        fields.append(f"minutes = {int(data['minutes'])}")
    if data.get("happened_on"):
        fields.append(f'happened_on = <datetime>"{escaped(data["happened_on"])}"')
    if data.get("note"):
        fields.append(f'note = "{escaped(data["note"])[:500]}"')
    return public(rows(f"CREATE learning_session SET {', '.join(fields)};")[0])


def amend(session_id: str, student_ids: set[str], data: dict) -> dict:
    """Correct one session, if it belongs to one of this family's children.

    The ownership set comes from the caller. Same reasoning as everywhere else
    here: the scope is decided above, not looked up below, so there is no
    default that quietly means "any".
    """
    sid = record_id(session_id)
    found = rows(f"SELECT * FROM {sid};")
    if not found or str(found[0]["student_profile"]) not in student_ids:
        raise HTTPException(404, "not found")

    fields = []
    if "minutes" in data:
        fields.append(
            f"minutes = {int(data['minutes'])}" if data["minutes"] else "minutes = NONE"
        )
    if data.get("happened_on"):
        fields.append(f'happened_on = <datetime>"{escaped(data["happened_on"])}"')
    if "note" in data:
        fields.append(
            f'note = "{escaped(data["note"])[:500]}"' if data["note"] else "note = NONE"
        )
    if not fields:
        return public(found[0])
    sql(f"UPDATE {sid} SET {', '.join(fields)};")
    return public(rows(f"SELECT * FROM {sid};")[0])


def forget(session_id: str, student_ids: set[str]) -> dict:
    """Delete a session that did not happen. Same ownership rule as `amend`."""
    sid = record_id(session_id)
    found = rows(f"SELECT * FROM {sid};")
    if not found or str(found[0]["student_profile"]) not in student_ids:
        raise HTTPException(404, "not found")
    sql(f"DELETE {sid};")
    return {"deleted": session_id}
