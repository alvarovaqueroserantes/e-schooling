"""Reading a folder that a sync client owns.

The roadmap asks for Google Drive. What a family actually has is a folder their
Drive is synced into, and a folder like that is not a folder full of documents:
it is a folder full of documents, the sync client's own caches, Office's lock
files, a partial download, and — mostly — **files that are not on the disk at
all**.

That last one is measured rather than imagined. In a real OneDrive folder on
this machine, 35 of 37 files were online-only: a name, a size, and no bytes
behind them. A scan that read them would pull gigabytes down without being asked
and would fail on every one of them offline.

The other half of this is the second scan. Adding material to the folder and
scanning again is the normal way to use it, so “already read” has to be decided
by something that survives a family renaming “scan.pdf” to “Egypt, chapter 3”
and dragging it somewhere else — which is the same material, and loading it
twice would put the same book in the subject twice.
"""

import ingest_folder
import pytest


@pytest.fixture
def folder(tmp_path):
    """A folder shaped like a real synced one."""
    (tmp_path / "History" / "Egypt").mkdir(parents=True)
    (tmp_path / ".driveupload").mkdir()
    (tmp_path / "History" / "notes.pdf").write_bytes(b"%PDF-1.4 something")
    (tmp_path / "History" / "Egypt" / "book.epub").write_bytes(b"PK stuff")
    (tmp_path / "lesson.mp3").write_bytes(b"ID3 audio")
    # Everything below is not material.
    (tmp_path / "History" / "~$notes.docx").write_bytes(b"lock")
    (tmp_path / ".DS_Store").write_bytes(b"junk")
    (tmp_path / "History" / "desktop.ini").write_bytes(b"junk")
    (tmp_path / "half.crdownload").write_bytes(b"partial")
    (tmp_path / ".driveupload" / "cached.pdf").write_bytes(b"%PDF cache")
    (tmp_path / "photo.heic").write_bytes(b"not readable here")
    return tmp_path


def names(paths):
    return sorted(p.name for p in paths)


def test_a_synced_folder_is_mostly_not_material(folder):
    found, left = ingest_folder.walk(folder)
    assert names(found) == ["book.epub", "lesson.mp3", "notes.pdf"]
    assert "~$notes.docx" in left["junk"], "Office's lock file read as a document"
    assert ".DS_Store" not in names(found)
    assert "half.crdownload" in left["junk"], "a half-downloaded file read as one"
    assert "photo.heic" in left["unreadable"]


def test_the_sync_clients_own_cache_is_not_walked_into(folder):
    """`.driveupload` holds copies of things being uploaded. Reading it means
    reading the same material twice, from a folder nobody chose."""
    found, _ = ingest_folder.walk(folder)
    assert "cached.pdf" not in names(found)


def test_a_link_does_not_pull_in_a_file_from_outside_the_folder(folder, tmp_path_factory):
    """Choosing a folder has to mean choosing what is in it.

    The loop is not the danger — checked on this Python, 3.12: `rglob` does not
    descend into a linked directory. A link to a single *file* is, because
    `is_file()` follows it and reading it reads whatever it points at. A folder
    of school material with a link to the household's papers in it should not
    quietly turn them into study material.
    """
    elsewhere = tmp_path_factory.mktemp("private") / "mortgage.pdf"
    elsewhere.write_bytes(b"%PDF nobody's business")
    (folder / "History" / "shortcut.pdf").symlink_to(elsewhere)
    (folder / "History" / "loop").symlink_to(folder)

    found, _ = ingest_folder.walk(folder)
    assert names(found) == ["book.epub", "lesson.mp3", "notes.pdf"]


def test_a_file_that_lives_in_the_cloud_is_left_alone(folder, monkeypatch):
    """The measured case: 35 of 37 files in a real OneDrive folder.

    Reading one is what makes the sync client fetch it, so a scan that does not
    know the difference downloads a library the first time it runs.
    """
    monkeypatch.setattr(
        ingest_folder, "dataless", lambda path: path.name == "lesson.mp3"
    )
    found, left = ingest_folder.walk(folder)
    assert "lesson.mp3" not in names(found)
    assert left["cloud"] == ["lesson.mp3"]


def test_a_small_local_file_is_not_mistaken_for_a_cloud_one(tmp_path):
    """The signal is a size with no blocks behind it. Measured against real
    files: a ten-byte one on APFS reports eight blocks, so being small is not
    the same as being absent."""
    tiny = tmp_path / "tiny.txt"
    tiny.write_bytes(b"x" * 10)
    assert ingest_folder.dataless(tiny) is False
    empty = tmp_path / "empty.txt"
    empty.write_bytes(b"")
    assert ingest_folder.dataless(empty) is False


# ----------------------------------------------------- reading it twice


def test_the_same_file_renamed_and_moved_is_the_same_file(tmp_path):
    """What makes a second scan safe.

    A family renames a scan to something they can find and drags it into a
    subject's folder. By name or by path that is a new file; it is the same
    book, and the sequencer would be handed two.
    """
    first = tmp_path / "scan.pdf"
    first.write_bytes(b"%PDF-1.4 the same bytes exactly")
    mark = ingest_folder.fingerprint(first)

    (tmp_path / "History").mkdir()
    second = tmp_path / "History" / "Egypt, chapter 3.pdf"
    second.write_bytes(first.read_bytes())
    assert ingest_folder.fingerprint(second) == mark


def test_a_file_that_was_edited_is_not_the_same_file(tmp_path):
    one = tmp_path / "notes.md"
    one.write_bytes(b"# The Nile\n\nIt flooded every year.")
    before = ingest_folder.fingerprint(one)
    one.write_bytes(b"# The Nile\n\nIt flooded every year, and left silt.")
    assert ingest_folder.fingerprint(one) != before


def test_two_different_files_of_the_same_length_are_told_apart(tmp_path):
    """The fingerprint takes the size and the first megabyte. Size alone would
    make every 4-page scan the same document."""
    a, b = tmp_path / "a.pdf", tmp_path / "b.pdf"
    a.write_bytes(b"%PDF" + b"a" * 500)
    b.write_bytes(b"%PDF" + b"b" * 500)
    assert ingest_folder.fingerprint(a) != ingest_folder.fingerprint(b)


def test_a_second_scan_reads_nothing_and_says_so(folder, monkeypatch):
    """The whole point of scanning again: it has to be cheap and it has to be
    safe, so nothing is handed to the loader at all."""
    handed: list = []
    monkeypatch.setattr(ingest_folder, "already_here", lambda notebook: {
        ingest_folder.fingerprint(p) for p in ingest_folder.walk(folder)[0]
    })
    monkeypatch.setattr(
        ingest_folder.ingest_documents, "ingest",
        lambda files, nb, report=None: handed.append(files) or {"loaded": 0},
    )
    out = ingest_folder.ingest(folder, "notebook:x", report=lambda *a, **k: None)
    assert handed == [], "it handed the loader files it had already read"
    assert out["already"] == 3
    assert out["loaded"] == 0


def test_two_subjects_may_share_the_same_book(folder, monkeypatch):
    """The correction the first live run earned.

    A scan into a real subject reported “already there: 3” and added nothing,
    because the three files were in a *different* notebook. Two children
    studying different things off the same atlas is the ordinary case.
    """
    asked: list[str] = []

    def per_notebook(notebook):
        asked.append(notebook)
        # Nothing in this subject yet, however much is elsewhere.
        return set()

    handed: list = []
    monkeypatch.setattr(ingest_folder, "already_here", per_notebook)
    monkeypatch.setattr(
        ingest_folder.ingest_documents, "ingest",
        lambda files, nb, report=None: handed.append(files) or {"loaded": len(files)},
    )
    out = ingest_folder.ingest(folder, "notebook:b", report=lambda *a, **k: None)
    assert asked == ["notebook:b"], "it asked about the installation, not the subject"
    assert out["loaded"] == 3


def test_a_folder_that_is_not_one_says_so(tmp_path):
    with pytest.raises(SystemExit) as why:
        ingest_folder.ingest(tmp_path / "nope", "notebook:x")
    assert "not a folder" in str(why.value)
