"""The backup that makes itself, and the prune that could leave you with none.

`backup.py` knew how to make a backup and verify it; what was missing was
anything that ran it. The latest backup of this installation existed because
somebody launched it by hand one day, and `doctor.py` only warned after thirty
days — to whoever was already looking.

Of everything here, **the only thing that can do harm is the prune**. A backup
that is not made is a risk; a delete that leaves zero good backups is a loss.
That is why half of this file is tests that it does not delete.
"""

import json
from datetime import datetime, timedelta, timezone

import keeping
import pytest


def backup_folder(where, name, days_ago=0, checked=True):
    """A backup folder with its manifest, the way `backup.py` writes them."""
    made = datetime.now(timezone.utc) - timedelta(days=days_ago)
    folder = where / name
    folder.mkdir(parents=True)
    (folder / "manifest.json").write_text(json.dumps({
        "made": made.isoformat(),
        "checked": made.isoformat() if checked else None,
        "counts": {"source": 117},
    }), encoding="utf-8")
    return folder


# ------------------------------------------------- what counts as a backup


def test_an_unverified_backup_does_not_count(tmp_path):
    """And it is the case where making another one is needed most.

    A folder with files in it that nobody has ever restored is not a backup;
    it is a folder with files in it. Counting it would mean no longer making
    backups exactly when the last one went wrong.
    """
    backup_folder(tmp_path, "2026-09-01T00-00-00", days_ago=1, checked=False)
    assert keeping.verified(tmp_path) == []
    assert keeping.due(tmp_path) is True


def test_an_unreadable_manifest_does_not_either(tmp_path):
    broken = tmp_path / "2026-09-01T00-00-00"
    broken.mkdir()
    (broken / "manifest.json").write_text("{ this is not json", encoding="utf-8")
    assert keeping.verified(tmp_path) == []


def test_with_no_backup_at_all_one_is_due_now(tmp_path):
    assert keeping.due(tmp_path) is True


def test_with_a_recent_one_none_is_due(tmp_path):
    backup_folder(tmp_path, "recent", days_ago=1)
    assert keeping.due(tmp_path) is False


def test_with_an_old_one_one_is_due(tmp_path):
    backup_folder(tmp_path, "old", days_ago=keeping.DAYS + 1)
    assert keeping.due(tmp_path) is True


def test_turned_off_none_is_ever_due(tmp_path, monkeypatch):
    monkeypatch.setattr(keeping, "DAYS", 0)
    assert keeping.due(tmp_path) is False


# ---------------------------------------------------------------- the prune


def test_nothing_is_deleted_when_none_are_surplus(tmp_path):
    for i in range(3):
        backup_folder(tmp_path, f"c{i}", days_ago=i)
    assert keeping.prune(tmp_path, keep=4, say=lambda m: None) == 0
    assert len(keeping.verified(tmp_path)) == 3


def test_it_deletes_the_oldest_and_keeps_the_newest(tmp_path):
    for i in range(6):
        backup_folder(tmp_path, f"c{i}", days_ago=i)
    assert keeping.prune(tmp_path, keep=2, say=lambda m: None) == 4
    left = {c.name for _, c in keeping.verified(tmp_path)}
    assert left == {"c0", "c1"}, "it deleted the newest instead of the oldest"


def test_it_never_deletes_the_last_good_one(tmp_path):
    """The guard that really matters.

    With `keep` at one and a single backup, there is nothing surplus. A delete
    that can leave you with no backup at all is worse than a full disk, because
    a full disk is something you see coming and this is discovered on the day a
    restore is needed.
    """
    backup_folder(tmp_path, "the only one", days_ago=100)
    assert keeping.prune(tmp_path, keep=1, say=lambda m: None) == 0
    assert len(keeping.verified(tmp_path)) == 1


def test_it_does_not_touch_what_is_not_verified(tmp_path):
    """It may be a backup still halfway through, and deciding that is not a prune's business."""
    for i in range(4):
        backup_folder(tmp_path, f"good{i}", days_ago=i)
    halfway = backup_folder(tmp_path, "halfway", days_ago=50, checked=False)
    keeping.prune(tmp_path, keep=1, say=lambda m: None)
    assert halfway.is_dir(), "it deleted a folder it did not know anything about"


# --------------------------------------------- the whole pass, `once()`


def test_when_none_is_due_it_does_nothing(tmp_path, monkeypatch):
    backup_folder(tmp_path, "recent", days_ago=1)
    monkeypatch.setattr(keeping.backup, "make",
                        lambda *a, **k: pytest.fail("it made a backup that was not due"))
    assert keeping.once(tmp_path, say=lambda m: None) is False


def test_it_makes_verifies_and_prunes(tmp_path, monkeypatch):
    for i in range(5):
        backup_folder(tmp_path, f"old{i}", days_ago=keeping.DAYS + 10 + i)
    new = {"n": None}

    def make(where, say=None):
        new["n"] = backup_folder(where, "new", days_ago=0)
        return new["n"]

    monkeypatch.setattr(keeping.backup, "make", make)
    monkeypatch.setattr(keeping.backup, "check", lambda c, say=None: True)
    assert keeping.once(tmp_path, say=lambda m: None) is True
    left = {c.name for _, c in keeping.verified(tmp_path)}
    assert "new" in left
    assert len(left) == keeping.KEEP


def test_if_the_new_backup_does_not_verify_nothing_is_pruned(tmp_path, monkeypatch):
    """The worst possible sequence, and the one this test prevents.

    A backup is due, it is made, **it cannot be verified**, and then the old ones
    are pruned to make room: you are left with a backup that is no use and
    without the ones that were. With a doubtful backup, the last thing you want
    is to touch the good ones.

    To watch it fail: remove the `return False` from `once()` for when
    `check()` says no.
    """
    for i in range(5):
        backup_folder(tmp_path, f"old{i}", days_ago=keeping.DAYS + 10 + i)
    before = {c.name for _, c in keeping.verified(tmp_path)}

    monkeypatch.setattr(keeping.backup, "make",
                        lambda where, say=None: backup_folder(where, "bad", checked=False))
    monkeypatch.setattr(keeping.backup, "check", lambda c, say=None: False)

    said: list[str] = []
    assert keeping.once(tmp_path, say=said.append) is False
    assert {c.name for _, c in keeping.verified(tmp_path)} == before, "it pruned with a doubtful backup"
    assert any("could not be verified" in m for m in said)


def test_a_failure_does_not_kill_the_thread(tmp_path, monkeypatch):
    """A backup that fails is a problem; a dead thread means it is never tried
    again, and without anybody noticing besides."""
    monkeypatch.setattr(keeping, "DAYS", 7)
    monkeypatch.setattr(keeping.backup, "BACKUPS", tmp_path)
    monkeypatch.setattr(keeping.backup, "make",
                        lambda *a, **k: (_ for _ in ()).throw(RuntimeError("the disk")))
    monkeypatch.setattr(keeping._stop, "wait", lambda s: keeping._stop.set())
    keeping._loop()   # must not propagate
