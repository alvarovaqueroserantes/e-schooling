"""Re-embedding, where the dangerous state is the half-done one.

`nomic-embed-text` is 768 dimensions and `bge-m3` is 1024. A run that stops in
the middle leaves a table where some vectors are one width and some the other,
and a cosine across those is not "slightly worse search" — it is an error, or a
number that means nothing.

Which makes this the rare tool where **stopping cleanly is not good enough**.
Everything here is about the half:

  * a chunk already at the right width is skipped, so running it again after a
    failure carries on instead of starting over;
  * it counts the table to decide whether it worked, not what it did;
  * and when the two widths coexist it says so loudly, because that is the state
    where search is broken rather than merely worse.
"""

import pytest
import reindex
from reindex import WIDTH


@pytest.fixture
def store(monkeypatch):
    """The embedding table, as a list of (id, content, vector)."""
    table: dict[str, dict] = {}

    def rows(query: str):
        if "array::len(embedding) AS width" in query:
            return [{"width": len(r["embedding"])} for r in table.values()]
        if f"array::len(embedding) != {WIDTH}" in query:
            return [
                {"id": k, "content": r["content"]}
                for k, r in table.items()
                if len(r["embedding"]) != WIDTH
            ]
        return []

    def sql(query: str):
        if query.startswith("UPDATE "):
            key = query.split()[1]
            table[key]["embedding"] = [0.0] * WIDTH
        return []

    monkeypatch.setattr(reindex, "rows", rows)
    monkeypatch.setattr(reindex, "sql", sql)
    return table


def fill(store, old: int, new: int) -> None:
    for i in range(old):
        store[f"source_embedding:old{i}"] = {"content": f"c{i}", "embedding": [0.0] * 768}
    for i in range(new):
        store[f"source_embedding:new{i}"] = {"content": f"d{i}", "embedding": [0.0] * WIDTH}


def embedder(width: int = WIDTH):
    return lambda texts: [[0.1] * width for _ in texts]


def test_it_re_embeds_what_is_stale_and_leaves_the_rest(store, monkeypatch):
    fill(store, old=70, new=30)
    monkeypatch.setattr(reindex, "embed", embedder())
    out = reindex.reindex(report=lambda *a, **k: None)
    assert out["chunks"] == 70, "it touched the ones already done"
    assert out["at_width"] == 100
    assert out["left"] == 0
    assert reindex.widths() == {WIDTH: 100}


def test_running_it_again_after_a_failure_carries_on(store, monkeypatch):
    """The whole reason it is resumable: a half-done table is a broken search,
    and starting over would mean re-embedding what already worked."""
    fill(store, old=100, new=0)
    calls = []

    def flaky(texts):
        calls.append(len(texts))
        if len(calls) == 2:
            raise RuntimeError("the embedder fell over")
        return [[0.1] * WIDTH for _ in texts]

    monkeypatch.setattr(reindex, "embed", flaky)
    with pytest.raises(RuntimeError):
        reindex.reindex(report=lambda *a, **k: None)
    part = reindex.widths()
    assert part[WIDTH] > 0 and part[768] > 0, "nothing was written before it fell"

    monkeypatch.setattr(reindex, "embed", embedder())
    out = reindex.reindex(report=lambda *a, **k: None)
    assert out["left"] == 0
    assert out["chunks"] < 100, "it started over instead of carrying on"


def test_a_table_already_done_is_not_re_embedded(store, monkeypatch):
    fill(store, old=0, new=40)
    monkeypatch.setattr(reindex, "embed", embedder())
    out = reindex.reindex(report=lambda *a, **k: None)
    assert out == {"chunks": 0, "already": 40}


def test_a_model_of_the_wrong_width_stops_rather_than_filling_the_table(store, monkeypatch):
    """Pointing this at a 768-dimension model would rewrite every row to the
    width it was trying to leave, and report success."""
    fill(store, old=10, new=0)
    monkeypatch.setattr(reindex, "embed", embedder(width=768))
    with pytest.raises(SystemExit) as why:
        reindex.reindex(report=lambda *a, **k: None)
    assert "768 dimensions" in str(why.value)


def test_getting_back_a_different_number_of_vectors_stops(store, monkeypatch):
    """Pairing the wrong vector with the wrong chunk is worse than stopping,
    and it is silent: every row still has a vector of the right width."""
    fill(store, old=10, new=0)
    monkeypatch.setattr(reindex, "embed", lambda texts: [[0.1] * WIDTH])
    with pytest.raises(SystemExit) as why:
        reindex.reindex(report=lambda *a, **k: None)
    assert "got 1" in str(why.value)


def test_the_widths_are_counted_from_the_table_and_not_from_the_run(store):
    """What makes the search work is the state of the table, including whatever
    an earlier interrupted run left behind."""
    fill(store, old=3, new=7)
    assert reindex.widths() == {768: 3, WIDTH: 7}
    assert len(reindex.widths()) == 2, "two widths is the broken state"


def test_a_mixed_table_is_reported_as_broken(store, monkeypatch):
    """Not "still going": broken. A cosine across two widths is not a worse
    answer, it is not an answer."""
    fill(store, old=5, new=5)
    said: list[str] = []
    monkeypatch.setattr(reindex, "embed", lambda texts: [[0.1] * WIDTH for _ in texts])

    real_sql = reindex.sql
    written = {"n": 0}

    def half(query):
        # Simulate a run that writes only some of what it was asked to.
        if query.startswith("UPDATE ") and written["n"] >= 2:
            return []
        written["n"] += 1
        return real_sql(query)

    monkeypatch.setattr(reindex, "sql", half)
    out = reindex.reindex(report=lambda m, *a, **k: said.append(m))
    assert out["left"] == 3
    assert any("still the old width" in m for m in said)
    assert any("run it again" in m for m in said)
