# 12. How the material is produced

From a list of URLs to a story a child reads, with traceability intact the whole
way. Four steps, and each one has a decision behind it that took some finding.

---

## Step 1 — Ingestion with timestamps

**The problem:** Open Notebook's pipeline loses the timestamps. `content-core`
extracts them into `metadata.transcript`, but the `Source` model has no metadata
field and saving throws them away. Without them there is no way to cite the
minute of a video, which is the foundation of everything else.

**The solution:** a loader of our own (`ingest_youtube.py`) that downloads the
transcript, **inserts `[mm:ss]` markers every 500 characters** and hands it over
as a text source. Chunking, embedding, search and chat are still the original
project's.

500 characters is not arbitrary: Open Notebook chunks at 400 tokens (~1,600
characters), so a marker every 500 leaves three or more per chunk and no chunk
is left without a time.

**The known limit:** YouTube blocks an IP after 10-12 videos, and spacing out the
requests does not help because the quota is a total, not a rate. For large loads
there is `ingest_whisper.py`, which downloads the audio and transcribes it
locally with mlx-whisper: no limit, better text than the subtitles, and it
handles the videos that have none.

### Repetition loops, cut before they become a source

Whisper loops. At a silence, under music or at the end of a recording it says
one phrase again and again, and each thirty-second window feeds the next.
Measured on 14 September 2026: **48 of the 117 sources** in the DEV database had
a loop — "So white faces, right?" about 250 times at the end of one transcript,
"objective is the first world of" about 185 times — and roughly **a fifth of all
the source text** was loop. It took room from the 20,000-character excerpt the
generators read, filled the embedded chunks with junk, and the blind reviewers
of the model comparison flagged it in the inputs.

Every ingestion path now cuts loops from the segments before they are grouped
into text (`repetition.py`), so the phrases that stay keep their seconds. A loop
is a phrase of up to twelve words said back to back **four times** when it has
three words or more, or **ten times** when it has one or two; two copies stay.
"No, no, no", a chorus quoted twice, laughter and counting come through exactly
as they were. The CPU transcription path also asks faster-whisper not to loop in
the first place (`condition_on_previous_text=False`, `vad_filter=True`).

The sources stored before this still have their loops. On the Docker stack:

```bash
# What it would cut: ids, sizes and the looping phrase. Writes nothing.
docker compose -f docker-compose.eschooling.yml exec bff \
  python e-schooling/tools/clean_transcripts.py
# A backup, restored once to check it: --apply refuses without one from today.
docker compose -f docker-compose.eschooling.yml exec bff \
  python e-schooling/tools/backup.py
docker compose -f docker-compose.eschooling.yml exec bff \
  python e-schooling/tools/clean_transcripts.py --apply
```

It only reads transcripts (`Video:` and `Recording:` sources), rewrites and
re-embeds each source's search chunks before its text, and a second `--apply`
finds nothing. The reasons are in
[ADR 036](decisions/036-repetition-loops-are-cut-before-they-become-a-source.md).

---

## Step 2 — Citation anchoring

It is the piece the credibility of the whole product depends on, and **it was
born of a failure**.

**Asking the model to cite does not work.** Across five versions of the prompt
it systematically cited the next marker instead of the previous one, and with
the guide in Spanish and the source in English it went as far as **translating
the quotes and presenting them as verbatim**: sentences that did not exist
anywhere.

**The decision:** the model no longer cites. It writes the ideas, and
`anchor_citations.py` searches by meaning for the transcript block that best
supports each one and adds its minute and its original text. **The citation
becomes exact by construction.**

And it has a valuable side effect: if no part of the source is similar enough to
an idea, the model made it up. That step flags it instead of letting it through.
Fabrication detection for free.

### The threshold, and why it informs instead of deciding

It was calibrated on 39 ideas from 7 videos, labeled by hand. The conclusion was
uncomfortable: **no cutoff separates them cleanly**. With `bge-m3`, hits score
0.61-0.78 and misses 0.57-0.72.

So similarity does not decide, **it informs**: it is shown next to each citation
for the adult to weigh. A binary filter would fake a certainty the data does not
support.

### The transcript is not sent whole

With long inputs the model stops following the structure it is asked for.
Measured on the channel's most troublesome source:

| Input characters | Tags returned |
|---|---|
| 28,498 | **0** |
| 14,000 | 6 |
| 8,000 | 10 |

It is not that the context overflows — it is 16,384 tokens, with room to spare —
it is that attention to the instructions thins out as the input grows.

That is why `relevant_excerpt()` retrieves before generating: it picks the
passages related to the week's objective, in chronological order and with the
markers intact. The anchoring that follows still uses the full transcript, so the
citations lose no precision.

---

## Step 3 — The sequencer

It spreads a subject's sources across weeks. It is the piece with the most
uncertainty in the project, and the problem of scale drives the design.

The 96 transcripts add up to about **473,000 tokens** and the model has 16,384:
they do not come anywhere close to fitting. So first it **retrieves** — which
sources talk about this subject, by meaning — and only then **sequences** over
those, with a short descriptor of each. That scales to any catalog.

The plan is saved structured in `curriculum_week` **and** as a readable note:
the table for the machine, the note for the person. And it stops there.

The profile really does make a difference. On the same material, with two
children of different ages:

| | Week 1 |
|---|---|
| 9 years old | describe the story and the characters of the Epic of Gilgamesh |
| 14 years old | compare the visions of humanity presented in the Aeneid and the Odyssey |

**The child's name is never sent to the model.** Document 05 calls for
minimizing the data about a minor that reaches an AI provider, and adapting a
guide takes the age and the description, not the name.

---

## Step 4 — Generation per week

Only for **approved** weeks. Three documents:

- **Teaching guide** — with backward design: first the objective and how it will
  be checked, then the activities. Every idea with its reliability tag and its
  anchored citation.
- **Story** — born from seeing the child view on screen: the child was reading
  *"Assessment: by the end of the session the student will be able to…"* and
  `[VERIFICABLE]` tags. Filtering a document written for an adult is not the
  same as writing one for a child.
- **Quiz** — multiple-choice and open questions, with an answer sheet for
  whoever marks it.

---

## The four guards

This is the rule that repeats throughout the project:

> A model's output has no stable format. A transformation that cannot verify its
> result **abstains**; it does not carry on.

Each guard exists because something broke **silently** before it was there.

### 1. The quiz shuffle

The model put the right answer in "a" three times out of four; a child spots
that pattern before the content. So the options are shuffled in code.

**The scar:** the first version reordered the options without being able to
update the letter of the answer, because one answer format was not covered by
the regular expression. The result: quizzes where the correct answer pointed at
something else, and not a single error anywhere.

Now: if the answers cannot be read, **nothing is shuffled**.

### 2. The anchoring

Already told: an unsupported idea is flagged instead of passing as fact.

### 3. The block splitter

It classifies the model's Markdown into types. Every type it recognizes was
added because, without it, something read wrong: bold headings ended up as
paragraphs with no hierarchy, italic stage directions came out with the
asterisks printed, and the records table fell apart into loose lines.

### 4. The citations in "Ask"

The model is told it can only cite the passages it has. **Saying so is not
enough** — the whole of Phase 2 is about that — so every number is checked, one
that does not exist is removed from the text, and a warning is shown on screen.

### And the tests are exactly that

`tests/eschooling/` does not test "the application": it tests the guards. 37
tests of pure functions in 0.2 seconds. They were checked by **disabling each
guard on purpose** and watching the matching test fail, because a test that
passes with the code broken is worth nothing.

One that did *not* fail revealed something useful: `shuffle_options` has
**two** guards and only breaks if both are removed. That is written down in the
test itself.

---

## Ask: the same pattern, again

`ask.py` does not use the inherited `ask`, and there are three measured reasons
— including that it cites the material we generated ourselves, which amounts to
citing the model back to itself. They are in
[`decisions/004`](decisions/004-why-asking-does-not-use-the-legacy-ask.md).

The design is the same as always: **retrieve before generating**, and check the
result instead of trusting it.

---

Next: [13. What it cost to learn](13-what-it-cost-to-learn.md).
