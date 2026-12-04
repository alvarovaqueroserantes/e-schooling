# 004 — Why asking does not use the legacy project's `ask`

**Date:** 2026-09-08 · **Status:** accepted · **Stage:** D (asking)

## Context

Open Notebook already ships an `ask`: it breaks the question into several
searches, answers each one and writes a final answer with citations. Reusing it
was the first thing to weigh, because writing our own means duplicating the most
delicate part of the product.

It was measured before writing anything, and three things came out.

## 1. It cites material we generated ourselves

`open_notebook/graphs/ask.py` calls `vector_search(term, 10, True, True)` with
both flags hard-coded: it searches sources **and notes**. And even if they were
turned off, it would not be enough: the `source_insight` records —our teaching
guides— hang off a source, so they come in through the sources door. Checked
with a direct search: for `pirámides de Egipto` (“Egyptian pyramids”), the top <!-- english-guard: allow -->
three results were a story and a quiz we had generated ourselves.

An answer resting on them would be **citing the model back to itself**. For a
product whose promise is that the adult can check where every claim comes from,
that is not a detail: it is the opposite of what it promises.

Here only the original transcripts count as evidence.

## 2. Its citations point at the whole document, and here there are minutes

The legacy `ask` returns `[source:xxx]` embedded in the text. Our material is
videos with `[mm:ss]` marks inserted at ingestion, and all of Stage 2 went into
getting a citation to lead to the exact minute.

Doing the retrieval here tells us **which passage** answered, not just which
document, so the citation can lead to the second. It is the same decision as in
`anchor_citations.py`, for the same reason: a citation that cannot be opened
cannot be checked.

## 3. Searching in Spanish does not find material in English

The finding that shapes the design most, and it has nothing to do with `ask` but
with the index. The index was built with `nomic-embed-text`, which is weak across
languages. Measured on this material, with the same question asked in Spanish
and in English:

| Question | First result | Similarity |
|---|---|---|
| `¿por qué las pirámides no eran tumbas?` | *Hubris: The Arrogance That Destroys Democracies* | 0.47 |
| `why the pyramids were not tombs` | *The Pyramids Were Never Tombs* | 0.76 |

The product is in Spanish and the material in English, so **this is the normal
case, not a rare one**. That is why the first step turns the question into
search terms in several languages before searching.

Switching the embedding model to `bge-m3` —which is multilingual— was ruled out,
because it would force reindexing the 96 sources and changing the legacy
configuration. Translating the query costs one small call and touches nothing.

## Decision

Retrieve and write the answer here, in `e-schooling/server/ask.py`, with the
pattern this project already uses twice (the sequencer and `relevant_excerpt`):

1. **Terms** — a transformation of our own turns the question into 2-4 terms,
   the first in the question's language and the rest in English.
2. **Search** — `POST /api/search` for each term, sources only, discarding
   everything that does not start with `source:`.
3. **Write** — a transformation of our own receives the numbered passages and
   answers citing `[n]`.
4. **Check** — every `[n]` is verified to exist. Invented ones are removed from
   the text, and the screen says so.

Step 4 is not optional. The model is told it may only cite the passages it has;
all of this project's Stage 2 shows that saying so is not enough.

## What was not done

- **No streaming.** The legacy `ask` has an SSE version, with its buffer and its
  split lines. The synchronous one takes between thirty seconds and a minute and
  fits comfortably in one request; adding SSE would mean taking on the most
  fragile part in exchange for watching the words appear.
- **No conversation.** Each question is independent. Chaining turns requires
  deciding what context is carried along, and that changes what can be cited.
- **Isolation between families is still Stage E.** Unscoped, the search reaches
  all the material in the installation. Scoping to one subject already works,
  and it is flagged in the code so it is not forgotten.

## Consequences

- The two new prompts live in `e-schooling/prompts/`, under version control, and
  are installed with `e-schooling/tools/transformations.py`. Along the way the
  four earlier ones were rescued: they **lived only in the database**, the
  project's most expensive artifact, and were not in any repository.
- If the material is ever reindexed with a multilingual model, the terms step is
  no longer needed and can be removed without touching the rest.
