"""Parent-rated retrieval intervals stay simple and never hold up a course."""

import re
from datetime import datetime, timedelta, timezone

import app
import sequence_curriculum
import spaced_recall
from fastapi.testclient import TestClient


def test_independent_recall_advances_through_seven_fourteen_and_twenty_eight_days():
    assert spaced_recall.next_interval(7, "independent") == 14
    assert spaced_recall.next_interval(14, "independent") == 28
    assert spaced_recall.next_interval(28, "independent") == 28


def test_a_hint_holds_the_interval_and_not_yet_restarts_at_seven_days():
    for days in (7, 14, 28):
        assert spaced_recall.next_interval(days, "prompted") == days
    assert spaced_recall.next_interval(28, "not_yet") == 7


def test_first_schedule_is_seven_days_after_completion(monkeypatch):
    completion = "2026-01-03T09:30:00Z"
    created = []
    found = iter((None, {
        "id": "spaced_review:week_one",
        "interval_days": 7,
        "next_due_at": "2026-01-10T09:30:00Z",
        "last_reviewed_at": None,
        "last_outcome": None,
    }))
    monkeypatch.setattr(spaced_recall, "for_week", lambda *_: next(found))
    monkeypatch.setattr(spaced_recall, "rows", lambda query: created.append(query) or [])

    result = spaced_recall.ensure_schedule(
        "curriculum_week:week_one", "student_profile:child_one", completion,
    )

    assert 'next_due_at = d"2026-01-10T09:30:00Z"' in created[0]
    assert result["next_due_at"] == "2026-01-10T09:30:00Z"
    assert result["interval_days"] == 7


def test_outcome_updates_move_due_date_and_late_reviews_stay_available(monkeypatch):
    due = datetime(2026, 2, 1, 9, tzinfo=timezone.utc)
    row = {
        "id": "spaced_review:week_one",
        "interval_days": 7,
        "next_due_at": due.isoformat().replace("+00:00", "Z"),
        "last_reviewed_at": None,
        "last_outcome": None,
    }

    def apply(query):
        row["interval_days"] = int(re.search(r"interval_days = (\d+)", query).group(1))
        row["next_due_at"] = re.search(r'next_due_at = d"([^"]+)"', query).group(1)
        row["last_outcome"] = re.search(r'last_outcome = "([^"]+)"', query).group(1)
        return []

    monkeypatch.setattr(spaced_recall, "for_week", lambda *_: row)
    monkeypatch.setattr(spaced_recall, "sql", apply)

    current = due
    for expected_interval in (14, 28, 28):
        result = spaced_recall.record_outcome(
            "curriculum_week:week_one", "student_profile:child_one", "independent", now=current,
        )
        current += timedelta(days=expected_interval)
        assert row["interval_days"] == expected_interval
        assert datetime.fromisoformat(row["next_due_at"].replace("Z", "+00:00")) == current
        assert result["last_outcome"] == "independent"

    spaced_recall.record_outcome(
        "curriculum_week:week_one", "student_profile:child_one", "prompted", now=current,
    )
    assert row["interval_days"] == 28
    spaced_recall.record_outcome(
        "curriculum_week:week_one", "student_profile:child_one", "not_yet", now=current,
    )
    assert row["interval_days"] == 7

    late = spaced_recall.public(row, now=current + timedelta(days=365))
    assert late["due"] is True
    assert late["interval_days"] == 7


def test_resequencing_keeps_unchanged_review_and_resets_only_changed_or_removed_weeks(
    monkeypatch,
):
    old = [
        {"id": "curriculum_week:one", "week": 1, "source": "source:a", "objective": "same"},
        {"id": "curriculum_week:two", "week": 2, "source": "source:b", "objective": "old goal"},
        {"id": "curriculum_week:four", "week": 4, "source": "source:d", "objective": "removed"},
    ]
    queries = []
    monkeypatch.setattr(
        sequence_curriculum, "rows",
        lambda query: old if query.startswith("SELECT * FROM curriculum_week") else [],
    )
    monkeypatch.setattr(sequence_curriculum, "sql", lambda query: queries.append(query) or [])
    supported = {
        "status": "supported", "mark": "[p. 1]", "quote": "A verified local quotation.",
        "explanation": "The source teaches the goal.",
    }
    plan = [
        {"week": 1, "source": {"id": "source:a"}, "objective": "same", "builds_on": [], "source_fit": supported},
        {"week": 2, "source": {"id": "source:b"}, "objective": "new goal", "builds_on": [], "source_fit": supported},
        {"week": 3, "source": {"id": "source:c"}, "objective": "new week", "builds_on": [], "source_fit": supported},
    ]

    sequence_curriculum.store("curriculum_unit:unit_one", plan, "A rationale")

    deletions = [query for query in queries if query.startswith("DELETE spaced_review")]
    assert len(deletions) == 2
    assert any("curriculum_week:two" in query for query in deletions)
    assert any("curriculum_week:four" in query for query in deletions)
    assert not any("curriculum_week:one" in query for query in deletions)


def test_preexisting_sessions_are_not_backfilled_by_the_review_migration():
    from pathlib import Path

    root = Path(__file__).resolve().parents[2]
    migration = (root / "e-schooling/schema/024-spaced-recall.surql").read_text()
    assert "CREATE spaced_review" not in migration
    assert "INSERT INTO spaced_review" not in migration
    assert "not backfilled" in migration


def test_adult_review_route_accepts_only_the_three_parent_outcomes(monkeypatch):
    account = {"id": "guardian:test"}
    monkeypatch.setitem(app.app.dependency_overrides, app.session_of, lambda: account)
    monkeypatch.setattr(
        app.product, "review_week",
        lambda _account, unit, number, outcome: {
            "unit": unit, "number": number, "outcome": outcome,
        },
    )
    client = TestClient(app.app)

    accepted = client.post(
        "/api/subjects/curriculum_unit:unit_one/week/3/review",
        json={"outcome": "prompted"},
    )
    refused = client.post(
        "/api/subjects/curriculum_unit:unit_one/week/3/review",
        json={"outcome": "child_answered_correctly"},
    )

    assert accepted.status_code == 200
    assert accepted.json()["outcome"] == "prompted"
    assert refused.status_code == 422
