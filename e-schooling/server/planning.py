"""What is on today, and where the pace lands — the calendar side of a subject.

The screen called `/today` did not say what its name promised. It said "these are
the weeks you have not approved yet", which is a to-do list for the adult, not an
answer to what a family sits down to this morning.

Answering that properly needs three things and, deliberately, not a fourth:

  * which days each subject is worked, so three subjects do not all shout at
    once on a Monday;
  * the breaks, so nothing is proposed on Christmas Day;
  * which week is next, which is **the first one nobody has taught yet** — not
    the one a date assigned in September;
  * and no due date per week, which is the fourth thing and the one that turns a
    planner into a wall of red. See `schedule.py` for why that matters more than
    it sounds.

Nothing here can call a family late, because nothing here knows of a date a week
was supposed to happen on. There is no such date to be late for.
"""

from __future__ import annotations

import sys
from datetime import date, datetime
from pathlib import Path

from fastapi import HTTPException

sys.path.insert(0, str(Path(__file__).parent.parent / "tools"))
import formats as _formats  # noqa: E402
from migrate import record_id, rows, sql  # noqa: E402
from schedule import Break, next_day, on_today, pace, resting  # noqa: E402

WEEKDAYS = range(1, 8)


def escaped(value: str) -> str:
    """Escapes a string literal. NOT for identifiers."""
    return str(value).replace("\\", "\\\\").replace('"', '\\"')


def as_date(value: object) -> date | None:
    """A SurrealDB datetime as a plain date.

    Everything in this module works in whole days: a break runs from a day to a
    day, and a subject is worked on a weekday. Carrying the time of day through
    would only invite a comparison that goes wrong an hour either side of
    midnight.
    """
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    if not isinstance(value, str) or not value:
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00")).date()
    except ValueError:
        return None


def breaks_of(guardian: str) -> list[Break]:
    """The family's breaks. Shared by every child, because families are.

    A family does not go on holiday from maths: when they stop, they stop for
    everything, and sharing them is also what makes three siblings' projections
    agree with each other.
    """
    out = []
    for row in rows(
        f"SELECT * FROM teaching_break WHERE guardian = {guardian} ORDER BY starts_on;"
    ):
        starts, ends = as_date(row.get("starts_on")), as_date(row.get("ends_on"))
        if starts and ends:
            out.append(Break(row.get("name") or "Break", starts, ends))
    return out


def public_break(row: dict) -> dict:
    return {
        "id": str(row["id"]),
        "name": row.get("name"),
        "starts_on": str(as_date(row.get("starts_on")) or ""),
        "ends_on": str(as_date(row.get("ends_on")) or ""),
    }


def list_breaks(guardian: str) -> list[dict]:
    return [
        public_break(r)
        for r in rows(
            f"SELECT * FROM teaching_break WHERE guardian = {guardian} "
            "ORDER BY starts_on;"
        )
    ]


def add_break(guardian: str, data: dict) -> dict:
    name = (data.get("name") or "").strip()
    starts, ends = as_date(data.get("starts_on")), as_date(data.get("ends_on"))
    if not name or not starts or not ends:
        raise HTTPException(400, "a break needs a name and two dates")
    if ends < starts:
        raise HTTPException(400, "a break cannot end before it starts")
    created = rows(
        f'CREATE teaching_break SET guardian = {guardian}, name = "{escaped(name[:80])}", '
        f'starts_on = <datetime>"{starts}T00:00:00Z", '
        f'ends_on = <datetime>"{ends}T00:00:00Z";'
    )
    return public_break(created[0])


def forget_break(guardian: str, break_id: str) -> dict:
    """Same shape of refusal as everywhere else: not yours reads as not there."""
    try:
        identifier = record_id(break_id)
    except ValueError:
        raise HTTPException(404, "not found") from None
    found = rows(f"SELECT id FROM {identifier} WHERE guardian = {guardian};")
    if not found:
        raise HTTPException(404, "not found")
    sql(f"DELETE {identifier};")
    return {"forgotten": break_id}


def days_of(unit: dict) -> list[int]:
    """The weekdays this subject is worked, or an empty list for "whenever".

    Empty is not the same as none: a subject nobody has given days to is worked
    whenever the family opens it, and telling them "not today" would be
    inventing a rule they never asked for.
    """
    days = unit.get("days") or []
    return sorted({int(d) for d in days if int(d) in WEEKDAYS})


def set_rhythm(unit: dict, data: dict) -> dict:
    """When this subject is worked. Both fields optional and both clearable."""
    fields = []
    if "days" in data:
        days = data.get("days") or []
        if not isinstance(days, list) or any(
            not isinstance(d, int) or d not in WEEKDAYS for d in days
        ):
            raise HTTPException(400, "days are 1 (Monday) to 7 (Sunday)")
        chosen = sorted(set(days))
        fields.append(f"days = {chosen}" if chosen else "days = NONE")
    if "starts_on" in data:
        started = as_date(data.get("starts_on"))
        if data.get("starts_on") and not started:
            raise HTTPException(400, "starts_on is a date, as YYYY-MM-DD")
        fields.append(
            f'starts_on = <datetime>"{started}T00:00:00Z"' if started else "starts_on = NONE"
        )
    if not fields:
        raise HTTPException(400, "nothing to change")
    updated = rows(f"UPDATE {unit['id']} SET {', '.join(fields)};")
    row = updated[0] if updated else unit
    return {"days": days_of(row), "starts_on": str(as_date(row.get("starts_on")) or "") or None}


def due_week(weeks: list[dict], taught: dict[int, list], assessment: str | None) -> dict | None:
    """The next week to sit down to: the first nobody has taught.

    Not the first unapproved one, which is what `/today` used to show and is the
    adult's review queue. And not one chosen by date, which is the whole point:
    a week becomes due when the one before it got done, so falling behind a
    calendar is not a thing that can happen here.
    """
    for week in weeks:
        if not week.get("approved") or taught.get(int(week["week"])):
            continue
        if _formats.ready(week, assessment):
            return {
                "number": int(week["week"]),
                "objective": week.get("objective"),
                "ready": True,
            }
    # Nothing generated yet is still worth saying: it is a different problem
    # from having finished, and the screen should not conflate them.
    for week in weeks:
        if week.get("approved") and not taught.get(int(week["week"])):
            return {
                "number": int(week["week"]),
                "objective": week.get("objective"),
                "ready": False,
            }
    return None


def outlook(unit: dict, weeks: list[dict], taught: dict[int, list],
            breaks: list[Break], assessment: str | None,
            today: date | None = None) -> dict:
    """A subject's calendar: what is on, what is next, and where the pace lands."""
    today = today or date.today()
    days = days_of(unit)
    done = [
        as_date(session.get("happened_on"))
        for sessions in taught.values()
        for session in sessions
    ]
    taught_on = sorted(d for d in done if d)
    approved = [w for w in weeks if w.get("approved")]
    remaining = max(0, len(approved) - len(taught))
    speed = pace(taught_on, remaining, breaks, days, today)
    nxt = next_day(days, breaks, today)
    return {
        "days": days,
        "starts_on": str(as_date(unit.get("starts_on")) or "") or None,
        "on_today": on_today(days, breaks, today),
        "resting": resting(today, breaks),
        "next_on": str(nxt) if nxt else None,
        "due": due_week(weeks, taught, assessment),
        "taught": len(taught),
        "remaining": remaining,
        # None until there is enough taught to measure. The interface says it
        # does not know yet rather than drawing a line through two points.
        "pace": (
            {
                "weeks_taught": speed.weeks_taught,
                "calendar_weeks": speed.calendar_weeks,
                "rate": round(speed.rate, 2),
                "finishing": str(speed.finishing) if speed.finishing else None,
            }
            if speed.known and speed.rate is not None
            else None
        ),
    }
