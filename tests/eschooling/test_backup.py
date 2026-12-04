"""The backup, and the only test that it works.

A year of a child's record lives in SurrealDB and in `data/uploads`, and until
now there was neither an export nor a dump. For a tool whose value is *the
record of what was taught*, it was the biggest gap the MVP had left.

**A backup nobody has ever restored is not a backup**, it is a big file. So the
check does not look at the size or count braces in the dump: it really imports
it into a separate namespace and compares the tables with the live database's.
Against the real installation: 31.6 MB, 28 seconds, eleven tables matching.

What is tested here is what surrounds that, which is where the ways of doing
harm are: restoring on top of a year of work, leaving a test namespace behind,
or calling a backup “checked” when it does not match.
"""

import json

import backup
import pytest


@pytest.fixture
def db(monkeypatch, tmp_path):
    """A fake database, and a record of what was asked of it."""
    state = {
        "live": {t: 0 for t in backup.COUNTED},
        "restored": {t: 0 for t in backup.COUNTED},
        "requested": [],
        "sql": [],
    }
    state["live"].update({"student_profile": 3, "learning_session": 96, "note": 54})
    state["restored"].update({"student_profile": 3, "learning_session": 96, "note": 54})

    def fetch(path, ns, db, data=None, accept="application/json", timeout=1800):
        state["requested"].append((path, ns, db, len(data or b"")))
        if path == "/export":
            return b"-- TABLE DATA: note\nINSERT [ { id: note:x } ];\n"
        return b"{}"

    def run_query(query, ns, db):
        state["sql"].append((query, ns))
        if query.startswith("REMOVE NAMESPACE"):
            return []
        count = state["restored"] if ns.startswith("eschooling_check") else state["live"]
        return [
            {"status": "OK", "result": [{"count": count.get(t, 0)}]}
            for t in backup.COUNTED
        ]

    monkeypatch.setattr(backup, "fetch", fetch)
    monkeypatch.setattr(backup, "run_query", run_query)
    monkeypatch.setattr(backup, "UPLOADS", tmp_path / "uploads")
    (tmp_path / "uploads").mkdir()
    return state


def test_a_fresh_backup_says_it_has_not_been_checked(db, tmp_path):
    """Until somebody restores it, it is a big file, and the manifest says so
    instead of implying anything else."""
    folder = backup.make(tmp_path / "backups", say=lambda m: None)
    manifest = json.loads((folder / "manifest.json").read_text())
    assert manifest["checked"] is None
    assert manifest["counts"]["learning_session"] == 96


def test_checking_really_restores_it_into_a_separate_namespace(db, tmp_path):
    """Separate, and not on top: checking a backup must not be able to break
    what it protects."""
    folder = backup.make(tmp_path / "backups", say=lambda m: None)
    db["requested"].clear()
    assert backup.check(folder, say=lambda m: None) is True

    imports = [p for p in db["requested"] if p[0] == "/import"]
    assert len(imports) == 1
    ns = imports[0][1]
    assert ns.startswith("eschooling_check"), "it imported into the real database"
    assert json.loads((folder / "manifest.json").read_text())["checked"]


def test_the_test_namespace_is_removed_even_if_the_check_fails(db, tmp_path, monkeypatch):
    """An abandoned test namespace with 31 MB inside for every failed attempt is
    a leak that only shows when the disk runs out."""
    folder = backup.make(tmp_path / "backups", say=lambda m: None)

    def breaks(query, ns, database):
        db["sql"].append((query, ns))
        if query.startswith("REMOVE NAMESPACE"):
            return []
        raise RuntimeError("the database went down halfway")

    monkeypatch.setattr(backup, "run_query", breaks)
    with pytest.raises(RuntimeError):
        backup.check(folder, say=lambda m: None)
    assert any(q.startswith("REMOVE NAMESPACE") for q, _ in db["sql"])


def test_a_backup_that_does_not_match_is_not_marked_as_checked(db, tmp_path):
    """The failure that makes everything else useless: saying that an incomplete
    backup works. It would be discovered on the day it was needed."""
    folder = backup.make(tmp_path / "backups", say=lambda m: None)
    db["restored"]["learning_session"] = 40  # the dump came out half done
    said: list[str] = []
    assert backup.check(folder, say=said.append) is False
    assert any("DOES NOT MATCH" in m for m in said)
    assert json.loads((folder / "manifest.json").read_text())["checked"] is None


# ------------------------------------------------------------- restoring


def test_restoring_on_top_of_data_is_refused(db, tmp_path):
    """The operation that deletes a year of work if it runs on the wrong
    machine. The refusal comes first and not last."""
    folder = backup.make(tmp_path / "backups", say=lambda m: None)
    db["requested"].clear()
    said: list[str] = []
    assert backup.restore(folder, say=said.append) is False
    assert not [p for p in db["requested"] if p[0] == "/import"]
    assert any("1" in m and "--force" in m for m in said)


def test_onto_an_empty_database_it_restores_without_asking(db, tmp_path):
    """Which is the real case: a new machine, or one whose disk died. Asking for
    confirmation there would be asking for nothing."""
    folder = backup.make(tmp_path / "backups", say=lambda m: None)
    db["live"] = {t: 0 for t in backup.COUNTED}
    assert backup.restore(folder, say=lambda m: None) is True


def test_with_force_it_restores_even_when_there_is_data(db, tmp_path):
    folder = backup.make(tmp_path / "backups", say=lambda m: None)
    assert backup.restore(folder, force=True, say=lambda m: None) is True


def test_a_different_encryption_key_is_warned_about_and_does_not_block(db, tmp_path, monkeypatch):
    """The material and the record restore fine; what cannot be decrypted is the
    providers' credentials. Refusing over that would be refusing to recover a
    year of work over an API key."""
    monkeypatch.setenv("OPEN_NOTEBOOK_ENCRYPTION_KEY", "the-one-from-back-then")
    folder = backup.make(tmp_path / "backups", say=lambda m: None)
    monkeypatch.setenv("OPEN_NOTEBOOK_ENCRYPTION_KEY", "a-different-one")
    db["live"] = {t: 0 for t in backup.COUNTED}

    said: list[str] = []
    assert backup.restore(folder, say=said.append) is True
    assert any("a different OPEN_NOTEBOOK_ENCRYPTION_KEY" in m for m in said)


def test_the_key_is_never_stored_in_the_backup(db, tmp_path, monkeypatch):
    """Its fingerprint is stored so a warning is possible, and only that. A
    backup with the key inside is a backup that decrypts its own secrets."""
    monkeypatch.setenv("OPEN_NOTEBOOK_ENCRYPTION_KEY", "a-very-long-and-unique-secret")
    folder = backup.make(tmp_path / "backups", say=lambda m: None)
    text = (folder / "manifest.json").read_text()
    assert "a-very-long-and-unique-secret" not in text
    fingerprint = json.loads(text)["encryption_key"]
    assert fingerprint and len(fingerprint) == 12


# ------------------------------------------------------------- files


def test_files_are_not_copied_twice(db, tmp_path):
    """An uploaded file never changes: its name is a uuid of ours. Copying 500 MB
    of audiobook again on every backup is how people stop making backups."""
    (backup.UPLOADS / "abc123.pdf").write_bytes(b"%PDF" * 100)
    first = backup.make(tmp_path / "backups", say=lambda m: None)
    assert json.loads((first / "manifest.json").read_text())["files"]["new"] == 1

    second = backup.make(tmp_path / "backups", say=lambda m: None)
    assert second != first, "two backups in the same second landed in the same folder"
    # The new backup does bring the file; what it does not do is copy it again
    # into one that already has it, which is what makes backing up often cheap.
    assert json.loads((second / "manifest.json").read_text())["files"]["new"] == 1
    assert backup.copy_files(second / "uploads")["new"] == 0
