# 017 — The model phrases, but does not date

**Date:** 2026-09-09 · **Status:** accepted · **Stage:** 5 of the improvement plan

## Context

Document 17 asks for a **timeline** "for history". It is the only format of the
five where the interesting failure is not vagueness but **wrong precision**.

A model you ask for a chronology produces dates. Some will be right and others
will be a century off, and **nothing in the output tells them apart**: a wrong
date reads exactly like a right one. On top of that, this gets printed, and a
sheet of paper with dates looks more authoritative than a screen.

## Decision

### 1. The model phrases; it does not date

Every entry carries a date that **has to appear, literally, in the source it
came from**.

It is a comparison and not a judgment, and that is what makes it reliable: a
date is a short, exact string. "2500 BCE" is there or it is not. No similarity,
no "close enough" — that is how a century disappears.

With two nuances that do matter:

- **2500 BCE and 2500 CE are not the same date.** Five thousand years apart, and
  one letter. The era survives normalization.
- **"2500 BC", "2,500 B.C." and "2500 BCE" are.** A check that treated them as
  three different dates would throw out correct entries.

### 2. The model is only shown the dated chunks

Not the transcript: the windows that contain a date. **It cannot write an entry
about an undated passage because it never sees one.** That is half of the guard,
before anything is verified.

### 3. What gets dropped is counted, and the number is printed

An entry whose date is not in the source is discarded, and the page says how
many there were. Hiding that would make what remained look more complete than it
is.

### 4. There is no scale, on purpose

On any axis that fits four thousand years, everything ancient lands on the same
pixel. It is a list in order, and the gap between two entries is **said in
words** when it is large: "about 3 thousand years later". Words carry what a
scale cannot.

### 5. The page says what it vouches for and what it does not

And this is the part that showed up on looking at it, not on designing it. The
real timeline of this installation says **"pharaoh Curfew"** and **"Battle of
Canaan"**: Khufu and Cannae, misheard by the transcription and faithfully
carried along.

The date is verified; the words around it come from the source, mistakes
included. A printed timeline looks authoritative, so it says at the bottom: the
dates come from the material, and so does the wording — check a name before it
goes in a notebook.

## Per subject, not per week

A week yields four dates. What a family wants to see is the shape of the term.
And the note is linked from the subject (`timeline_note`) instead of being looked
up by title inside the notebook: the first version did that and failed, because
**the relationship between a note and its notebook belongs to upstream and is a
graph edge, not a column** — the exact same place where the shared-material
check tripped in stage 4.

## Consequences

The eight sources of "Ancient History and Mythology" yield **6 events, 0
discarded**, from 2500 BCE to 1400 CE, in order and with the gaps spelled out.
Three of the eight sources mention a date; the other five contribute nothing,
and that is information too.

## What was not done

- **Fixing the transcript's mistakes.** That is not this format's job: it comes
  from the source. The page says so.
- **A real scale.** See decision 4.
- **Dates from a source other than the entry's own.** Each entry is verified
  against the source it came from, not against all of them: otherwise a date
  from week 6 would legitimize an entry from week 1.
