"""Stopping a task, without pretending it stops instantly.

The inherited job system has a `DELETE` that claims to cancel and does not, and
this project's answer for a long time was to have no cancellation at all rather
than one that lied. That is the bar this has to clear.

A Python thread cannot be killed from outside. So stopping is cooperative — a job
finds out at its next progress report — and everything here is about being honest
about what that means:

  * a **queued** task never runs. That one is instant and complete.
  * a **running** task stops at its next step, and **the step in flight finishes
    first**. If that step is a call to the model it is a minute or two.
  * whatever it already wrote **stays written**. Three weeks of material is three
    weeks of material, and pretending to have undone it would be worse than
    keeping it.
  * a task that is **already over** is not "cancelled". Saying so would be a lie
    about work that finished.
"""

import pytest
import tasks
from tasks import Cancelled


@pytest.fixture
def fake(monkeypatch):
    """The task table, in a dict."""
    state: dict[str, dict] = {}

    def rows(query: str):
        if query.startswith("SELECT state FROM "):
            key = query[len("SELECT state FROM "):].rstrip(";")
            return [{"state": state[key]["state"]}] if key in state else []
        return []

    def update(task_id: str, **fields):
        state.setdefault(task_id, {}).update(fields)

    monkeypatch.setattr(tasks, "rows", rows)
    monkeypatch.setattr(tasks, "_update", update)
    monkeypatch.setattr(tasks, "_stopping", set())
    return state


def test_a_queued_task_never_runs_at_all(fake):
    """The one case where stopping is instant and complete."""
    fake["eschooling_task:a"] = {"state": "queued"}
    assert tasks.stop("eschooling_task:a") == {"stopping": True, "state": "queued"}
    assert fake["eschooling_task:a"]["state"] == "stopping"

    # And when its turn comes it does nothing.
    ran: list[int] = []
    run = _the_body("eschooling_task:a", lambda report: ran.append(1) or {})
    run()
    assert ran == [], "it started anyway"
    assert fake["eschooling_task:a"]["state"] == "stopped"
    assert "Nothing was made" in fake["eschooling_task:a"]["message"]


def _the_body(task_id, job):
    """`launch` without the executor, so a test can run the body itself."""
    submitted = []

    class Straight:
        def submit(self, fn):
            submitted.append(fn)

    import tasks as module

    real, module._queue = module._queue, Straight()
    try:
        module.launch(task_id, job)
    finally:
        module._queue = real
    return submitted[0]


def test_a_running_task_stops_at_its_next_step_and_keeps_what_it_made(fake):
    """The honest case, and the one the interface has to describe properly."""
    fake["eschooling_task:b"] = {"state": "running"}
    steps = []

    def job(report):
        report("week 1 of 8", 1, 8)
        steps.append(1)
        # Somebody presses stop while this step is running.
        tasks.stop("eschooling_task:b")
        report("week 2 of 8", 2, 8)      # <- finds out here
        steps.append(2)                   # never reached
        return {"weeks": 8}

    _the_body("eschooling_task:b", job)()
    assert steps == [1], "the step after the stop still ran"
    assert fake["eschooling_task:b"]["state"] == "stopped"
    # It says where it got to rather than claiming to have undone anything.
    assert "week 2 of 8" in fake["eschooling_task:b"]["message"]


def test_the_step_already_in_flight_finishes_first(fake):
    """A thread cannot be killed, and this is what that costs.

    The work between two reports runs to the end. Anything that says otherwise
    on screen is the `DELETE` this replaces.
    """
    fake["eschooling_task:c"] = {"state": "running"}
    finished_the_step = []

    def job(report):
        tasks.stop("eschooling_task:c")
        # Whatever this step was doing — a call to the model, say — runs on.
        finished_the_step.append(True)
        report("the next one")
        return {}

    _the_body("eschooling_task:c", job)()
    assert finished_the_step == [True]
    assert fake["eschooling_task:c"]["state"] == "stopped"


def test_a_task_that_is_already_over_is_not_cancelled(fake):
    """Four different answers, because they are four different things."""
    for over in ("finished", "failed", "stopped"):
        fake[f"eschooling_task:{over}"] = {"state": over}
        answer = tasks.stop(f"eschooling_task:{over}")
        assert answer["stopping"] is False
        assert answer["why"] == "it is already over"
        # And the state is left exactly as it was.
        assert fake[f"eschooling_task:{over}"]["state"] == over


def test_a_task_that_does_not_exist_says_so(fake):
    assert tasks.stop("eschooling_task:nope")["stopping"] is False


def test_a_job_that_finishes_before_it_notices_is_finished_and_not_stopped(fake):
    """If the work is done, it is done. Marking it stopped afterwards would be
    a lie in the other direction."""
    fake["eschooling_task:d"] = {"state": "running"}

    def job(report):
        report("only step")
        tasks.stop("eschooling_task:d")   # asked after the last report
        return {"weeks": 8}

    _the_body("eschooling_task:d", job)()
    assert fake["eschooling_task:d"]["state"] == "finished"


def test_the_flag_is_cleared_so_it_cannot_stop_a_later_task(fake):
    """Left behind, the id would stop whatever reused it."""
    fake["eschooling_task:e"] = {"state": "running"}

    def job(report):
        tasks.stop("eschooling_task:e")
        report("here")
        return {}

    _the_body("eschooling_task:e", job)()
    assert "eschooling_task:e" not in tasks._stopping


def test_a_failure_is_still_a_failure_and_not_a_stop(fake):
    """The two endings are different and the screen says different things."""
    fake["eschooling_task:f"] = {"state": "running"}

    def job(report):
        raise SystemExit("the source has no text")

    _the_body("eschooling_task:f", job)()
    assert fake["eschooling_task:f"]["state"] == "failed"
    assert "no text" in fake["eschooling_task:f"]["error"]


def test_cancelled_carries_where_it_got_to():
    assert str(Cancelled("week 3 of 8")) == "week 3 of 8"


def test_expired_sessions_are_pruned_on_startup(monkeypatch):
    """It is not security — `account_of` already filters by the date — it is that
    nothing prunes them: every sign-in leaves a row and none ever goes away.

    It showed up by counting: seventeen six days into the project, none of them
    expired yet because a session lasts thirty days. Nothing broken today, and a
    table that from next month on only accumulates.
    """
    asked = []
    monkeypatch.setattr(
        tasks, "rows",
        lambda query: asked.append(query) or [{"id": "eschooling_session:old"}],
    )
    assert tasks.sweep_sessions() == 1
    query = asked[0]
    assert query.startswith("DELETE eschooling_session")
    # By the date and not by “the old ones”: a twenty-nine-day-old session is
    # still that of somebody who is using the product right now.
    assert "expires <= time::now()" in query


# ======================================================================
# How many at once — P7
# ======================================================================


def test_one_at_a_time_with_local_models(monkeypatch):
    """The reason is measured and still holds.

    Local models share the laptop's GPU and in parallel they knock each other
    over: one falls back to the CPU, takes twenty times longer and ends up
    returning 502. It happened several times, and it is the same reason the
    inherited worker runs with `--max-tasks 1`.
    """
    import models
    monkeypatch.setattr(models, "LOCAL", True)
    monkeypatch.delenv("ESCHOOLING_MAX_TASKS", raising=False)
    assert tasks._how_many() == 1


def test_three_with_a_hosted_provider(monkeypatch):
    """There is no GPU to share any more, so the reason for it being one goes away.

    Three and not “as many as fit”: it is what one family asks for at once, it
    lets the watcher's ingest run alongside a generation, and it is bounded so
    that a bug cannot open fifty calls against an endpoint that bills per token.
    """
    import models
    monkeypatch.setattr(models, "LOCAL", False)
    monkeypatch.delenv("ESCHOOLING_MAX_TASKS", raising=False)
    assert tasks._how_many() == 3


def test_it_can_be_set_by_hand(monkeypatch):
    import models
    monkeypatch.setattr(models, "LOCAL", False)
    monkeypatch.setenv("ESCHOOLING_MAX_TASKS", "8")
    assert tasks._how_many() == 8


def test_a_nonsense_value_does_not_leave_the_queue_at_zero(monkeypatch):
    """Zero workers is a queue that accepts jobs and runs none of them.

    That would be worse than an error: the screen sits waiting for an ending that
    never comes, which is exactly the failure of the inherited job system.
    """
    import models
    monkeypatch.setattr(models, "LOCAL", True)
    for nonsense in ("0", "-3", "many", ""):
        monkeypatch.setenv("ESCHOOLING_MAX_TASKS", nonsense)
        assert tasks._how_many() == 1, nonsense
