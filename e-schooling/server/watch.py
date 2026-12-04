"""Looking at the watched folders now and then, and mostly doing nothing.

[ADR 025](../decisions/025-the-folder-the-family-already-has.md) said there would
be no watcher, and gave a reason worth keeping: “a daemon that ingests without
anyone asking is what would transcribe an audiobook library at three in the
morning”. That objection is answered rather than ignored:

  * it is **opt-in per subject**. A folder gets watched because an adult chose
    that folder for that subject and left the switch on.
  * the **cloud-only files are still left alone**, which is the half that would
    have downloaded the library. Watching does not change that rule; it inherits
    it from the same walk.
  * and there is only ever **one thing running**, because everything goes
    through the same single-threaded queue as the guides.

The design problem is not the scanning, it is the noise. A watcher that queued a
task every quarter of an hour would fill the family's task list with “Done.
already there: 12” and make it useless for the one time something did happen.
So the cheap question — is there anything new? — is asked outside the queue, and
a task is created **only when the answer is yes**. On the folder this was written
against that question costs 0.28 s.

The interval is `ESCHOOLING_WATCH_MINUTES`, and zero turns the whole thing off.
"""

from __future__ import annotations

import os
import sys
import threading
import traceback
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "tools"))
sys.path.insert(0, str(Path(__file__).parent))
import ingest_folder  # noqa: E402
import product  # noqa: E402
import tasks  # noqa: E402
from migrate import rows, sql  # noqa: E402

#: How often to look. Fifteen minutes is not a compromise between fast and
#: cheap — looking is cheap either way — it is a guess at how soon a family
#: wants a file they just dropped in to appear. Zero turns it off.
MINUTES = int(os.environ.get("ESCHOOLING_WATCH_MINUTES", "15") or 0)

#: A folder that is not there is usually a Drive that has not mounted yet, and
#: it will not have mounted in fifteen minutes either. Said once per run of the
#: service rather than four times an hour, forever.
_complained: set[str] = set()

_stop = threading.Event()
_thread: threading.Thread | None = None


def _say(message: str) -> None:
    """Print, and actually print.

    The service's stdout is a file, so it is block-buffered: a plain `print`
    from a thread that speaks once an hour sits in a 4 KB buffer until something
    else fills it. Found by running this — the watcher worked perfectly and its
    only visible output never reached the log, which for a background thread is
    the same as not working.
    """
    print(message, flush=True)


def watched() -> list[dict]:
    """The subjects with a folder and the switch left on, each with its account.

    The account comes along because a task belongs to one — it is what the
    family's task list is filtered by, so a task created without it would be
    invisible to the very people it was made for.
    """
    units = rows(
        "SELECT id, subject, notebook, folder, "
        "student_profile.guardian AS guardian FROM curriculum_unit "
        "WHERE watch_folder = true AND folder != NONE;"
    )
    if not units:
        return []
    accounts = {
        str(row["guardian"]): str(row["id"])
        for row in rows("SELECT id, guardian FROM family_account WHERE guardian != NONE;")
    }
    out = []
    for unit in units:
        account = accounts.get(str(unit.get("guardian") or ""))
        if account:
            out.append({**unit, "account": account})
    return out


def busy(unit_id: str) -> bool:
    """Whether this subject already has material work queued or running.

    Without this a folder whose first scan is a three-hour audiobook would have
    a second scan queued behind it fifteen minutes later, and a third after
    that, all of them about to find the same file.
    """
    found = rows(
        f'SELECT id FROM eschooling_task WHERE target = "{unit_id}" '
        'AND kind = "material" AND (state = "queued" OR state = "running") '
        "LIMIT 1;"
    )
    return bool(found)


def look_once(say=_say) -> int:
    """One pass over every watched folder. Returns how many scans it started."""
    started = 0
    for unit in watched():
        unit_id = str(unit["id"])
        relative = str(unit.get("folder") or "")
        try:
            folder = product.folder_under_root(relative)
        except Exception:  # noqa: BLE001 - a bad path must not stop the others
            if unit_id not in _complained:
                _complained.add(unit_id)
                say(f"  watch: “{relative}” is not there; leaving it alone")
            continue
        _complained.discard(unit_id)
        if busy(unit_id):
            continue

        fresh = ingest_folder.what_is_new(folder, str(unit["notebook"]))
        # Written whether or not anything was found: it is the difference
        # between “nothing came in” and “nobody looked”, and only one of those
        # is a reason for a family to go and check the folder themselves.
        sql(f"UPDATE {unit_id} SET folder_scanned = time::now();")
        if not fresh:
            continue

        task = tasks.create(
            "material",
            {"id": unit["account"]},
            f"{len(fresh)} new in “{relative}” for “{unit.get('subject')}”",
            target=unit_id,
        )
        notebook = str(unit["notebook"])

        def job(report, files=fresh, into=notebook) -> dict:
            # Bound as defaults on purpose: the loop rebinds `fresh` and
            # `notebook` before the queue gets round to running this, and a
            # closure over the loop variables would scan the last folder twice.
            return product.folder_result(
                ingest_folder.ingest_files(files, into, report=report)
            )

        tasks.launch(task, job)
        started += 1
        say(f"  watch: {len(fresh)} new file(s) in “{relative}”")
    return started


def _loop() -> None:
    while not _stop.wait(MINUTES * 60):
        try:
            look_once()
        except Exception:  # noqa: BLE001 - the watcher must outlive one bad pass
            traceback.print_exc()


def start(say=_say) -> bool:
    """Starts the watcher, if it is turned on. Idempotent."""
    global _thread
    if MINUTES <= 0 or _thread is not None:
        return False
    if not product.ROOT:
        # No root, no folders, nothing to watch. Silent: a household that has
        # not configured one has not asked for this.
        return False
    _stop.clear()
    _thread = threading.Thread(target=_loop, name="eschooling-watch", daemon=True)
    _thread.start()
    say(f"  watching the chosen folders every {MINUTES} minutes")
    return True


def stop() -> None:
    global _thread
    _stop.set()
    _thread = None
