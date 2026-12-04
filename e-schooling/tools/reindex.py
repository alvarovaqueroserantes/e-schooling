"""Re-embedding the material with `bge-m3`, without leaving it half done.

`nomic-embed-text` built the inherited search index, and it is weak across
languages — which matters here because the interface is in one language and a
family may well ask in another. Measured on this installation, before touching
anything:

    “¿por qué las pirámides no eran tumbas?”  → a video about democracy   0.47  # english-guard: allow
    "why the pyramids were not tombs"         → the right video           0.71

`bge-m3` is already used for anchoring, precisely for this. The roadmap has asked
for the reindex since it was written; what it costs is re-embedding every chunk.

**The dangerous part is not the embedding, it is the half.** `nomic` is 768
dimensions and `bge-m3` is 1024, so a run that stops in the middle leaves a table
where some vectors are one width and some the other — and a cosine across those
is not "slightly worse search", it is an error or a number that means nothing.

So the whole design is about the half:

  * it is **resumable**. A chunk already at the right width is skipped, so
    running it again after a failure carries on rather than starting over.
  * it **verifies before it says it worked**, by counting the widths in the
    table rather than by counting what it did.
  * and it says how many are left when it has not finished, because "1,200 of
    1,547" is the number that tells you the search is currently broken.

Usage:
    reindex.py --check
    reindex.py
"""

from __future__ import annotations

import argparse
import sys
import time
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from anchor_citations import EMBED_MODEL, embed  # noqa: E402
from migrate import rows, sql  # noqa: E402
from progress import Reporter, print_progress  # noqa: E402

#: How many chunks go in one call to the embedder. Small enough that a failure
#: costs little, big enough that 1,547 chunks is not 1,547 round trips.
BATCH = 32

#: What `bge-m3` returns. Written down so the check is against a number and not
#: against "whatever the first row happens to be".
WIDTH = 1024


def widths() -> Counter:
    """How wide the stored vectors are, counted. The only honest progress bar.

    Counted from the table and not from what this run did, because what makes
    the search work is the state of the table — including whatever a previous
    interrupted run left behind.
    """
    found = rows(
        "SELECT array::len(embedding) AS width FROM source_embedding;"
    )
    return Counter(int(r["width"]) for r in found if r.get("width") is not None)


def escaped(value: str) -> str:
    return str(value).replace("\\", "\\\\").replace('"', '\\"')


def re_embed(
    chunks: list[dict],
    report: Reporter | None = None,
    with_content: bool = False,
) -> int:
    """Embeds each chunk's `content` and writes the vector back, in batches.

    The loop `reindex()` has always run, lifted out so the other tool that
    changes what a chunk says, `clean_transcripts.py`, embeds the same way
    instead of keeping a second copy: the same batches, the same model and the
    same two refusals. `with_content` writes the new text in the same statement
    as its vector, so no chunk is ever left saying one thing while embedded as
    another.
    """
    say = report or print_progress
    total = len(chunks)
    done = 0
    for at in range(0, total, BATCH):
        chunk = chunks[at : at + BATCH]
        vectors = embed([c.get("content") or "" for c in chunk])
        if len(vectors) != len(chunk):
            # Not recoverable by carrying on: pairing the wrong vector with the
            # wrong chunk is worse than stopping, and silent.
            raise SystemExit(
                f"asked for {len(chunk)} vectors and got {len(vectors)}"
            )
        for row, vector in zip(chunk, vectors):
            if len(vector) != WIDTH:
                raise SystemExit(
                    f"{EMBED_MODEL} returned {len(vector)} dimensions, expected {WIDTH}"
                )
            text = f'content = "{escaped(row.get("content") or "")}", ' if with_content else ""
            sql(f"UPDATE {row['id']} SET {text}embedding = {list(vector)};")
        done += len(chunk)
        say(f"  {done} of {total}", done, total)
    return done


def reindex(report: Reporter | None = None) -> dict:
    """Re-embeds every chunk that is not already the right width."""
    say = report or print_progress
    before = widths()
    stale = [w for w in before if w != WIDTH]
    if not stale:
        say(f"all {before[WIDTH]} chunks are already {WIDTH}-wide; nothing to do")
        return {"chunks": 0, "already": before[WIDTH]}

    pending = rows(
        f"SELECT id, content FROM source_embedding "
        f"WHERE array::len(embedding) != {WIDTH};"
    )
    total = len(pending)
    say(
        f"{total} chunks to re-embed with {EMBED_MODEL} "
        f"(currently {', '.join(f'{n} at {w}' for w, n in sorted(before.items()))})",
        0, total,
    )

    started = time.time()
    done = re_embed(pending, say)

    after = widths()
    left = sum(n for w, n in after.items() if w != WIDTH)
    say(
        f"  {time.time() - started:.0f}s | {after[WIDTH]} chunks at {WIDTH}"
        + (f" · {left} still not" if left else ""),
        total, total,
    )
    if left:
        # Said loudly, because this is the state where search is broken rather
        # than merely worse.
        say(
            f"  WARNING: {left} chunks are still the old width. Search mixes two "
            "kinds of vector until this finishes — run it again."
        )
    return {"chunks": done, "at_width": after[WIDTH], "left": left}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true", help="only say what is there")
    args = ap.parse_args()

    if args.check:
        found = widths()
        for width, count in sorted(found.items()):
            mark = "  (bge-m3)" if width == WIDTH else "  (old)"
            print(f"{count:6} chunks at {width}{mark}")
        mixed = len(found) > 1
        print("\nMIXED — search is broken until this is one width" if mixed else "")
        return 1 if mixed else 0

    reindex()
    return 0


if __name__ == "__main__":
    sys.exit(main())
