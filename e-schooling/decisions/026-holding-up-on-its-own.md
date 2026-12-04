# 026 — Holding up on its own

**Date:** 2026-09-10 · **Status:** accepted · **Stage:** cross-cutting

## Context

With milestone 1 closed, what the MVP lacks is no longer teaching capability: it
generates well. What it does not do is **defend itself from its own machine**.
Four concrete things, and all four came from working with it, not from imagining
it.

## Decision

### 1. The folder watcher, which contradicts ADR 025 and explains why

[ADR 025](025-the-folder-the-family-already-has.md) said there would be no watcher, with
a good argument: "a daemon that ingests without anyone asking is what would
transcribe an audiobook library at three in the morning".

The argument still stands; what has changed is that each half of it has an
answer. The watcher is **opt-in per subject** (the adult chooses that folder and
leaves the switch on), **cloud-only files are still left alone**, which was the
half that would have downloaded the library, and everything goes through the
**same single-threaded queue** as the guides, so there cannot be two things
running at once.

**The design problem was not scanning, it was the noise.** A task every quarter
of an hour saying "Done. already there: 12" fills up the family's list and makes
it useless for exactly the one time something did happen. So the cheap
question — is there anything new? — is asked **outside** the queue, and a task is
only created when the answer is yes. That question costs 0.28 s.

And it does not queue up behind itself: a folder whose first scan is a
three-hour audiobook would otherwise have a second scan waiting fifteen minutes
later, and a third behind that, all about to find the same file.

Running it is what found this: **the watcher worked perfectly and its only
visible output never reached the log.** The service's output is a file, so it is
block-buffered, and a thread that speaks once an hour stays stuck in a 4 KB
buffer. For a background process, that is the same as not working.

### 2. The GPU, which drops out on its own without anyone noticing

It has happened **three times in a single work session**. The model falls back
to the CPU, everything takes about eight times longer or returns 502, and from
outside it does not look "degraded": it looks like a slow platform.

Measured before deciding anything, and it changed the whole design:

  * **it can be reproduced at will.** Loading the embedding model first and the
    big one after — which is exactly what `ask` does on every question — leaves
    it at 34% GPU.
  * **unloading does not cure it.** `ollama stop` really does take it out of
    memory, and when it is reloaded with the whole GPU free **it is still at
    34%**. It is not that it does not fit: the split stays stuck in the Ollama
    process.
  * **restarting Ollama does, and it costs 13 seconds** from start to finish.

Thirteen seconds against a guide that takes eight times longer. That is why it
is done automatically, before generating, instead of being suggested. With two
brakes: it does not retry within ten minutes — if one restart does not fix it,
retrying on every generation turns a slow platform into one that also keeps
restarting itself — and if `launchctl` cannot do it (Ollama launched some other
way, another machine) it says so and carries on.

### 3. A guide with no ideas at all, which was the one failure this project could not see

`quality.py` exists so that no failure passes silently, and it had one of its
own: all its checks ask "of the ideas, how many…", so a guide with **zero** ideas
answered none of them and passed quietly.

It is exactly the shape of the truncation in [ADR 023](023-the-context-window-that-never-opened.md):
the model does not receive the instructions, writes a plausible lesson without
reliability tags, and there is nothing for anchoring to hold on to. It looks
finished and has not a single piece of evidence behind it.

With a word threshold, because a two-line draft has no ideas and that says
nothing about it.

### 4. A doctor, because the lesson of ADR 023 was not about windows

That was wrong for days, with the `PARAMETER` written, the README taking it for
granted and document 18 repeating it. The lesson is not about contexts: it is
that **this project has a dozen things that have to be left set up, and none of
them was being checked.**

`doctor.py` asks about them one by one, and **no answer comes from a
configuration file**: it comes from the service, the model or the disk. A file
saying something is fine is exactly what failed last time. Every failure comes
with the command that fixes it, because a list of problems without remedies gets
read once.

## Consequences

- Drop a file in the folder and it shows up on its own, without anyone pressing
  anything.
- A machine that degrades on its own recovers on its own, and when it cannot, it
  says so.
- This project's most expensive failure — a guide without citations — now has
  something watching for it.
- `doctor.py` exits with code 1 if something is missing, so it serves on a cold
  start and also for finding out why things are acting strange today.
- **Left out, on purpose:** backups, and extending the automated walkthrough to
  all seven screens. They are the two things I would do after this one, and they
  go in their own branch because this one already touches too much.
