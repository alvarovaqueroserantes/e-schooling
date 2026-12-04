"""The backup, and the only way to know it works: restoring it.

A year of a child's record lives in two places — SurrealDB and `data/uploads` —
and until now there was neither an export nor a dump. For a tool whose value is
*the record of what was taught*, that was the biggest gap the MVP had left.

**A backup nobody has ever restored is not a backup**, it is a big file. So
`--check` does not look at the size or count braces in the dump: it **really
imports it** into a separate namespace on the same server, counts the tables
that matter and compares them with the live database's. Measured on this
installation: 31.6 MB, 24 seconds, and the ten tables matching.

Three things that are not obvious and are decided on purpose:

  * **files are copied incrementally and the dump in full every time.** An
    uploaded file never changes — its name is a uuid of ours — so the one
    already in the backup is identical. The database does change as a whole,
    and it is 31 MB.
  * **the encryption key is not stored, but its fingerprint is.** Without
    `OPEN_NOTEBOOK_ENCRYPTION_KEY` the restored credentials cannot be
    decrypted, and finding that out on the day a restore is needed is too late.
    The fingerprint is a truncated sha256: it is enough to warn and good for
    nothing else.
  * **restoring on top of data is refused.** It is the operation that deletes a
    year of work if it runs on the wrong machine.

Usage:
    uv run python e-schooling/tools/backup.py                  # make one
    uv run python e-schooling/tools/backup.py --check LATEST   # restore it and compare
    uv run python e-schooling/tools/backup.py --list
    uv run python e-schooling/tools/backup.py --restore DIR
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import json
import os
import shutil
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import settings  # noqa: E402
from migrate import config  # noqa: E402

ROOT = settings.CODE_ROOT
UPLOADS = settings.UPLOADS
BACKUPS = settings.BACKUPS

#: SurrealDB's HTTP, not the `ws://` in the `.env`: the dump and the import go
#: that way. The `surreal export` CLI does not work against this setup — it says
#: “the protocol or storage engine does not support backups on this
#: architecture” — and this also saves depending on one more binary.
#:
#: It comes from `SURREAL_URL` like everything else. Before, it was written by
#: hand as `127.0.0.1:8000`, which is the same thing this machine's `.env` says,
#: and that is why it never showed itself: on any other machine, the backup
#: would have gone looking for a database that is not there.
HTTP = config()[0]

#: The tables whose count a person can look at and recognize: three children,
#: twelve subjects, ninety-six sessions. They are not all here, on purpose — a
#: list of thirty numbers does not get read — and `source_embedding` is here
#: because it is the one that would give away a dump cut off halfway.
COUNTED = [
    "family_account", "guardian", "student_profile", "curriculum_unit",
    "curriculum_week", "curriculum_block", "learning_session",
    "note", "source", "source_file", "source_embedding",
]


def credentials() -> tuple[str, str, str]:
    user = os.environ.get("SURREAL_USER", "root")
    password = os.environ.get("SURREAL_PASSWORD", "root")
    auth = base64.b64encode(f"{user}:{password}".encode()).decode()
    return user, password, f"Basic {auth}"


def fetch(path: str, ns: str, db: str, data: bytes | None = None,
          accept: str = "application/json", timeout: int = 1800) -> bytes:
    *_, auth = credentials()
    request = urllib.request.Request(
        f"{HTTP}{path}", data,
        {"Accept": accept, "surreal-ns": ns, "surreal-db": db, "Authorization": auth},
    )
    with urllib.request.urlopen(request, timeout=timeout) as answer:
        return answer.read()


def run_query(query: str, ns: str, db: str) -> list:
    return json.loads(fetch("/sql", ns, db, query.encode()))


def counts(ns: str, db: str) -> dict[str, int]:
    """How many records there are in each table that counts.

    A table that does not exist counts zero instead of breaking: a new
    installation's database does not have all of them, and that is not a backup
    error.
    """
    query = " ".join(f"SELECT count() FROM {t} GROUP ALL;" for t in COUNTED)
    out = {}
    for table, result in zip(COUNTED, run_query(query, ns, db)):
        if result.get("status") != "OK":
            out[table] = 0
            continue
        found = result.get("result") or []
        out[table] = int(found[0].get("count", 0)) if found else 0
    return out


def key_fingerprint() -> str | None:
    """The fingerprint of the encryption key, which is not the key.

    Without the key the restored credentials cannot be decrypted, and finding
    that out on the day a restore is needed is too late. Twelve characters of
    sha256: enough to say “this is not the same one” and no use for working the
    key out.
    """
    key = os.environ.get("OPEN_NOTEBOOK_ENCRYPTION_KEY")
    return hashlib.sha256(key.encode()).hexdigest()[:12] if key else None


def copy_files(target: Path, say=print) -> dict:
    """The uploaded files, incrementally.

    An uploaded file never changes: its name is a uuid we gave it. So the one
    already in the backup is the same file, and checking the name is enough —
    there is no need to read 500 MB of audiobook to decide it is still the same
    file.
    """
    target.mkdir(parents=True, exist_ok=True)
    new = total_bytes = 0
    if not UPLOADS.is_dir():
        return {"files": 0, "new": 0, "bytes": 0}
    for file in sorted(UPLOADS.iterdir()):
        if not file.is_file() or file.name.startswith("."):
            continue
        there = target / file.name
        total_bytes += file.stat().st_size
        if there.exists() and there.stat().st_size == file.stat().st_size:
            continue
        shutil.copy2(file, there)
        new += 1
    return {"files": len(list(target.iterdir())), "new": new, "bytes": total_bytes}


def make(to: Path = BACKUPS, say=print) -> Path:
    """One backup: the whole dump and whichever files are missing."""
    ns = os.environ.get("SURREAL_NAMESPACE", "open_notebook")
    db = os.environ.get("SURREAL_DATABASE", "open_notebook")
    stamp = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H-%M-%S")
    folder = to / stamp
    # Two backups in the same second would land in the same folder, and the
    # second would overwrite a dump that was perhaps already checked — leaving
    # it marked as checked without being so. It rarely happens, and it is
    # exactly the kind of rarely that gets discovered on the day a restore is
    # needed.
    attempt = 2
    while folder.exists():
        folder = to / f"{stamp}-{attempt}"
        attempt += 1
    folder.mkdir(parents=True)

    say(f"  backing up into {folder}")
    started = time.time()
    dump = folder / "database.surql"
    dump.write_bytes(fetch("/export", ns, db, accept="application/octet-stream"))
    say(f"  database: {dump.stat().st_size / 1e6:.1f} MB")

    files = copy_files(folder / "uploads", say)
    say(f"  files: {files['files']} ({files['new']} new)")

    manifest: dict = {
        "made": datetime.now(timezone.utc).isoformat(),
        "namespace": ns,
        "database": db,
        "counts": counts(ns, db),
        "files": files,
        "dump_bytes": dump.stat().st_size,
        "encryption_key": key_fingerprint(),
        "seconds": round(time.time() - started, 1),
        # Not checked yet. `--check` rewrites it, and until then this tells the
        # truth: it is a big file and nobody has restored it.
        "checked": None,
    }
    (folder / "manifest.json").write_text(json.dumps(manifest, indent=2))
    say(f"  {sum(manifest['counts'].values())} records, {manifest['seconds']}s")
    return folder


def check(folder: Path, say=print) -> bool:
    """Imports the backup into a separate namespace and compares. The only real test.

    Separate and not on top: checking a backup must not be able to break what
    it protects. The namespace is removed at the end, whatever happens.
    """
    manifest = json.loads((folder / "manifest.json").read_text())
    dump = folder / "database.surql"
    if not dump.is_file():
        say("  there is no dump in that folder")
        return False

    ns = f"eschooling_check_{int(time.time())}"
    say(f"  restoring {dump.stat().st_size / 1e6:.1f} MB to check it…")
    started = time.time()
    try:
        fetch("/import", ns, "check", dump.read_bytes())
        restored = counts(ns, "check")
    finally:
        try:
            run_query(f"REMOVE NAMESPACE {ns};", ns, "check")
        except Exception:  # noqa: BLE001 - leaving no trace is the whole point
            say(f"  warning: could not remove the test namespace {ns}")

    expected = manifest.get("counts") or {}
    mismatched = []
    for table in COUNTED:
        a, b = expected.get(table, 0), restored.get(table, 0)
        mark = "" if a == b else "   <-- DOES NOT MATCH"
        if a != b:
            mismatched.append(table)
        say(f"    {table:20} {a:>7} -> {b:>7}{mark}")
    say(f"  {time.time() - started:.0f}s")

    if mismatched:
        say(f"  NOT USABLE: {len(mismatched)} table(s) do not match")
        return False
    manifest["checked"] = datetime.now(timezone.utc).isoformat()
    (folder / "manifest.json").write_text(json.dumps(manifest, indent=2))
    say("  restored and checked")
    return True


def restore(folder: Path, force: bool = False, say=print) -> bool:
    """Restores for real. Refuses if there is anything to lose.

    It is the operation that deletes a year of work if it runs on the wrong
    machine, so the refusal comes first and not last.
    """
    ns = os.environ.get("SURREAL_NAMESPACE", "open_notebook")
    db = os.environ.get("SURREAL_DATABASE", "open_notebook")
    manifest = json.loads((folder / "manifest.json").read_text())

    existing = sum(counts(ns, db).values())
    if existing and not force:
        say(f"  {ns}/{db} has {existing} records. Restoring on top mixes them with "
            "the backup's.\n  If that is what you want: --restore ... --force")
        return False

    now = key_fingerprint()
    then = manifest.get("encryption_key")
    if then and now and then != now:
        # A warning and not a refusal: the material and the record restore
        # fine; what cannot be decrypted is the providers' credentials.
        say("  WARNING: this backup was made with a different OPEN_NOTEBOOK_ENCRYPTION_KEY. "
            "Everything is restored, but the stored credentials cannot be "
            "decrypted with the key that is set now.")
    elif then and not now:
        say("  WARNING: the backup was made with an encryption key and now there is "
            "none set.")

    say(f"  restoring into {ns}/{db}…")
    fetch("/import", ns, db, (folder / "database.surql").read_bytes())

    source = folder / "uploads"
    copied = 0
    if source.is_dir():
        UPLOADS.mkdir(parents=True, exist_ok=True)
        for file in sorted(source.iterdir()):
            if file.is_file() and not (UPLOADS / file.name).exists():
                shutil.copy2(file, UPLOADS / file.name)
                copied += 1
    say(f"  {sum(counts(ns, db).values())} records and {copied} file(s) restored")
    return True


def list_backups(where: Path = BACKUPS, say=print) -> list[Path]:
    if not where.is_dir():
        say(f"  there are no backups in {where}")
        return []
    out = []
    for folder in sorted(where.iterdir()):
        manifest = folder / "manifest.json"
        if not manifest.is_file():
            continue
        data = json.loads(manifest.read_text())
        state = "checked" if data.get("checked") else "NOT CHECKED"
        say(f"  {folder.name}  {sum((data.get('counts') or {}).values()):>7} records  "
            f"{data.get('dump_bytes', 0) / 1e6:>6.1f} MB  {state}")
        out.append(folder)
    return out


def latest(where: Path = BACKUPS) -> Path | None:
    made = [c for c in sorted(where.iterdir()) if (c / "manifest.json").is_file()] \
        if where.is_dir() else []
    return made[-1] if made else None


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--to", default=str(BACKUPS))
    ap.add_argument("--check", nargs="?", const="LATEST")
    ap.add_argument("--restore")
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--list", action="store_true")
    args = ap.parse_args()

    if args.list:
        list_backups(Path(args.to))
        return 0
    if args.restore:
        return 0 if restore(Path(args.restore), args.force) else 1
    if args.check:
        folder = latest(Path(args.to)) if args.check == "LATEST" else Path(args.check)
        if not folder:
            print("  there is no backup to check")
            return 1
        return 0 if check(folder) else 1

    made = make(Path(args.to))
    # Checked in the same command: a backup nobody has ever restored is not a
    # backup, and leaving it for a second command is leaving it undone.
    return 0 if check(made) else 1


if __name__ == "__main__":
    sys.exit(main())
