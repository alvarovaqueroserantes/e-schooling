# 036 — Repetition loops are cut before they become a source

**Date:** 2026-09-14 · **Status:** accepted · **Stage:** cross-cutting (ingestion)

## Context

Whisper loops. At a silence, under music or at the end of a recording it repeats one phrase, and because each thirty-second window is decoded with the previous window's text as its prompt, the loop feeds itself and can run for minutes.

Measured on 14 September 2026: **48 of the 117 sources** in the DEV database carried one. "So white faces, right?" about 250 times at the end of a 57,309-character transcript, "objective is the first world of" about 185 times, and runs of "consciousness", "thank you" and "yes". Roughly **a fifth of all source text** was loop.

It cost in three places. The generators read a 20,000-character excerpt, so a loop takes room from the lesson. The chunks are embedded and searched, so it pollutes retrieval. And the blind reviewers of the model comparison ([ADR 033](033-how-models-are-compared.md)) flagged it in the inputs.

## Decision

### 1. Cut the segments, at every door

`e-schooling/tools/repetition.py` is pure: `collapse_segments()` for segments and `collapse_text()` for stored text. Every path that turns segments into source text calls the first before grouping them into blocks:

| Path | Where |
|---|---|
| A recording, whichever of the three transcribers heard it (hosted, MLX, CPU) | `transcribe.positions()`, over the whole recording, so a loop across a ten-minute cut is one loop |
| YouTube captions | `ingest_youtube.transcript_text()` |
| A video transcribed by `ingest_whisper.py` | the same `transcript_text()` |

Segments and not text, because a segment that keeps a single word keeps its start: every mark written afterwards is still the second it was said at.

### 2. What counts as a loop

A phrase of 1 to 12 words said back to back, inside a segment or across segments:

| Phrase | A loop from | Why |
|---|---|---|
| three words or more | **4** copies in a row | speech stops at three ("no, no, no"; the rule of three). A fourth copy of a phrase that long is past any figure of speech |
| one or two words | **10** copies in a row | short ones repeat on purpose: laughter, "doo doo doo doo doo doo", "tick tock", "five plus five plus five". None reaches ten; the loops that matter run to dozens or hundreds |

Words are compared without case or punctuation. A phrase that is itself a shorter phrase said twice is judged at the shorter length, so "tick tock" eight times does not pass as "tick tock tick tock" four times. Whole consecutive segments that repeat word for word follow the same rule, which catches loops of sentences longer than twelve words. A loop keeps its first two copies and loses the rest. A run below the threshold is left alone: it wastes a few dozen characters, and cutting speech is the worse mistake because nothing would ever show it.

In stored text the position marks are read past, a block left with nothing in it goes together with its mark, and the block where a loop ends keeps its own mark over the words that follow. Everything else comes back byte for byte.

### 3. Prevent it where the call can be checked

The CPU path calls faster-whisper with `condition_on_previous_text=False` and `vad_filter=True`. Both were checked against the installed 1.2.1, which ships its VAD model and puts the timestamps back on the original timeline after filtering. The mlx_whisper command line is unchanged: its flag could not be checked off a Mac, and a flag it did not know would fail every recording on that path. The hosted endpoint has no such option. Those two rely on the cut.

### 4. Clean what is already stored, with a backup first

`e-schooling/tools/clean_transcripts.py`:

- is a **dry run by default**: ids, characters before and after, and the looping phrase, never the text;
- with `--apply`, **refuses** unless the latest backup has been checked (restored once) and is under 24 hours old — the month `doctor.py` accepts is too long, because a restore throws away everything since;
- reads **only transcripts**, sources whose origin line says `Video:` or `Recording:`;
- rewrites each source's **chunks before its text**: each chunk gets the same cut and is embedded again through `reindex.re_embed()`, the loop `reindex.py` already ran, lifted out and now writing the new text and its vector in one statement; chunks that were nothing but loop are deleted. `full_text` goes last, so an interrupted run leaves the loop where the next run finds it;
- finds nothing the second time.

## Consequences

- A transcript loaded from now on is already clean by the measure the cleanup tool applies, and a test holds that: the tool finding something in it would mean ingestion and cleanup disagree.
- A cleaned source keeps its old chunk boundaries, cleaned in place the way `reindex.py` re-embeds in place, rather than being chunked again from the new text. Its chunks are shorter where a loop was. The next full rebuild of the embeddings chunks the clean text afresh.
- Some loops stay: runs below the thresholds, and in stored text, loops of phrases longer than twelve words, since the segments that would show them are gone.
- A document that repeats itself is never touched: the cut runs on transcripts only.

## What was not done

- **Loop options for mlx_whisper.** Its command line probably takes `--condition-on-previous-text False`; that has to be checked with `mlx_whisper --help` on the Mac before it is passed.
- **Chunking cleaned sources again through the inherited `embed_source` job.** It is asynchronous, depends on the worker, and is not how `reindex.py` embeds.
