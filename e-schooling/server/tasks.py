"""The queue for the long-running work.

Sequencing a syllabus takes nine minutes and generating a week's material takes
several more. Making an HTTP request wait that long is not an option: the browser
cuts it off, the user cannot tell whether it is still alive, and retrying doubles
the work. So the request queues and returns an identifier, and the screen polls
for it.

**How many at a time depends on where the models are**, and the reason is
measured. With local models it is one: they share the laptop's GPU and in
parallel they knock each other over — one falls back to CPU, takes twenty times
longer and ends up returning 502. That happened repeatedly, and it is the same
reason the inherited worker runs with `--max-tasks 1`.

With a hosted provider there is no GPU to share, so the ceiling moves to three.
Not “as many as fit”: three is what a single family asks for at once, it lets
the folder watcher's ingest run beside a generation, and it is bounded, so a bug
cannot open fifty concurrent calls against an endpoint that bills per token.

The queue lives in this process. That is honest enough for a phase of local
reading and writing, and it has a consequence worth saying out loud: if the
service restarts, whatever was running dies. That is why tasks left half-done are
marked failed on startup, instead of spinning at "running" forever — which is
exactly the failure of the inherited job system.

**And it is why there must be exactly one of this process.** `rescue_orphans()`
closes every row that is queued or running, with no owner filter, because with
one process everything in that state really was killed by the restart. With two,
it would be marking a live process's work as failed. So: a single container,
`restart: always`, and no rolling deploys. Written here because that constraint
is invisible from anywhere else, and the day somebody scales this horizontally
it will look like a free win.
"""

from __future__ import annotations

import os
import sys
import threading
import traceback
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Callable

sys.path.insert(0, str(Path(__file__).parent.parent / "tools"))
from migrate import rows  # noqa: E402
from what_went_wrong import plainly  # noqa: E402


def _how_many() -> int:
    """How many jobs may run at once. One locally, three when hosted.

    Defaulting by provider rather than by a flag somebody has to remember means
    the same code is correct on both machines — which is the whole justification
    for having a local mode at all.
    """
    import models

    asked = os.environ.get("ESCHOOLING_MAX_TASKS", "").strip()
    if asked.isdigit() and int(asked) > 0:
        return int(asked)
    return 1 if models.LOCAL else 3


MAX_TASKS = _how_many()

_queue = ThreadPoolExecutor(max_workers=MAX_TASKS, thread_name_prefix="eschooling-task")

#: Tasks that have been asked to stop, in this process.
#:
#: In memory and not in the row, because it is a signal to a thread that is
#: running *here*. The row carries the state so a screen can show it; this is
#: what the thread actually reads. A restart loses both, and `rescue_orphans`
#: closes what the restart killed.
_stopping: set[str] = set()


class Cancelled(Exception):
    """Raised inside a job when somebody asked it to stop.

    A Python thread cannot be killed from outside, and pretending otherwise is
    how the inherited `DELETE` ends up lying. So stopping is cooperative: every
    job reports its progress between steps, and the report is where it finds
    out. Which means **the step already running finishes first** — up to a
    couple of minutes if it is a call to the model. The interface says so.
    """
# Progress writes come from the worker thread and reads from the request
# thread. SurrealDB handles the concurrency, but the lock keeps two updates to
# the same task from stepping on each other inside this process.
_lock = threading.Lock()


def escaped(value: str) -> str:
    return str(value).replace("\\", "\\\\").replace('"', '\\"')


def create(kind: str, account: dict, heading: str, target: str | None = None) -> str:
    fields = [
        f'kind = "{escaped(kind)}"',
        f"account = {account['id']}",
        f'title = "{escaped(heading)}"',
        'state = "queued"',
    ]
    if target:
        fields.append(f'target = "{escaped(target)}"')
    return str(rows(f"CREATE eschooling_task SET {', '.join(fields)};")[0]["id"])


def _update(task_id: str, **fields) -> None:
    parts = []
    for key, value in fields.items():
        if value is None:
            parts.append(f"{key} = NONE")
        elif isinstance(value, bool):
            parts.append(f"{key} = {str(value).lower()}")
        elif isinstance(value, int):
            parts.append(f"{key} = {value}")
        else:
            parts.append(f'{key} = "{escaped(value)}"')
    with _lock:
        rows(f"UPDATE {task_id} SET {', '.join(parts)};")


def reporter(task_id: str) -> Callable[..., None]:
    """The `progress.py` channel, writing to the table instead of the console."""

    def report(message: str, done: int | None = None, total: int | None = None) -> None:
        # The one place a job finds out. Raised before the progress is written,
        # so the last thing the screen shows is where it actually got to.
        if task_id in _stopping:
            raise Cancelled(message.strip()[:200])
        fields: dict = {"message": message.strip()[:300]}
        if done is not None:
            fields["done"] = done
        if total is not None:
            fields["total"] = total
        _update(task_id, **fields)

    return report


def launch(task_id: str, job: Callable[[Callable[..., None]], dict]) -> None:
    """Queues a job. It takes the reporter and returns a summary."""

    def run() -> None:
        # Asked to stop while it was still queued: it never runs at all, which
        # is the one case where stopping is instant and complete.
        if task_id in _stopping:
            _stopping.discard(task_id)
            _update(task_id, state="stopped",
                    message="Stopped before it started. Nothing was made.")
            return
        _update(task_id, state="running", error=None)
        try:
            summary = job(reporter(task_id))
        except Cancelled as where:
            # Not a failure. Whatever it had already written stays written —
            # three weeks of material is three weeks of material — and the
            # message says where it got to rather than pretending it undid
            # anything.
            _update(
                task_id,
                state="stopped",
                message=f"Stopped at: {where}"[:300] if str(where) else "Stopped.",
            )
            return
        # BaseException and not Exception, and it is not paranoia: the tools
        # were born as terminal programs and report a foreseeable failure with
        # `raise SystemExit("message")`, which does NOT inherit from Exception.
        # With an `except Exception` the task sat at "running" forever and the
        # screen waited for an ending that was not coming — exactly the failure
        # of the inherited job system that this table exists to avoid.
        except BaseException as e:  # noqa: BLE001
            # The full detail goes to the service log; only the message goes
            # to the browser. A traceback on screen helps nobody and can give
            # away server paths.
            traceback.print_exc()
            # Translated before it is saved, because what is saved is what the
            # family reads. “<urlopen error [Errno 61] Connection refused>” is
            # true and of no use at all: it does not say there is a model, or
            # that it is not running, or what to type to start it.
            _update(task_id, state="failed", error=plainly(e)[:300])
            return
        finally:
            # Whatever happened, this task is no longer waiting to be stopped.
            # Left behind, the id would stop a *later* task that reused it.
            _stopping.discard(task_id)
        done = summary.get("done") if isinstance(summary, dict) else None
        _update(
            task_id,
            state="finished",
            message=_summarize(summary),
            **({"done": done} if isinstance(done, int) else {}),
        )

    _queue.submit(run)


def stop(task_id: str) -> dict:
    """Asks a task to stop, and says what that actually means for it.

    Four different answers, because they are four different things and rolling
    them into "cancelled" is what makes a stop button untrustworthy:

    * **queued** — it never runs. Stopped, complete, nothing made.
    * **running** — it stops at its next step. The step in flight finishes
      first, and if that step is a call to the model it is a minute or two.
      Whatever was already written stays written.
    * **already over** — nothing to do, and saying "cancelled" would be a lie
      about work that is finished.
    * **gone** — no such task.
    """
    found = rows(f"SELECT state FROM {task_id};")
    if not found:
        return {"stopping": False, "why": "no such task"}
    state = found[0].get("state")
    if state in ("finished", "failed", "stopped"):
        return {"stopping": False, "state": state, "why": "it is already over"}

    _stopping.add(task_id)
    if state == "queued":
        # It has not started, so nothing has to notice: the queued check in
        # `run` will see the flag before doing any work.
        _update(task_id, state="stopping",
                message="Stopping. It had not started.")
        return {"stopping": True, "state": "queued"}

    _update(task_id, state="stopping",
            message="Stopping. The step it is on has to finish first.")
    return {"stopping": True, "state": "running"}


def sweep_sessions() -> int:
    """Deletes the sessions that have already expired. Returns how many.

    It is not security: `account_of` filters by `expires > time::now()`, so an
    expired one opens nothing. It is that **nothing prunes them**. Every sign-in
    leaves a row and none of them ever goes away, so the table grows from a floor
    that only rises.

    It showed up by counting: seventeen sessions six days into the project, none
    of them expired yet because a session lasts thirty days. In other words,
    nothing broken today, and a table that from next month on only accumulates.

    Here and not in a cron job because startup is when what was left half-done is
    already being cleaned up, and one more cleanup costs nothing.
    """
    return len(rows("DELETE eschooling_session WHERE expires <= time::now() RETURN BEFORE;"))


def _summarize(summary: dict | None) -> str:
    if not isinstance(summary, dict):
        return "Done."
    parts = [f"{k}: {v}" for k, v in summary.items() if isinstance(v, (int, str)) and v]
    return "Done. " + " · ".join(parts) if parts else "Done."


def find(task_id: str, account: dict | None = None) -> dict | None:
    """One task. With `account`, only if it belongs to them.

    The title carries a subject's name, so somebody else's task is somebody
    else's information even if nothing can be done with it.
    """
    records = rows(f"SELECT * FROM {task_id};")
    if not records:
        return None
    if account and str(records[0].get("account")) != str(account["id"]):
        return None
    t = records[0]
    return {
        "id": str(t["id"]),
        "kind": t.get("kind"),
        "heading": t.get("title"),
        "state": t.get("state"),
        "done": t.get("done") or 0,
        "total": t.get("total") or 0,
        "message": t.get("message"),
        "error": t.get("error"),
        "objective": t.get("target"),
        "created": str(t.get("created") or ""),
    }


def of_the_account(account: dict, limit: int = 20) -> list[dict]:
    records = rows(
        f"SELECT * FROM eschooling_task WHERE account = {account['id']} "
        f"ORDER BY created DESC LIMIT {int(limit)};"
    )
    return [find(str(row["id"])) or {} for row in records]


def rescue_orphans() -> int:
    """On startup, closes whatever was left half-done by the last restart.

    Without this, an interrupted task sits at "running" forever and the screen
    waits for an ending that is not coming.
    """
    open_rows = rows(
        "SELECT id FROM eschooling_task WHERE state IN "
        # `stopping` too: the flag that would have stopped it lived in the
        # process that just died, so the row is as orphaned as a running one.
        # `en_cola` and `corriendo` are the queued and running states from before
        # the product turned English-native, which an older database may hold.
        "['queued', 'running', 'stopping', 'en_cola', 'corriendo'];"  # english-guard: allow
    )
    for t in open_rows:
        _update(
            str(t["id"]),
            state="failed",
            error="The service restarted while this was running. Start it again.",
        )
    return len(open_rows)
