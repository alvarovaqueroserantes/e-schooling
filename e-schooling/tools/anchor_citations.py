"""Anchors every idea in a teaching guide to the passage that supports it.

Asking the model to cite does not work. Across four versions of the prompt it
systematically cited the following mark instead of the preceding one, and with
the guide in one language and the source in another it ended up translating the
quotes and presenting them as verbatim: sentences that exist nowhere.

Here the model no longer quotes. It writes the ideas, and this step searches, by
meaning, for the transcript block that best supports each one; it adds the minute
and the original text. The quote becomes exact by construction.

And there is a valuable side effect: if no part of the source resembles an idea
closely enough, the model made it up. This step flags it instead of letting it
through.

Usage:
    uv run python e-schooling/tools/anchor_citations.py --source source:xxx
    uv run python e-schooling/tools/anchor_citations.py --source source:xxx --dry-run
"""

from __future__ import annotations

import argparse
import os
import re
import sys

import marks
import models
import onclient
import settings

OLLAMA = settings.OLLAMA
# Overridable so models can be compared without touching the code:
#   ESCHOOLING_EMBED_MODEL=bge-m3:latest uv run python ...
EMBED_MODEL = os.environ.get("ESCHOOLING_EMBED_MODEL", "bge-m3:latest")

# The threshold is deliberately low: it only discards the indefensible.
#
# It was calibrated over 39 ideas from 7 videos of the channel, labelling by
# hand which were well anchored. The uncomfortable conclusion: no cut-off
# separates them cleanly. With bge-m3 the hits score 0.61-0.78 and the misses
# 0.57-0.72, so any useful threshold either lets misses through or discards
# hits.
#
# Hence the product decision: the similarity does not decide, it informs. It is
# shown next to each quote so the adult can weigh it while reviewing, which is
# the division of roles in document 03. A binary filter would fake a certainty
# the data does not support.
MIN_SIMILARITY = 0.50

# One pattern for every kind of mark: minutes for a recording, pages for a
# document. The vocabulary lives in `marks.py` so this scan does not have to
# grow a branch per format.
BLOCK = marks.SPLIT
# The model reorders sections and even copies the prompt's headings, but it
# always puts the reliability tag in. It works as an anchor for finding ideas
# whatever structure it decides to invent.
TAG = re.compile(r"\[(?:VERIFIED|DISPUTED|VERIFICABLE|DISCUTIDO)[^\]]*\]")
NOISE = re.compile(r"^[\s*#>\-—_]*$|^\*\*[A-ZÁÉÍÓÚÑ0-9 .,:()-]+\*\*:?\s*$")  # english-guard: allow


def extract_ideas(content: str) -> list[tuple[int, str]]:
    """A guide's ideas, as (line to insert the quote after, text).

    The reliability tag is the only mark the model places with any consistency,
    so it works as an anchor. But sometimes it leaves it on the same line as the
    idea and sometimes on the next one, so the way to do it is to look backwards
    from the tag instead of demanding a format.
    """
    lines = content.split("\n")
    found: list[tuple[int, str]] = []
    for i, line in enumerate(lines):
        if not TAG.search(line):
            continue
        # An idea carries the tag at the end ("Ra creates life. [VERIFIED]").
        # If the tag opens the line and long text follows, it is not an idea but
        # a warning from section 7 talking *about* an idea, and anchoring it to a
        # passage makes no sense.
        match = TAG.search(line)
        before = line[: match.start()].strip(" .*#>-—\t")
        after = line[match.end() :].strip(" .*#>-—\t")
        if len(before) < 12 and len(after) >= 12:
            continue

        text = TAG.sub("", line).strip(" .*#>-—\t")
        # The quote is always inserted after the tag, so as not to split the
        # idea in two when the model leaves it on separate lines.
        anchor_line = i
        if len(text) < 12:
            for j in range(i - 1, max(i - 4, -1), -1):
                candidate = TAG.sub("", lines[j]).strip(" .*#>-—\t")
                if len(candidate) >= 12 and not NOISE.match(lines[j]):
                    text = candidate
                    break
        # Strip the list numbering, which adds nothing to the meaning.
        text = re.sub(r"^\d+[.)]\s*", "", text).strip()
        if len(text) >= 12:
            found.append((anchor_line, text))
    return found


def get(path: str):
    """A read from the inherited API, with its credential attached."""
    return onclient.get(path)


def embed(texts: list[str]) -> list[list[float]]:
    """Kept as a name because five files import it; the work moved to `models`.

    Everything that leaves for a model goes through one door now, and that
    includes this — the question a family types reaches a provider through
    here, so it passes the same net as the rest.
    """
    return models.embed(texts, EMBED_MODEL)


def cosine(a: list[float], b: list[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b))
    na = sum(x * x for x in a) ** 0.5
    nb = sum(y * y for y in b) ** 0.5
    return dot / (na * nb) if na and nb else 0.0


def split_blocks(transcript: str) -> list[tuple[str, str]]:
    """Each block as (mark, text)."""
    out = []
    for chunk in BLOCK.split(transcript):
        chunk = chunk.strip()
        if not chunk.startswith("["):
            continue
        mark, _, body = chunk.partition("]")
        body = re.sub(r"\s+", " ", body).strip()
        if body:
            out.append((mark + "]", body))
    return out


def anchor(content: str, transcript: str) -> tuple[str, dict]:
    blocks = split_blocks(transcript)
    if not blocks:
        return content, {"anchored": 0, "unsupported": 0, "ideas": 0}

    lines = content.split("\n")
    ideas = extract_ideas(content)
    if not ideas:
        return content, {"anchored": 0, "unsupported": 0, "ideas": 0}

    block_vecs = embed([b for _, b in blocks])
    idea_texts = [text for _, text in ideas]
    idea_vecs = embed(idea_texts)

    stats = {"anchored": 0, "unsupported": 0, "ideas": len(ideas)}
    additions: dict[int, str] = {}
    for (line_no, _), vec, text in zip(ideas, idea_vecs, idea_texts):
        scored = sorted(
            ((cosine(vec, bv), i) for i, bv in enumerate(block_vecs)), reverse=True
        )
        score, best = scored[0]
        if score < MIN_SIMILARITY:
            additions[line_no] = (
                f"> **[UNSUPPORTED — similarity {score:.2f}]** No passage in the "
                f"source supports this idea. The model probably invented it."
            )
            stats["unsupported"] += 1
        else:
            mark, body = blocks[best]
            excerpt = body[:240] + ("..." if len(body) > 240 else "")
            additions[line_no] = f'> "{excerpt}" {mark}  _(similarity {score:.2f})_'
            stats["anchored"] += 1

    out = []
    for i, line in enumerate(lines):
        out.append(line)
        if i in additions:
            out.append(additions[i])
    return "\n".join(out), stats


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--source", required=True)
    ap.add_argument("--notebook", help="only if the source does not declare its notebook")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    source = get(f"/api/sources/{args.source}")
    transcript = source.get("full_text") or ""
    insights = get(f"/api/sources/{args.source}/insights")
    if not insights:
        print("this source has no generated guide")
        return 1

    for insight in insights:
        fixed, stats = anchor(insight.get("content") or "", transcript)
        print(
            f"{source['title'][:46]:48} ideas {stats['ideas']} | "
            f"anchored {stats['anchored']} | unsupported {stats['unsupported']}"
        )
        if args.dry_run:
            print("\n--- result (dry run) ---")
            start = fixed.find("3. Ideas")
            print(fixed[start : start + 1500] if start > 0 else fixed[:1500])
        else:
            # Insights are not editable through the API (only GET and DELETE),
            # so the anchored version is saved as a notebook note: it also stays
            # visible in the interface next to the sources.
            notebooks = source.get("notebooks") or []
            notebook_id = (
                notebooks[0]["id"] if isinstance(notebooks[0], dict) else notebooks[0]
            ) if notebooks else args.notebook
            note = onclient.post("/api/notes", {
                "title": f"Teaching guide — {source['title'][:60]}",
                "content": fixed,
                "note_type": "ai",
                "notebook_id": notebook_id,
            })
            print(f"saved as a note: {note.get('id')}")
    return 0


def relevant_excerpt(transcript: str, focus: str, budget: int = 20000) -> str:
    """The part of the transcript that matters for one particular objective.

    With long transcripts the model stops following the structure it is asked
    for. Measured on the most troublesome source in the channel: at 28,498
    characters it returned zero tags, at 14,000 it returned six and at 8,000,
    ten.

    **The explanation that used to be written here was wrong, and it is worth
    keeping the correction.** It said the context had room to spare because it
    was 16,384 tokens. It was 8,192: `Modelfile.eschooling` declares
    16,384 and esperanto overrides it on every request with its own default, so
    the number in the Modelfile had never once taken effect. Ollama was
    truncating, and said so in its log —

        msg="truncating input prompt" limit=8192 prompt=8426 keep=4

    — where `keep=4` means four tokens of the front survived, and the front is
    where the instructions are. That is the zero-tag cliff at 28,498 characters,
    and `context_window.py` is what fixes it.

    The gentler slope is real and is a separate thing: six tags at 14,000 and
    ten at 8,000 are both far inside any window, so attention to the
    instructions really does dilute as the input grows. **That** is what this
    budget is for, and it is why the budget did not simply rise with the window.

    The 20,000 comes from auditing the channel: the eight weeks with sources of
    16,600 to 22,500 characters produced between 6 and 9 anchored ideas, and the
    only one that failed was the 28,498-character one. Cutting any lower would
    spoil guides that already worked; raising it trades citations for coverage.

    So the same pattern as in the sequencer applies: retrieve before generating.
    The blocks closest to the session's objective are chosen and returned in
    chronological order, keeping their timestamps so the later anchoring goes on
    working.

    Besides fixing the failure, this focuses the guide on what that week is after
    instead of on the whole video.
    """
    if len(transcript) <= budget:
        return transcript
    blocks = split_blocks(transcript)
    if not blocks:
        return transcript[:budget]

    vectors = embed([b for _, b in blocks])
    focus_vec = embed([focus])[0]
    ranked = sorted(
        ((cosine(focus_vec, v), i) for i, v in enumerate(vectors)), reverse=True
    )
    chosen, total = set(), 0
    for _, i in ranked:
        length = len(blocks[i][1]) + 12
        if total + length > budget:
            continue
        chosen.add(i)
        total += length
    if not chosen:
        return transcript[:budget]

    parts = [f"{blocks[i][0]} {blocks[i][1]}" for i in sorted(chosen)]
    return (
        "[Selected fragments of the transcript, in chronological order. "
        "Gaps between marks are parts left out as not relevant.]\n\n"
        + "\n\n".join(parts)
    )


if __name__ == "__main__":
    sys.exit(main())
