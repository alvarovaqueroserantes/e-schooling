"""Gathers the data for choosing `anchor_citations.py`'s similarity threshold.

The threshold decides when an idea counts as supported by the source and when it
is flagged as invented. Setting it by eye is costly on both sides: too high and
it flags ideas that really are in the material, too low and it lets inventions
through with a citation that looks serious.

This script walks the guides already generated, computes for each idea the
similarity with the best block and with the runner-up, and dumps a table to be
read by hand. That reading is what picks the cut-off; without it you would only
be guessing with more decimal places.

Usage:
    uv run python e-schooling/tools/calibrate_threshold.py --notebook notebook:xxx -o review.md
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from anchor_citations import (  # noqa: E402
    cosine,
    embed,
    extract_ideas,
    get,
    split_blocks,
)


def collect(source_id: str) -> list[dict]:
    source = get(f"/api/sources/{source_id}")
    blocks = split_blocks(source.get("full_text") or "")
    insights = get(f"/api/sources/{source_id}/insights")
    if not blocks or not insights:
        return []

    rows: list[dict] = []
    block_vecs = embed([b for _, b in blocks])
    for insight in insights:
        ideas = extract_ideas(insight.get("content") or "")
        if not ideas:
            continue
        texts = [text for _, text in ideas]
        for vec, text in zip(embed(texts), texts):
            ranked = sorted(
                ((cosine(vec, bv), i) for i, bv in enumerate(block_vecs)), reverse=True
            )
            best, second = ranked[0], (ranked[1] if len(ranked) > 1 else (0.0, 0))
            mark, body = blocks[best[1]]
            rows.append({
                "source": source["title"][:44],
                "idea": text,
                "best": round(best[0], 3),
                "second": round(second[0], 3),
                "margin": round(best[0] - second[0], 3),
                "mark": mark,
                "block": body[:200],
            })
    return rows


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--notebook", required=True)
    ap.add_argument("-o", "--out", default="threshold-review.md")
    args = ap.parse_args()

    sources, offset = [], 0
    while True:
        page = get(f"/api/sources?notebook_id={args.notebook}&limit=100&offset={offset}")
        items = page if isinstance(page, list) else page.get("sources", [])
        if not items:
            break
        sources += [i["id"] for i in items]
        offset += len(items)
        if len(items) < 100:
            break

    rows: list[dict] = []
    for source_id in sources:
        # One failing source must not bring the whole calibration down: it is
        # noted and the run goes on, since the rest of the corpus still serves.
        try:
            found = collect(source_id)
        except Exception as e:
            print(f"  {source_id} failed: {type(e).__name__} {getattr(e, 'code', '')}", flush=True)
            continue
        if found:
            print(f"  {found[0]['source'][:44]:46} {len(found)} ideas", flush=True)
            rows += found
    if not rows:
        print("no guides generated yet")
        return 1

    rows.sort(key=lambda r: r["best"])
    out = [
        "# Review for calibrating the threshold",
        "",
        f"{len(rows)} ideas, ordered from lowest to highest similarity. Tick the",
        "`ok` column if the block really does support the idea.",
        "",
        "| ok | best | margin | idea | mark | anchored block |",
        "|---|---|---|---|---|---|",
    ]
    for r in rows:
        idea = r["idea"].replace("|", "/")[:90]
        block = r["block"].replace("|", "/").replace("\n", " ")[:150]
        out.append(
            f"|  | {r['best']} | {r['margin']} | {idea} | {r['mark']} | {block} |"
        )

    scores = [r["best"] for r in rows]
    out += [
        "",
        "## Distribution",
        "",
        f"- minimum {min(scores):.3f} · median {sorted(scores)[len(scores)//2]:.3f} · maximum {max(scores):.3f}",
    ]
    for low in (0.45, 0.50, 0.55, 0.60, 0.65):
        n = sum(1 for s in scores if s < low)
        out.append(f"- threshold {low:.2f}: would discard {n} of {len(rows)} ({n/len(rows):.0%})")

    Path(args.out).write_text("\n".join(out) + "\n", encoding="utf-8")
    print(f"\n{len(rows)} ideas -> {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
