# 021 — Reindexing with bge-m3, and the step that was not redundant

**Date:** 2026-09-09 · **Status:** accepted · **Stage:** cross-cutting

## Context

The inherited search index was built with `nomic-embed-text`, which is weak
across languages — and this product has its interface in one language and its
material in another. Measured before touching anything, reproducing document 18,
with the same question asked in Spanish and in English:

    "¿por qué las pirámides no eran tumbas?"  → a video about democracy   0.47
    "why the pyramids were not tombs"         → the right video           0.71

`bge-m3` is already used for anchoring precisely because of this.

## Decision

### 1. Reindex, and treat the halfway point as the danger

`nomic` is 768 dimensions and `bge-m3` is 1024. A run that stops halfway leaves a
table with vectors of two different widths, and a cosine between those two **is
not a slightly worse search: it is an error, or a number that means nothing**.

So the whole tool is designed around the halfway point: it is **resumable** (a
chunk already at the right width is skipped), it **verifies against the table**
and not against what it did, and it **says how many are left** when it has not
finished, because "1200 of 1547" is the number that warns you the search is
broken right now.

`--check` exits with code 1 if the widths are mixed.

### 2. And change the default model, or it breaks again on its own

Reindexing is not enough: the next source that comes in is embedded with the
default model. If that is still `nomic`, it writes 768 and mixes the table again.
`bge-m3` was registered in the inherited registry and made the default.

### 3. The threshold was calibrated for a different distribution

`MINIMUM_SCORE` in `server/ask.py`, then 0.55, was measured against `nomic`'s
numbers. `bge-m3`'s live in a narrower band, so that same 0.55 **cut off good
answers**: a question in Spanish about control through myths returned **zero
passages**.

Measured again after reindexing:

| | |
|---|---|
| material this household does **not** have | 0.38 – 0.49 |
| material it **does** have | 0.46 – 0.63 |

So 0.50: above everything that came back for "sourdough bread", "the rules of
cricket" and "photosynthesis", and below the bulk of what actually answers. With
that threshold, that same question goes from 0 to **5 passages**.

The two bands touch, which is why the threshold only decides what to **stop
passing** to the model. What answers is still decided by the model reading the
passages.

## What the roadmap took for granted, and was not so

The roadmap said that reindexing "removes the query translation step". Measured
after reindexing, with the terms step on and off:

| Question | Without terms | With terms |
|---|---|---|
| `¿por qué las pirámides no eran tumbas?` (Spanish: why the pyramids were not tombs) | 8 passages | 8 passages, 0 new sources |
| "what did Virgil actually believe about Rome" | 4 passages | 10 passages, **5 new sources** |
| `¿cómo se controlaba a la gente con los mitos?` (Spanish: how people were controlled with myths) | 0 passages | 1 passage <!-- english-guard: allow --> |

The first line is the work that was indeed redundant: across languages, `bge-m3`
gets there on its own. The other two are the work that was not: **asking for the
same idea phrased several ways finds material that the question's own wording
does not**, and that had nothing to do with language.

The step stays. Deleting it to square with a document would have cost measurable
recall.

## Consequences

1,547 chunks reindexed, all at 1024, no mixing. The Spanish question about the
pyramids now finds the right video — before, the right video was not even the
first result — and the gap between asking in Spanish and asking in English has
gone from 0.24 to 0.05.

The absolute values drop with `bge-m3`, which is a property of the model and not
a loss: what matters is the order and the distance between what answers and what
does not, and both improve.

## What was not done

- **Removing the terms step.** See above: it is measured.
- **Reindexing the notes.** The notes index belongs to upstream, and our guides
  are read through their link, not by searching for them.
