# 014 — Read aloud

**Date:** 2026-09-09 · **Status:** accepted · **Stage:** 5 of the improvement plan

## Context

A six-year-old does not read fluently. Nor does a nine-year-old with dyslexia, or
one with ADHD who reads every line twice and reaches the bottom with nothing. It
is a large part of this audience, and it is what moves audio from “what looks
best in a demo” to “what makes it possible for someone to use this”.

Document 09 took it to be cheap “because it reuses the TTS already chosen”. None
was ever chosen; document 17 already said so, and it was right. **Measured before
writing anything:** no Kokoro, no Chatterbox, no Coqui, no torch. Zero.

## Decision

### 1. Kokoro, as an optional extra

82M parameters, Apache-2.0, on the CPU. The numbers come from this laptop, not
from a table:

| | |
|---|---|
| First time | 28 s — the model downloading |
| After that | **1.2 s of work per 8.7 s of speech** |
| A real story | 2,742 characters → 2:50 of audio in 28 s |

The 16 GB model that lives on the GPU is left alone: this runs on the CPU.

**Optional on purpose.** Kokoro brings torch, which is almost a gigabyte, and the
base `uv sync` is the one for a laptop that already splits its GPU between that
model and the embeddings. Without the extra, everything that reads aloud answers
that it is not installed, and **nothing else changes**. It is a sentence, not a
stack trace.

### 2. MP3, and the reason is measured

The same story: **8.2 MB as WAV, 3.8 as FLAC, 1.2 as MP3.** Thirteen weeks times
three children is the difference between a folder someone notices and one nobody
does. And any browser plays MP3 without asking.

It is not that OGG is worse: **it is unusable here.** `libsndfile 1.2.2`, as
installed, **crashes with a segfault** when writing it — exit code 139, no
exception to catch. It is written down in the code so that nobody switches it
back with the reasonable argument that OGG takes up less space.

### 3. Audio is a surface that reaches the child, and it did not look like one

This is the part that is not about sound, and it is the one that matters.

The guard that keeps the answers from reaching the child lived in
`server/app.py`, **next to the page**, because a page was the only way anything
reached a child. It no longer is.

Generated from the raw note, a quiz **reads the answers to the child in a pleasant
voice**, three sentences after the question. A narration hands the child the
list of what the adult was supposed to listen for. Nothing fails: it simply stops
being an exercise, and this reader is exactly the one who cannot notice.

So `for_the_child.py` moves to `tools/`. The guard is not attached to the page,
**it is attached to the child**, and every surface that reaches one goes through
it. Leaving it where only one caller could see it would have turned “remember to
filter it” into something that has to be remembered, and in this code four
different places have already drifted by trusting that someone would remember.

### 4. Markup is not read out

“hash hash the gift of the Nile”, “asterisk asterisk Ra asterisk asterisk”. The
listener who cannot read is exactly the one who cannot tell that this is not part
of the story.

### 5. A play button that makes no sound is worse than none

The child's page shows the player **only if the file exists**. A player with no
file is a promise the page cannot keep, and this reader is the one least able to
find out why nothing happened.

### 6. The duration is read from the file; the estimate is only for the wait

Characters per minute serve to say “this will take about three minutes” **before**
starting. The seconds that get stored come from `sf.info` on the finished file.
The two numbers live together, and only one claims to be a measurement.

## Consequences

Nora opens her link and has a play button above the story, with
“Listen to it · 2:53”. The audio is served through her own token —that page has
no account behind it— and a note that does not hang off an approved week returns
404.

The audio folder is not served statically anywhere, just like the uploads folder:
there is a single way out, and it checks first.

## What was not done

- **The two-voice conversational summary**, the format NotebookLM made popular.
  It needs two voices and a script, which is another transformation; the story
  read aloud is what opens the product to those who cannot use it today.
- **Cloning the mother's voice.** It is what Google cannot offer, and I am leaving
  it out on purpose: it needs the consent of a real person and a decision about
  where that sample lives and who can delete it. It is a conversation, not a
  feature.
- **Highlighting the text as it is read.** Kokoro returns the chunks sentence by
  sentence, so the information is there; but synchronizing it is interface work
  on a page that has no JavaScript on purpose.
