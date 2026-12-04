"""Taking the loops out of the transcripts already stored, without betting the database on it.

`repetition.py` stops new loops at ingestion; this is the tool for the 48 sources
that already had one on 14 September 2026. It rewrites `full_text`, which only a
restore can undo, so what is tested here is mostly what it refuses to do: write
anything on a dry run, run without a backup somebody restored, touch a source
that is not a transcript, leave a text rewritten over chunks that still say the
old thing, or find work to do a second time.

The database is a fake of the two tables the tool reads and writes, and it keeps
every statement sent to it, in order.
"""

import json
import re
from datetime import datetime, timedelta, timezone

import clean_transcripts
import ingest_youtube
import pytest
import readers
import reindex
import repetition
import transcribe

LOOP = "So white faces, right?"

SPEECH = [
    "The Nile flooded every year and left black silt on the fields.",
    "Farmers waited for the water to go down before they planted wheat.",
    "Scribes measured the height of the flood on stone steps by the river.",
    "A good flood meant a good harvest, and a bad one meant hunger.",
    "The taxes the farmers paid were set by how high the water rose.",
]


def lesson(count: int, start: float = 0.0) -> list[dict]:
    return [{"start": start + 3.0 * i, "text": SPEECH[i % len(SPEECH)]} for i in range(count)]


def looping(phrase: str, copies: int, start: float) -> list[dict]:
    return [{"start": start + 2.0 * i, "text": phrase} for i in range(copies)]


def video(segments: list[dict]) -> str:
    return ingest_youtube.build_text(
        "abcdefghijk", "https://www.youtube.com/watch?v=abcdefghijk", segments
    )


def recording(segments: list[dict]) -> str:
    return "Recording: lesson.mp3\n\n" + readers.with_marks(transcribe.into_blocks(segments))


def chunked(text: str, size: int = 1600) -> list[str]:
    """Roughly what the inherited splitter makes of a transcript: whole lines,
    about 1,600 characters at a time, trimmed."""
    out: list[str] = []
    for line in text.split("\n"):
        if out and len(out[-1]) + len(line) + 1 <= size:
            out[-1] += "\n" + line
        else:
            out.append(line)
    return [chunk.strip() for chunk in out if chunk.strip()]


def unescaped(literal: str) -> str:
    return re.sub(r"\\(.)", r"\1", literal, flags=re.S)


class Database:
    """`source` and `source_embedding`, and every statement sent to them."""

    def __init__(self):
        self.sources: dict[str, str] = {}
        self.chunks: dict[str, dict] = {}
        self.statements: list[str] = []

    def add(self, source: str, text: str) -> None:
        self.sources[source] = text
        for number, content in enumerate(chunked(text)):
            key = f"source_embedding:{source.split(':')[1]}c{number}"
            self.chunks[key] = {"source": source, "content": content, "embedding": [0.1] * reindex.WIDTH}

    def of(self, source: str) -> dict[str, dict]:
        return {k: c for k, c in self.chunks.items() if c["source"] == source}

    @property
    def writes(self) -> list[str]:
        return [s for s in self.statements if not s.startswith("SELECT")]

    def rows(self, query: str) -> list:
        self.statements.append(query)
        if query == "SELECT id, full_text FROM source;":
            return [{"id": k, "full_text": v} for k, v in self.sources.items()]
        if one := re.fullmatch(r"SELECT id, full_text FROM (source:\w+);", query):
            key = one.group(1)
            return [{"id": key, "full_text": self.sources[key]}] if key in self.sources else []
        if one := re.fullmatch(r"SELECT id, content FROM source_embedding WHERE source = (source:\w+);", query):
            return [{"id": k, "content": c["content"]} for k, c in self.of(one.group(1)).items()]
        if query == "SELECT array::len(embedding) AS width FROM source_embedding;":
            return [{"width": len(c["embedding"])} for c in self.chunks.values()]
        raise AssertionError(f"unexpected query: {query[:80]}")

    def sql(self, query: str) -> list:
        self.statements.append(query)
        if chunk := re.fullmatch(
            r'UPDATE (source_embedding:\w+) SET content = "(.*)", embedding = \[(.*)\];', query, re.S
        ):
            self.chunks[chunk.group(1)]["content"] = unescaped(chunk.group(2))
            self.chunks[chunk.group(1)]["embedding"] = [float(x) for x in chunk.group(3).split(",")]
            return []
        if gone := re.fullmatch(r"DELETE (source_embedding:\w+);", query):
            del self.chunks[gone.group(1)]
            return []
        if text := re.fullmatch(r'UPDATE (source:\w+) SET full_text = "(.*)";', query, re.S):
            self.sources[text.group(1)] = unescaped(text.group(2))
            return []
        raise AssertionError(f"unexpected statement: {query[:80]}")


@pytest.fixture
def db(monkeypatch):
    database = Database()
    for module in (clean_transcripts, reindex):
        monkeypatch.setattr(module, "rows", database.rows)
        monkeypatch.setattr(module, "sql", database.sql)
    monkeypatch.setattr(reindex, "embed", lambda texts: [[0.5] * reindex.WIDTH for _ in texts])
    return database


@pytest.fixture
def library(db):
    """Two transcripts with loops, one without, and a document that repeats itself."""
    db.add("source:looped", video(lesson(60) + looping(LOOP, 250, start=180.0) + lesson(20, start=700.0)))
    db.add("source:heard", recording(lesson(40) + looping("thank you", 80, start=120.0)))
    db.add("source:clean", video(lesson(50)))
    db.add("source:notes", "Document: chant.md\n\n[¶ 1]\n" + "we go round and round " * 20)
    return db


def backups(tmp_path, hours_ago: float = 1.0, checked: bool = True):
    folder = tmp_path / "backups" / "2026-09-14T08-00-00"
    folder.mkdir(parents=True)
    made = datetime.now(timezone.utc) - timedelta(hours=hours_ago)
    (folder / "manifest.json").write_text(
        json.dumps({"made": made.isoformat(), "checked": made.isoformat() if checked else None})
    )
    return tmp_path / "backups"


def apply(tmp_path, *extra: str) -> int:
    where = tmp_path / "backups"
    if not where.exists():
        backups(tmp_path)
    return clean_transcripts.main(["--apply", "--backups", str(where), *extra])


# ======================================================================
# The dry run
# ======================================================================


def test_the_dry_run_lists_each_transcript_and_writes_nothing(library, capsys):
    before = dict(library.sources)
    assert clean_transcripts.main([]) == 0
    out = capsys.readouterr().out

    assert "source:looped" in out and "source:heard" in out
    assert "source:clean" not in out and "source:notes" not in out
    assert f'"{LOOP}" x250' in out
    assert "2 of 3 transcripts with repetition loops" in out
    assert "1 other source is not a transcript and was left alone." in out
    assert "backup.py" in out and "--apply" in out

    assert library.writes == [], "a dry run wrote to the database"
    assert library.sources == before


def test_the_dry_run_does_not_print_the_texts(library, capsys):
    """An id, two sizes and a quoted phrase: enough to decide, and nothing a
    screen share or a log file should carry."""
    clean_transcripts.main([])
    out = capsys.readouterr().out
    assert not any(sentence in out for sentence in SPEECH)
    assert out.count(LOOP) == 1
    assert max(len(line) for line in out.splitlines()) < 160


def test_the_dry_run_counts_what_the_cut_would_take(library):
    found, counts = clean_transcripts.survey(clean_transcripts.load())
    assert [f.source for f in found] == ["source:looped", "source:heard"]
    assert counts == {
        "transcripts": 3,
        "others": 1,
        "characters": sum(len(library.sources[s]) for s in ("source:looped", "source:heard", "source:clean")),
    }
    looped = found[0]
    assert looped.before == len(library.sources["source:looped"])
    assert looped.after == len(repetition.collapse_text(library.sources["source:looped"])[0])


# ======================================================================
# The backup it will not run without
# ======================================================================


@pytest.mark.parametrize(
    "prepare, why",
    [
        (lambda tmp_path: tmp_path / "backups", "there is no backup"),
        (lambda tmp_path: backups(tmp_path, checked=False), "has not been checked"),
        (lambda tmp_path: backups(tmp_path, hours_ago=30), "30 hours old"),
    ],
)
def test_apply_refuses_without_a_recent_backup_somebody_restored(library, capsys, tmp_path, prepare, why):
    where = prepare(tmp_path)
    assert clean_transcripts.main(["--apply", "--backups", str(where)]) == 1
    out = capsys.readouterr().out
    assert "Refusing to rewrite anything" in out
    assert why in out
    assert "uv run python e-schooling/tools/backup.py" in out
    assert library.statements == [], "it read or wrote before checking the backup"


def test_a_fresh_checked_backup_is_enough(tmp_path):
    where = backups(tmp_path, hours_ago=2)
    assert clean_transcripts.backup_problem(where) is None
    later = datetime.now(timezone.utc) + timedelta(hours=23)
    assert "hours old" in (clean_transcripts.backup_problem(where, now=later) or "")


# ======================================================================
# Applying
# ======================================================================


def test_apply_rewrites_the_text_and_the_chunks_that_carried_the_loop(library, tmp_path, capsys):
    original = library.sources["source:looped"]
    before = {k: dict(c) for k, c in library.of("source:looped").items()}
    looped_chunks = [k for k, c in before.items() if LOOP in c["content"]]

    assert apply(tmp_path) == 0
    out = capsys.readouterr().out

    text = library.sources["source:looped"]
    assert text == repetition.collapse_text(original)[0]
    assert text.count(LOOP) == 2
    assert all(sentence in text for sentence in SPEECH)
    assert library.sources["source:heard"].lower().count("thank you") == 2

    chunks = library.of("source:looped")
    _, loops = repetition.collapse_text(original)
    for chunk in chunks.values():
        assert not repetition.collapse_text(chunk["content"])[1].changed, "a chunk still loops"
        assert not repetition.nothing_but(chunk["content"], loops.loops), "a chunk of pure loop stayed"
    assert any(k not in chunks for k in looped_chunks), "no chunk that was only loop was deleted"
    said = " ".join(c["content"] for c in chunks.values())
    assert all(sentence in said for sentence in SPEECH), "speech went missing from the index"
    # Embedded again exactly when its text changed: never a new text under the
    # old vector, and never a vector recomputed for nothing.
    for key, chunk in chunks.items():
        if chunk["content"] == before[key]["content"]:
            assert chunk == before[key], "a chunk the cut did not reach was rewritten"
        else:
            assert chunk["embedding"] == [0.5] * reindex.WIDTH, "new text kept the old vector"
    assert any(chunk != before[key] for key, chunk in chunks.items())
    assert "Done:" in out


def test_a_rewritten_chunk_gets_its_text_and_its_vector_in_one_statement(library, tmp_path):
    """Two statements would leave a window where a chunk says one thing and is
    embedded as another — and an interruption would make it permanent, because
    the next run would see clean text and have nothing to redo."""
    apply(tmp_path)
    for statement in library.writes:
        if statement.startswith("UPDATE source_embedding:"):
            assert ' SET content = "' in statement and "embedding = [" in statement


def test_the_chunks_are_written_before_the_text(library, tmp_path):
    apply(tmp_path)
    for source in ("source:looped", "source:heard"):
        suffix = source.split(":")[1]
        mine = [i for i, s in enumerate(library.writes) if f"source_embedding:{suffix}c" in s.split(" ")[1]]
        text = [i for i, s in enumerate(library.writes) if s.startswith(f"UPDATE {source} ")]
        assert mine and text and max(mine) < text[0]


def test_sources_without_loops_and_documents_are_not_written_at_all(library, tmp_path):
    notes, clean = library.sources["source:notes"], library.sources["source:clean"]
    apply(tmp_path)
    assert not [s for s in library.writes if "source:notes" in s or "source:clean" in s]
    assert not [s for s in library.writes if "notesc" in s or "cleanc" in s]
    assert library.sources["source:notes"] == notes and library.sources["source:clean"] == clean


def test_a_second_apply_finds_nothing_and_writes_nothing(library, tmp_path, capsys):
    apply(tmp_path)
    library.statements.clear()
    capsys.readouterr()

    assert apply(tmp_path) == 0
    assert library.writes == []
    assert "0 of 3 transcripts with repetition loops" in capsys.readouterr().out


def test_an_interrupted_run_leaves_the_text_to_be_found_again(library, tmp_path, monkeypatch):
    """The database falls over halfway through the first transcript: its chunks
    are rewritten and embedded, and the deletes never happen. Its text still has
    the loop, so the next run finds the source and finishes it."""
    real = library.sql
    failed: list[str] = []

    def flaky(query: str) -> list:
        if query.startswith("DELETE") and not failed:
            failed.append(query)
            raise RuntimeError("the database fell over")
        return real(query)

    monkeypatch.setattr(clean_transcripts, "sql", flaky)
    looped = library.sources["source:looped"]
    with pytest.raises(RuntimeError):
        apply(tmp_path)
    assert failed, "the run never reached a delete"
    assert library.sources["source:looped"] == looped, "the text was rewritten before its chunks"

    monkeypatch.setattr(clean_transcripts, "sql", real)
    assert apply(tmp_path) == 0
    assert library.sources["source:looped"].count(LOOP) == 2
    loops = repetition.collapse_text(looped)[1].loops
    assert not any(
        repetition.nothing_but(c["content"], loops) for c in library.of("source:looped").values()
    ), "the chunks the first run did not get to were left behind"


def test_one_source_at_a_time(library, tmp_path):
    assert apply(tmp_path, "--source", "source:heard") == 0
    assert library.sources["source:heard"].lower().count("thank you") == 2
    assert library.sources["source:looped"].count(LOOP) == 250


@pytest.mark.parametrize("given", ["student_profile:abc", "source:x; DELETE source", "source"])
def test_only_a_source_id_is_taken(library, capsys, given):
    """It is interpolated into a query, so it is checked before anything else."""
    assert clean_transcripts.main(["--source", given]) == 1
    assert library.statements == []


def test_a_mixed_index_afterwards_is_reported_and_fails_the_run(library, tmp_path, capsys):
    library.chunks["source_embedding:strayc0"] = {
        "source": "source:stray", "content": "old", "embedding": [0.1] * 768
    }
    assert apply(tmp_path) == 1
    assert "reindex.py" in capsys.readouterr().out


# ======================================================================
# Deciding what happens to each chunk
# ======================================================================


def test_each_chunk_is_rewritten_deleted_or_left_alone():
    text = video(lesson(10) + looping(LOOP, 60, start=30.0) + lesson(10, start=200.0))
    _, collapsed = repetition.collapse_text(text)
    chunks = [
        {"id": "source_embedding:a", "content": "[0:00] " + " ".join(SPEECH)},
        {"id": "source_embedding:b", "content": "[0:27] " + SPEECH[0] + " " + f"{LOOP} " * 30},
        {"id": "source_embedding:c", "content": "faces, right? " + f"{LOOP} " * 20 + "\n\n[1:10] " + f"{LOOP} " * 10},
        {"id": "source_embedding:d", "content": f"{LOOP} " * 3 + "\n\n[3:20] " + SPEECH[1]},
    ]
    rewrite, drop = clean_transcripts.plan_chunks(chunks, collapsed)

    assert drop == ["source_embedding:c"], "only the chunk that was nothing but loop goes"
    assert [c["id"] for c in rewrite] == ["source_embedding:b"]
    assert rewrite[0]["content"].count(LOOP) == 2
    assert rewrite[0]["content"].startswith("[0:27] " + SPEECH[0])
