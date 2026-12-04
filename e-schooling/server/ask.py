"""Answering questions about the material, with the source behind every claim.

Phase D. The inherited project already ships an `ask` and it is not used here,
for two reasons measured before anything was written:

**1. It cites the material we generated ourselves.** Its search includes the
`source_insight` rows — the teaching guides — and the notes, which are text a
model wrote. An answer resting on those would be citing the model to itself.
Here only the original transcripts count as evidence.

**2. Its citations are of the whole document.** It returns `[source:xxx]`, and
this household's material carries position marks. Doing the retrieval here means
knowing *which passage* answered, so the quote can lead to the exact place —
which is what makes it checkable, the same decision as in
`anchor_citations.py`.

That last part was written when a video was the only kind of source there was,
and it showed: this file had its own copy of the timestamp pattern, its own way
of reading the origin line, and a prompt that told the model every passage came
from a "video, minute X" — including the ones that came from page 47 of a PDF.
It reads `marks.py` now, like everything else that touches a position.

A third finding shaped the design and has since been half fixed. **The index used
to be weak across languages**: built with `nomic-embed-text`, a Spanish question
about the pyramids returned a video about democracy at 0.47 while the same
question in English found the right one at 0.71.

The index is `bge-m3` now, and that gap is gone — the same Spanish question finds
the right video, and Spanish and English score within a few hundredths of each
other.

**The terms step stays anyway, and not out of caution.** It was doing two jobs
and only one of them was translation. Measured after the reindex:

    “¿por qué las pirámides no eran tumbas?”   8 passages either way, 0 new  # english-guard: allow
    "what did Virgil actually believe about Rome"   4 → 10, five new sources
    “¿cómo se controlaba a la gente con los mitos?”  0 → 1  # english-guard: allow

The first line is the job that is now redundant. The other two are the job that
is not: asking for the same idea phrased more than one way finds material that
the question's own wording does not, whatever language it is in.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

from fastapi import HTTPException

sys.path.insert(0, str(Path(__file__).parent.parent / "tools"))
import marks as _marks  # noqa: E402
import models  # noqa: E402
import onclient  # noqa: E402

# How many passages are put in front of the model. Twelve fit comfortably in
# our own model's 16,384 tokens and leave room for a long answer.
PASSAGES = 12
# Below this the similarity says nothing.
#
# Recalibrated for `bge-m3`, whose scores sit in a narrower band than
# `nomic-embed-text`'s — the old 0.55 was measured against a different
# distribution and, kept, it cut real answers. Measured again after the reindex,
# on this material:
#
#     material this household does not have   0.38 – 0.49
#     material it does have                   0.46 – 0.63
#
# So 0.50: above everything that came back for sourdough, cricket and
# photosynthesis, and below the bulk of what actually answers. The two ranges do
# touch, which is why this only decides what to *stop* passing to the model —
# what answers is still decided by the model reading the passages.
MINIMUM_SCORE = 0.50
#: Any position mark, in the one vocabulary. It used to be minutes only, so a
#: passage from a document arrived with `[p. 47]` still sitting in the middle of
#: its text and no position of its own.
MARK = re.compile(rf"\[({_marks.BODY})\]")
# The first line `ingest_youtube` writes is "Video: <url>", and the first chunk
# of every transcript carries it inside. It makes a ridiculous quote.
#: The origin line, stripped off a chunk that happens to contain it. Every kind
#: of source writes one, and leaving it in makes the first passage of every
#: source quote a URL at the reader.
VIDEO_HEADER = re.compile(r"^(?:Video|Document|Book|Page):\s*\S+\s*")
CITATION = re.compile(r"\[(\d{1,2})\]")
NO_ANSWER = "The material you have loaded does not answer this."
NO_MATERIAL = (
    "You have not loaded any material yet, so there is nothing to search. "
    "Create a subject and add some videos."
)


def seconds(mark: str) -> int:
    parts = [int(p) for p in mark.split(":")]
    while len(parts) < 3:
        parts.insert(0, 0)
    return parts[0] * 3600 + parts[1] * 60 + parts[2]


def transformation(name: str) -> dict:
    for t in onclient.get("/api/transformations"):
        if t["name"] == name:
            return t
    raise HTTPException(
        503,
        f"the “{name}” transformation is missing. Install it with "
        "`uv run python e-schooling/tools/transformations.py`",
    )


def run_transformation(name: str, text: str) -> str:
    """The question path, now through the same door as everything else.

    It used to post straight to the API with no GPU check, no window check and
    no retry — the same models, weaker guards, on the one path a family reaches
    by typing. Worth saying plainly: this is where the child\'s name arrives
    when an adult asks “why does Nora keep getting confused about fractions?”,
    which is exactly the case the net in `models.py` exists for.
    """
    return models.generate(transformation(name)["id"], text).strip()


def search_terms(question: str) -> list[str]:
    """The question turned into search terms, phrased more than one way.

    With a guard: if the model returns something unusable — a paragraph
    explaining itself, an empty list — the question is searched as it stands.
    A worse result, but never none.
    """
    try:
        out = run_transformation("Search terms", question)
    except Exception:
        return [question]

    cleaned = []
    for line in out.split("\n"):
        t = line.strip(" -*0123456789.)\t«»\"")
        # A long line is the model explaining itself, not a search term.
        if 3 <= len(t) <= 120 and not t.endswith(":"):
            cleaned.append(t)
    return cleaned[:4] or [question]


def sources_of(notebooks: list[str]) -> set[str]:
    """The sources of some particular notebooks.

    The inherited search does not filter by notebook, so the filter is applied
    afterwards. It is the only way one family does not get a passage from
    another's video back as an answer.
    """
    ids: set[str] = set()
    for notebook_id in notebooks:
        offset = 0
        while True:
            listing = onclient.get(
                f"/api/sources?notebook_id={notebook_id}&limit=100&offset={offset}"
            )
            sources = listing if isinstance(listing, list) else listing.get("sources", [])
            ids |= {str(f["id"]) for f in sources}
            if len(sources) < 100:
                break
            offset += len(sources)
    return ids


def search(terms: list[str], only_in: set[str] | None) -> list[dict]:
    """The closest passages, from the transcripts and from nothing else."""
    found_rows: dict[tuple[str, str], dict] = {}

    for term in terms:
        try:
            answer = onclient.post(
                "/api/search",
                {
                    "query": term,
                    "type": "vector",
                    "limit": 10,
                    "search_sources": True,
                    "search_notes": False,
                    "minimum_score": MINIMUM_SCORE,
                },
            )
        except Exception:
            continue

        for r in answer.get("results") or []:
            source = str(r.get("parent_id") or r.get("id") or "")
            # `search_notes: False` is not enough: the `source_insight` rows —
            # our own guides — come in anyway because they hang off a source.
            if not str(r.get("id", "")).startswith("source:"):
                continue
            if only_in is not None and source not in only_in:
                continue
            for chunk in r.get("matches") or []:
                text = VIDEO_HEADER.sub("", re.sub(r"\s+", " ", str(chunk)).strip())
                if len(text) < 40:
                    continue
                mark = MARK.search(text)
                clean = MARK.sub("", text).strip()
                # The key is the content, not the source: the same video can be
                # loaded into two subjects — two different `source` rows — and
                # without this the answer cites the same passage twice under
                # different numbers, as though they were two pieces of evidence.
                key = (mark.group(1) if mark else "", clean[:120].lower())
                previous = found_rows.get(key)
                score = float(r.get("similarity") or 0)
                if previous and previous["similarity"] >= score:
                    continue
                found_rows[key] = {
                    "source": source,
                    "text": clean,
                    "mark": mark.group(1) if mark else None,
                    "similarity": score,
                }

    best = sorted(found_rows.values(), key=lambda p: -p["similarity"])[:PASSAGES]
    return best


def with_their_source(passages: list[dict]) -> list[dict]:
    """Adds each passage's title and where it came from.

    The origin is read by `marks.origin()` rather than by looking for “Video: ”,
    which is what this did and what quietly made every document a source with no
    address at all.
    """
    cache: dict[str, dict] = {}
    out = []
    for p in passages:
        if p["source"] not in cache:
            try:
                source = onclient.get(f"/api/sources/{p['source']}")
            except Exception:
                continue
            where = _marks.origin(source.get("full_text") or "") or {}
            cache[p["source"]] = {
                "heading": source.get("title"),
                "origin": where,
                # A document opens through this service, which is also where the
                # family check happens: the uploads folder is on no public path.
                "file_url": (
                    f"/api/material/{p['source']}/file"
                    if where.get("kind") in ("document", "book")
                    else None
                ),
            }
        out.append({**p, **cache[p["source"]]})
    return out


def link(passage: dict) -> str | None:
    """The address that opens this passage where it came from, if there is one.

    `marks.link()` decides, so a chapter and a paragraph produce nothing at all
    rather than a link to the top of a file — the same rule the guides follow.
    Falling back to the source's own address is right for a web page and a
    video and wrong for a document, whose "address" is a download.
    """
    where = passage.get("origin") or {}
    if passage.get("mark"):
        opened = _marks.link(
            passage["mark"], where, passage.get("file_url"), passage.get("text")
        )
        if opened:
            return opened
    if where.get("kind") == "video" and where.get("video_id"):
        return f"https://www.youtube.com/watch?v={where['video_id']}"
    if where.get("kind") == "page":
        return where.get("url")
    return None


#: What each kind of source is called when the passages are handed to the model.
#: It used to say "video" for everything, including PDFs, which is a small lie
#: the model then repeated to the family in its answer.
CALLED = {
    "video": "video",
    "document": "document",
    "book": "book",
    "page": "web page",
}


def draft_input(question: str, passages: list[dict]) -> str:
    """Exactly the text `draft()` sends to the "Grounded answer" transformation.

    Pure on purpose: no model and no API. `evaluate_models.py` builds its fixed
    inputs from this, so the models it compares read the same text a family's
    question produces.
    """
    lines = []
    for i, p in enumerate(passages, 1):
        kind = CALLED.get(str((p.get("origin") or {}).get("kind")), "source")
        where_from = f"{kind}: {p.get('heading') or 'untitled'}"
        place = _marks.read(p["mark"]) if p.get("mark") else None
        if place:
            where_from += f", {place['label']}"
        lines.append(f'[{i}] "{p["text"][:900]}" ({where_from})')
    return (
        "PASSAGES\n\n" + "\n\n".join(lines) + f"\n\nQUESTION: {question}\n\nANSWER:"
    )


def draft(question: str, passages: list[dict]) -> str:
    return run_transformation("Grounded answer", draft_input(question, passages))


def split_into_blocks(answer: str, how_many: int) -> tuple[list[dict], list[int]]:
    """The answer in paragraphs, with the citations split out from the text.

    It also returns the numbers the model invented. It is told it may only cite
    the passages it has, but saying so is not enough — the whole of phase 2 of
    this project is about exactly that — so it is checked: a citation out of
    range is removed from the text and reported instead of being rendered as if
    it existed.
    """
    invented: list[int] = []
    blocks: list[dict] = []

    for paragraph in re.split(r"\n\s*\n", answer.strip()):
        paragraph = paragraph.strip()
        if not paragraph:
            continue
        parts: list[dict] = []
        cursor = 0
        for m in CITATION.finditer(paragraph):
            number = int(m.group(1))
            before = paragraph[cursor : m.start()]
            if not 1 <= number <= how_many:
                invented.append(number)
                # The surrounding text is kept: the sentence is still useful,
                # what it cannot do is pretend to be supported.
                if before:
                    parts.append({"t": "text", "v": before})
                cursor = m.end()
                continue
            if before:
                parts.append({"t": "text", "v": before})
            parts.append({"t": "source", "n": number})
            cursor = m.end()
        rest = paragraph[cursor:]
        if rest:
            parts.append({"t": "text", "v": rest})
        if parts:
            blocks.append({"kind": "paragraph", "parts": parts})

    return blocks, sorted(set(invented))


def no_material(question: str) -> dict:
    return {
        "question": question,
        "blocks": [{"kind": "paragraph", "parts": [{"t": "text", "v": NO_MATERIAL}]}],
        "sources": [],
        "search_terms": [],
        "invented": [],
    }


def answer_question(question: str, notebooks: list[str]) -> dict:
    """Answers by searching **only** the notebooks it is given.

    The list is never optional: the caller has to have decided already which
    material this family may read. Letting it be optional was what made an
    unnarrowed search reach anyone's notebooks.
    """
    question = (question or "").strip()
    if not question:
        raise HTTPException(400, "type a question")
    if not notebooks:
        return no_material(question)

    only_in = sources_of(notebooks)
    terms = search_terms(question)
    passages = with_their_source(search(terms, only_in))

    if not passages:
        return {
            "question": question,
            "blocks": [{"kind": "paragraph", "parts": [{"t": "text", "v": NO_ANSWER}]}],
            "sources": [],
            "search_terms": terms,
            "invented": [],
        }

    answer = draft(question, passages)
    if not answer:
        raise HTTPException(502, "the model returned nothing; try again")

    blocks, invented = split_into_blocks(answer, len(passages))
    cited = {
        part["n"] for b in blocks for part in b["parts"] if part["t"] == "source"
    }

    return {
        "question": question,
        "blocks": blocks,
        # Only the sources the answer uses are listed. Showing all twelve that
        # were retrieved would suggest they all support it.
        "sources": [
            {
                "n": i,
                "heading": p.get("heading"),
                "text": p["text"][:300],
                "mark": (_marks.read(p["mark"]) or {}).get("label")
                if p.get("mark")
                else None,
                "similarity": round(p["similarity"], 2),
                "link": link(p),
            }
            for i, p in enumerate(passages, 1)
            if i in cited
        ],
        "search_terms": terms,
        "invented": invented,
    }
