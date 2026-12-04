"""Parent-rated retrieval practice, scheduled without holding up the course."""

from __future__ import annotations

from datetime import date, datetime, time, timedelta, timezone

from migrate import record_id, rows, sql

OUTCOMES = {"independent", "prompted", "not_yet"}
INTERVALS = (7, 14, 28)


def as_utc(value: datetime | date | str | None) -> datetime:
    if isinstance(value, datetime):
        parsed = value
    elif isinstance(value, date):
        parsed = datetime.combine(value, time.min)
    elif value:
        text = str(value).replace("Z", "+00:00")
        parsed = datetime.fromisoformat(text)
    else:
        parsed = datetime.now(timezone.utc)
    return parsed.replace(tzinfo=timezone.utc) if parsed.tzinfo is None else parsed.astimezone(timezone.utc)


def next_interval(current: int, outcome: str) -> int:
    """Independent recall advances; a cue holds; not yet restarts at one week."""
    if outcome not in OUTCOMES:
        raise ValueError("unknown review outcome")
    if outcome == "not_yet":
        return 7
    if outcome == "prompted":
        return current if current in INTERVALS else 7
    if current == 7:
        return 14
    if current == 14:
        return 28
    return 28


def public(row: dict, *, now: datetime | None = None) -> dict:
    due_at = as_utc(row["next_due_at"])
    return {
        "interval_days": int(row.get("interval_days") or 7),
        "next_due_at": due_at.isoformat().replace("+00:00", "Z"),
        "due": due_at <= (now or datetime.now(timezone.utc)),
        "last_reviewed_at": (
            as_utc(row["last_reviewed_at"]).isoformat().replace("+00:00", "Z")
            if row.get("last_reviewed_at") else None
        ),
        "last_outcome": row.get("last_outcome"),
    }


def for_week(week_id: str, student_id: str) -> dict | None:
    week_id, student_id = record_id(week_id), record_id(student_id)
    found = rows(
        "SELECT * FROM spaced_review "
        f"WHERE week = {week_id} AND student_profile = {student_id} LIMIT 1;"
    )
    return found[0] if found else None


def for_unit(unit_id: str) -> dict[int, dict]:
    unit_id = record_id(unit_id)
    found = rows(
        "SELECT *, week.week AS number FROM spaced_review "
        f"WHERE week.unit = {unit_id} ORDER BY next_due_at;"
    )
    return {int(row["number"]): public(row) for row in found}


def ensure_schedule(
    week_id: str,
    student_id: str,
    completed_at: datetime | date | str | None = None,
) -> dict:
    """Create the initial seven-day review once, from a new completion event."""
    week_id, student_id = record_id(week_id), record_id(student_id)
    current = for_week(week_id, student_id)
    if current:
        return public(current)
    due = as_utc(completed_at) + timedelta(days=7)
    literal = due.isoformat().replace("+00:00", "Z")
    rows(
        "CREATE spaced_review SET "
        f"week = {week_id}, student_profile = {student_id}, interval_days = 7, "
        f'next_due_at = d"{literal}";'
    )
    created = for_week(week_id, student_id)
    return public(created) if created else {
        "interval_days": 7,
        "next_due_at": literal,
        "due": False,
        "last_reviewed_at": None,
        "last_outcome": None,
    }


def record_outcome(
    week_id: str,
    student_id: str,
    outcome: str,
    *,
    now: datetime | None = None,
) -> dict | None:
    """Record only the parent's signal; the child supplies no written answer."""
    if outcome not in OUTCOMES:
        raise ValueError("unknown review outcome")
    current = for_week(week_id, student_id)
    if not current:
        return None
    interval = next_interval(int(current.get("interval_days") or 7), outcome)
    reviewed_at = as_utc(now)
    due = reviewed_at + timedelta(days=interval)
    row_id = record_id(str(current["id"]))
    due_literal = due.isoformat().replace("+00:00", "Z")
    sql(
        f'UPDATE {row_id} SET interval_days = {interval}, '
        f'next_due_at = d"{due_literal}", last_reviewed_at = time::now(), '
        f'last_outcome = "{outcome}", updated = time::now();'
    )
    updated = for_week(week_id, student_id)
    return public(updated, now=reviewed_at) if updated else None
