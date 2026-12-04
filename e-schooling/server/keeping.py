"""The backup, made on its own and checked, without anybody having to remember.

`backup.py` knows how to make a backup and verify it by restoring it into a
throwaway namespace. What was missing was anything that ran it: the latest backup
of this installation existed because somebody launched it by hand one day.
`doctor.py` warns when it is more than thirty days old — but warning is not
making one, and the warning reaches whoever is already looking.

**A backup that depends on somebody remembering is a backup that does not
exist**, and that is discovered on the day it is needed. So this makes it on its
own, with the same shape as the folder watcher: a thread, an interval, and
silence except when there is something to say.

Three decisions that are not obvious:

  * **It always verifies**, importing the dump into a throwaway namespace and
    comparing eleven table counts. An unverified backup is a folder with files
    in it, which is not the same thing. It costs about thirty seconds.
  * **It never deletes the last good one.** It prunes only when at least one
    verified backup newer than the one being removed is left. A delete that can
    leave you with none is worse than not pruning.
  * **Where they are kept is not this file's business.** It comes from
    `ESCHOOLING_BACKUPS`, which since P0 can point at an external disk, a synced
    folder or another volume. A backup on the same disk as the database protects
    against a deletion, not against a disk failure.
"""

from __future__ import annotations

import os
import sys
import threading
import traceback
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "tools"))
import backup  # noqa: E402

#: How many days apart. Zero turns it off.
#:
#: Seven and not one: a family's material changes over weeks, not hours, and a
#: daily 31 MB backup fills the disk with thirty versions of the same thing.
#: Seven and not thirty because losing a month of work does hurt.
DAYS = int(os.environ.get("ESCHOOLING_BACKUP_DAYS", "7") or 0)

#: How many are kept. Four weeks of history for about 124 MB.
KEEP = max(1, int(os.environ.get("ESCHOOLING_BACKUP_KEEP", "4") or 4))

#: How often the thread wakes up to see whether one is due. It is not the
#: interval between backups: it is how often the question is asked, and asking
#: is cheap.
CHECK_HOURS = 6

_stop = threading.Event()
_thread: threading.Thread | None = None


def _say(message: str) -> None:
    """Print, and actually print.

    The service's output is a file, so it is block-buffered: a `print` from a
    thread that speaks once a week sits in the buffer until something else fills
    it. The folder watcher found this out the hard way.
    """
    print(message, flush=True)


def when(folder: Path) -> datetime | None:
    """When that backup was made, **and only if it is verified**.

    An unverified one counts as nonexistent when deciding whether another is due:
    that is exactly the case where making a new one is needed most.
    """
    manifest = folder / "manifest.json"
    if not manifest.is_file():
        return None
    try:
        import json

        data = json.loads(manifest.read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001 - an unreadable manifest is a backup that does not count
        return None
    if not data.get("checked"):
        return None
    try:
        return datetime.fromisoformat(str(data["made"]))
    except Exception:  # noqa: BLE001
        return None


def verified(where: Path) -> list[tuple[datetime, Path]]:
    """The verified backups there are, newest first."""
    if not where.is_dir():
        return []
    found = []
    for folder in where.iterdir():
        made = when(folder) if folder.is_dir() else None
        if made:
            found.append((made, folder))
    return sorted(found, reverse=True)


def due(where: Path, now: datetime | None = None) -> bool:
    """Whether a backup is due: none is verified, or the latest is already days old."""
    if DAYS <= 0:
        return False
    found = verified(where)
    if not found:
        return True
    now = now or datetime.now(timezone.utc)
    latest = found[0][0]
    if latest.tzinfo is None:
        latest = latest.replace(tzinfo=timezone.utc)
    return (now - latest).days >= DAYS


def prune(where: Path, keep: int = KEEP, say=_say) -> int:
    """Deletes the verified backups that are surplus, **never the last good one**.

    The guard that matters: only what has at least `keep` newer verified backups
    ahead of it gets deleted. If something went wrong and only one good one is
    left, this touches nothing — a delete that can leave you with no backup at all
    is worse than a full disk, because a full disk is something you see coming.

    What is not verified is not touched either: it may be a backup still halfway
    through, and deciding that is not a prune's business.
    """
    found = verified(where)
    if len(found) <= keep:
        return 0
    import shutil

    removed = 0
    for _, folder in found[keep:]:
        try:
            shutil.rmtree(folder)
            removed += 1
        except OSError as e:
            say(f"  could not delete backup {folder.name}: {e}")
    if removed:
        say(f"  {removed} old backup(s) removed; {keep} remain")
    return removed


def once(where: Path | None = None, say=_say) -> bool:
    """One pass: if one is due, it makes the backup, verifies it and prunes. Returns whether it made one."""
    where = where or backup.BACKUPS
    if not due(where):
        return False
    say("  automatic backup: starting")
    made = backup.make(where, say=lambda m, *a, **k: None)
    if not backup.check(made, say=lambda m, *a, **k: None):
        # No pruning. With a backup that could not be verified, the last thing
        # you want is to touch the ones that were.
        say(f"  WARNING: backup {made.name} could not be verified. Nothing was pruned.")
        return False
    say(f"  backup made and verified: {made.name}")
    prune(where, say=say)
    return True


def _loop() -> None:
    while not _stop.is_set():
        try:
            once()
        except Exception:  # noqa: BLE001 - one failure must not kill the thread
            # A backup that fails is a problem; a dead thread means it is never
            # tried again, which is worse and invisible besides.
            _say("  the automatic backup failed:")
            traceback.print_exc()
        _stop.wait(CHECK_HOURS * 3600)


def start(say=_say) -> bool:
    """Starts the thread, if it is turned on. Idempotent."""
    global _thread
    if DAYS <= 0 or _thread is not None:
        return False
    _stop.clear()
    _thread = threading.Thread(target=_loop, name="eschooling-backup", daemon=True)
    _thread.start()
    say(f"  automatic backup every {DAYS} days, keeping {KEEP}")
    return True


def stop() -> None:
    global _thread
    _stop.set()
    _thread = None
