"""The guards on the one thing the child is allowed to write.

Marking a week done is the first write the child surface has ever had, and the
child authenticates with a secret in a URL — not a password. So the interesting
question is never "does it save", it is "what does it refuse".

The database is stubbed rather than run. What is worth testing here is the
decision logic: that a lookup returning nothing becomes a 404 rather than a
create, that a malformed identifier never reaches a query, and that marking the
same week twice does not invent a second session. Whether SurrealDB honours
`unit.student_profile = ...` is not a question these tests can answer, and
pretending otherwise would be the kind of test that passes with the code broken —
that one is verified against the running stack.
"""

import pytest
import sessions
from fastapi import HTTPException


class Fake:
    """Stands in for the database, and records what it was asked."""

    def __init__(self, answers=None):
        self.answers = list(answers or [])
        self.queries = []

    def rows(self, query):
        self.queries.append(query)
        return self.answers.pop(0) if self.answers else []

    def sql(self, query):
        self.queries.append(query)
        return []


@pytest.fixture
def fake(monkeypatch):
    f = Fake()
    monkeypatch.setattr(sessions, "rows", f.rows)
    monkeypatch.setattr(sessions, "sql", f.sql)
    return f


STUDENT = {"id": "student_profile:abc123"}
UNIT = "gvxwp5dw6fro23g20d68"


def test_a_week_that_is_not_theirs_is_refused(fake):
    """The lookup asks for ownership and approval at once; nothing comes back.

    The failure this prevents is the tempting shape: look the week up, then check
    who it belongs to. Two steps answer differently for "does not exist" and "not
    yours", and that difference confirms another family's week exists.
    """
    fake.answers = [[]]
    with pytest.raises(HTTPException) as e:
        sessions.mark_done(STUDENT, UNIT, 1)
    assert e.value.status_code == 404
    assert e.value.detail == "not found"
    # And nothing was written.
    assert not any("CREATE" in q or "UPDATE" in q for q in fake.queries)


def test_the_lookup_demands_ownership_and_approval(fake):
    """Both conditions travel in the query, not in Python after it."""
    fake.answers = [[]]
    with pytest.raises(HTTPException):
        sessions.mark_done(STUDENT, UNIT, 1)
    (query,) = fake.queries
    assert "approved = true" in query
    assert f"unit.student_profile = {STUDENT['id']}" in query


def test_an_identifier_that_is_not_one_never_reaches_a_query(fake):
    """A RecordID is not quoted in SurrealQL, so escaping quotes protects nothing.

    `student_profile:x; DELETE curriculum_week;` in the URL would run in full.
    """
    with pytest.raises(HTTPException) as e:
        sessions.mark_done(STUDENT, "x; DELETE curriculum_week", 1)
    assert e.value.status_code == 404
    assert fake.queries == []


def test_an_unknown_part_is_refused(fake):
    with pytest.raises(HTTPException) as e:
        sessions.mark_done(STUDENT, UNIT, 1, part="homework")
    assert e.value.status_code == 400
    assert fake.queries == []


def test_marking_twice_does_not_invent_a_second_session(fake):
    """A week is not one sitting, and two marks are not two sessions.

    A child who reads the story on Monday and answers the questions on Tuesday
    has done one week. The second mark updates the first session.
    """
    week = {"id": "curriculum_week:w1"}
    open_one = {"id": "learning_session:s1", "parts": ["story"]}
    fake.answers = [
        [week],       # the week lookup
        [open_one],   # a session is already open
        [{**open_one, "parts": ["quiz", "story"], "week": "curriculum_week:w1",
          "student_profile": STUDENT["id"]}],
    ]
    out = sessions.mark_done(STUDENT, UNIT, 1, part="quiz")

    assert not any(q.startswith("CREATE learning_session") for q in fake.queries)
    (update,) = [q for q in fake.queries if q.startswith("UPDATE learning_session")]
    # Merged, sorted, no duplicates.
    assert '["quiz", "story"]' in update
    assert sorted(out["parts"]) == ["quiz", "story"]


def test_the_first_mark_creates_one_session(fake):
    week = {"id": "curriculum_week:w1"}
    fake.answers = [
        [week],
        [],  # nothing open yet
        [{"id": "learning_session:s1", "week": "curriculum_week:w1",
          "student_profile": STUDENT["id"], "parts": ["story"], "logged_by": "child"}],
    ]
    out = sessions.mark_done(STUDENT, UNIT, 1, part="story")
    (create,) = [q for q in fake.queries if q.startswith("CREATE learning_session")]
    assert 'logged_by = "child"' in create
    assert out["logged_by"] == "child"


def test_a_session_never_carries_an_invented_minute_count(fake, monkeypatch):
    """Minutes stay empty unless a person fills them in.

    The teaching guide carries its own per-step estimates and adding them up
    would be easy. It would also be a guess wearing the clothes of a
    measurement, in a document a family may have to defend.
    """
    monkeypatch.setattr(sessions.spaced_recall, "ensure_schedule", lambda *_args, **_kwargs: None)
    week = {"id": "curriculum_week:w1"}
    fake.answers = [
        [week], [],
        [{"id": "learning_session:s1", "week": "curriculum_week:w1",
          "student_profile": STUDENT["id"], "parts": [], "logged_by": "child"}],
    ]
    out = sessions.mark_done(STUDENT, UNIT, 1)
    assert out["minutes"] is None
    assert not any("minutes" in q for q in fake.queries)


def test_string_literals_are_escaped():
    assert sessions.escaped('a"b') == 'a\\"b'
    assert sessions.escaped("a\\b") == "a\\\\b"


def test_every_format_a_child_can_be_given_is_a_part_they_can_record():
    """The list used to be written out by hand, and went stale.

    Narration arrived, the list did not learn about it, and an adult recording
    "we did the narration" got a 400 with nothing to explain it. Deriving it is
    what keeps the next format from doing the same.
    """
    import formats

    for key in formats.MATERIALS:
        assert key in sessions.PARTS
    # The adult's own guide counts as something that got done, too.
    assert "guide" in sessions.PARTS
    assert len(sessions.PARTS) == len(set(sessions.PARTS))
