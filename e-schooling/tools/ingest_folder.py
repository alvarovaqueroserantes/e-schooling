"""Material that already lives in a folder: Drive, Dropbox, iCloud, a pendrive.

The roadmap asks for Google Drive because “half the homeschooling community keeps
its PDFs there”. What it actually asks for is *the material a family already keeps
somewhere*, and on a self-hosted tool that runs on the family's own Mac the
cheapest honest answer is the folder their Drive is already synced into.

That is not a shortcut around the Drive API — it is a different trade, taken
deliberately. Reading a folder needs no Google Cloud project, no consent screen,
no client secret and no refresh token that expires every seven days while the app
is unverified. It is also the only version that keeps the line the README has
been able to write since the beginning: **no third-party API keys.** And it works
the same for Dropbox, iCloud, OneDrive and a USB stick, which the Drive API does
not.

What it needs handling is the thing a folder full of cloud files actually does.

**A synced file is often not on the disk.** Drive for Desktop, OneDrive and
iCloud all keep files “online only”: the listing shows the name and the full
size, and the bytes are somewhere else until something opens them. Measured on
this machine, in a real OneDrive folder: **35 of 37 files** were like that. A
scan that just read them would quietly pull gigabytes down and, offline, would
fail on each one halfway through.

They are recognisable, and this was measured too rather than assumed: a dataless
file reports a size and **zero allocated blocks**, while a real ten-byte file on
APFS reports eight. So they are listed, counted, and left alone unless somebody
asks for them by passing `--download`.

Usage:
    uv run python e-schooling/tools/ingest_folder.py FOLDER --notebook notebook:xxx
    uv run python e-schooling/tools/ingest_folder.py FOLDER --notebook notebook:xxx --look
"""

from __future__ import annotations

import argparse
import fnmatch
import hashlib
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import ingest_documents  # noqa: E402
from migrate import record_id, rows  # noqa: E402
from progress import Reporter, print_progress  # noqa: E402

#: Names that are never material, whatever they end in. Every one of these is
#: something a real synced folder has in it: Office's lock files, the
#: half-written temporaries of the sync clients themselves, and the two files
#: Finder and Explorer leave everywhere.
JUNK = (
    "~$*",           # Word and Excel, while a document is open
    ".*",            # every dotfile, which includes iCloud's `.name.icloud` stubs
    "*.tmp",
    "*.part",
    "*.crdownload",
    "*.download",
    "desktop.ini",
    "Icon\r",        # Finder's custom-icon file, whose name really ends in CR
)

#: Folders not worth walking into. The sync clients keep their own caches inside
#: the folder they sync, and one of them is full of copies of everything.
SKIP_DIRS = {
    ".git", "node_modules", "__pycache__",
    ".driveupload", ".driveditemcache", ".dropbox.cache", ".Trash",
}

#: How much of a file goes into its fingerprint. A whole audiobook hashes fine —
#: a couple of seconds — but a folder of them on every scan is a couple of
#: seconds each, every time, for a question that the first megabyte and the size
#: already answer. Two different files that share both are a deliberate
#: collision, not an accident of a family's material.
SAMPLE = 1024 * 1024


def fingerprint(path: Path) -> str:
    """What makes this file *this file*, regardless of what it is called.

    By content and not by name, because a folder is not a stable address: a
    family renames “scan.pdf” to “Ancient Egypt, chapter 3” and moves it, and
    that is the same material — loading it twice would put the same book in the
    subject twice, and the sequencer would see two.
    """
    size = path.stat().st_size
    digest = hashlib.sha256(str(size).encode())
    with path.open("rb") as handle:
        digest.update(handle.read(SAMPLE))
    return digest.hexdigest()


def dataless(path: Path) -> bool:
    """Whether this file is in the cloud rather than on the disk.

    A size with no blocks behind it. Measured on this machine against a real
    OneDrive folder — 35 of 37 files — and against ordinary local files, where
    even a ten-byte one reports eight blocks, so a small file is never mistaken
    for a placeholder.

    It is an APFS-and-friends signal rather than a portable one, and being wrong
    costs a skipped file and a line saying so, which somebody can override. That
    is the right direction to be wrong in: the other one downloads a library.
    """
    try:
        state = path.stat()
    except OSError:
        return False
    return state.st_size > 0 and state.st_blocks == 0


def junk(name: str) -> bool:
    return any(fnmatch.fnmatch(name, pattern) for pattern in JUNK)


def walk(folder: Path) -> tuple[list[Path], dict[str, list[str]]]:
    """Every file worth reading, and why the rest were left.

    The reasons are returned rather than printed because they are the useful
    half: “34 files, 12 of them in the cloud” is what tells a family why their
    folder produced four sources.
    """
    found: list[Path] = []
    left: dict[str, list[str]] = {"cloud": [], "unreadable": [], "junk": []}
    for path in sorted(folder.rglob("*")):
        if any(part in SKIP_DIRS for part in path.parts):
            continue
        # A symlink is skipped so that choosing a folder means choosing what is
        # in it. `rglob` does not descend into a linked *directory* — checked on
        # this Python, 3.12 — so the loop is not the risk; a link to a single
        # file is, because `is_file()` follows it and reading it reads whatever
        # it points at, anywhere on the disk.
        if path.is_symlink() or not path.is_file():
            continue
        name = path.name
        if junk(name):
            left["junk"].append(name)
        elif path.suffix.lower() not in ingest_documents.READABLE:
            left["unreadable"].append(name)
        elif dataless(path):
            left["cloud"].append(name)
        else:
            found.append(path)
    return found, left


def already_here(notebook: str) -> set[str]:
    """The fingerprints of what **this subject** has already read.

    Per notebook and not per installation, which is a correction the first live
    run earned: a folder scan into a real subject reported “already there: 3”
    for three files that were in a different notebook entirely, and added
    nothing. Two subjects are allowed to share a reference book — a family with
    two children studying different things off the same atlas is the ordinary
    case, not an edge one.

    The notebook-to-source link is upstream's `reference` edge rather than a
    column, which is why this is two queries and not one.
    """
    inside = [
        str(row["in"])
        for row in rows(f"SELECT in FROM reference WHERE out = {record_id(notebook)};")
    ]
    if not inside:
        return set()
    listed = ", ".join(inside)
    return {
        str(row["digest"])
        for row in rows(
            f"SELECT digest FROM source_file WHERE digest != NONE "
            f"AND source IN [{listed}];"
        )
        if row.get("digest")
    }


def ingest_files(fresh: list[dict], notebook: str, report: Reporter | None = None) -> dict:
    """Loads a list `what_is_new` already decided on.

    Separate from `ingest` because the watcher asks the cheap question first and
    then acts on the answer, and re-walking the folder in between would be two
    answers to one question — with a file arriving in the gap between them.
    """
    out = ingest_documents.ingest(fresh, notebook, report=report)
    out["already"] = 0
    out["cloud"] = []
    return out


def what_is_new(folder: str | Path, notebook: str) -> list[dict]:
    """The files in this folder that this subject has not read yet.

    Split out of `ingest` so something can ask the question without doing the
    work, which is the whole of what makes a periodic scan bearable: a watcher
    that queued a task every quarter of an hour would fill the family's task
    list with “Done. already there: 12” and make the list useless for the one
    time something did happen.

    It costs a walk and a megabyte per file — 0.28 s on the folder this was
    written against — so asking often is fine.
    """
    root = Path(folder).expanduser()
    if not root.is_dir():
        return []
    found, _ = walk(root)
    known = already_here(notebook)
    fresh: list[dict] = []
    for path in found:
        mark = fingerprint(path)
        if mark in known:
            continue
        known.add(mark)
        fresh.append({"path": str(path), "filename": path.name, "digest": mark})
    return fresh


def ingest(
    folder: str | Path,
    notebook: str,
    download: bool = False,
    report: Reporter | None = None,
) -> dict:
    """Reads the folder into a notebook, skipping what is already in.

    Scanning again is the normal way to use this and has to be cheap: the second
    run over the same folder reads a megabyte per file to fingerprint it and
    stops there.
    """
    say = report or print_progress
    root = Path(folder).expanduser()
    if not root.is_dir():
        raise SystemExit(f"{root} is not a folder")

    found, left = walk(root)
    if left["cloud"] and download:
        # Asked for by name. Opening a placeholder is what makes the sync client
        # fetch it, so there is nothing to do here but stop excluding them.
        found += [root / name for name in left["cloud"] if (root / name).is_file()]
        found += [p for p in sorted(root.rglob("*")) if p.name in set(left["cloud"])]
        found = sorted(set(found))
        left["cloud"] = []

    say(
        f"{len(found)} to read"
        + (f" · {len(left['cloud'])} in the cloud only" if left["cloud"] else "")
        + (f" · {len(left['unreadable'])} not readable" if left["unreadable"] else ""),
        0, max(len(found), 1),
    )
    if left["cloud"] and not download:
        say(
            f"  {len(left['cloud'])} file(s) live in the cloud and not on this "
            "disk. Reading them means downloading them, so they are left alone: "
            "pass --download to fetch them, or open them once in Finder."
        )

    known = already_here(notebook)
    fresh: list[dict] = []
    same = 0
    for path in found:
        mark = fingerprint(path)
        if mark in known:
            same += 1
            continue
        known.add(mark)
        fresh.append({"path": str(path), "filename": path.name, "digest": mark})
    if same:
        say(f"  {same} already read before, skipped")
    if not fresh:
        return {"loaded": 0, "unreadable": [], "failed": [], "already": same,
                "cloud": left["cloud"]}

    # It copies rather than referencing the original, the same as an upload
    # does. A citation that opens the book is the whole promise, and a file the
    # family later moves out of the folder would take it with it.
    out = ingest_documents.ingest(fresh, notebook, report=report)
    out["already"] = same
    out["cloud"] = left["cloud"]
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("folder")
    ap.add_argument("--notebook", required=True)
    ap.add_argument("--download", action="store_true",
                    help="fetch the files that are in the cloud only")
    ap.add_argument("--look", action="store_true",
                    help="say what is there and read nothing")
    args = ap.parse_args()

    if args.look:
        found, left = walk(Path(args.folder).expanduser())
        print(f"{len(found)} readable")
        for path in found[:40]:
            print(f"   {path.name}")
        for why, names in left.items():
            if names:
                print(f"{len(names)} {why}: {', '.join(names[:6])}")
        return 0

    out = ingest(args.folder, args.notebook, download=args.download)
    print(f"\nloaded {out['loaded']}, already there {out.get('already', 0)}")
    for bad in out["failed"]:
        print(f"  failed: {bad['file']} — {bad['why']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
