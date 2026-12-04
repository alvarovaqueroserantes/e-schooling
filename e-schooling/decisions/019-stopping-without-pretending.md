# 019 — Stopping, without pretending it stops at once

**Date:** 2026-09-09 · **Status:** accepted · **Stage:** cross-cutting

## Context

[ADR 003](003-the-task-queue.md) decided there was no cancellation **and that
nobody would pretend there was**, pointing at the inherited `DELETE`: it exists,
it says cancel, and it does not cancel. The roadmap left it pending with an exact
note: "it does not exist today and nobody pretends it does. With longer processes
it starts to hurt".

It hurts now. Sequencing a syllabus takes nine minutes and a week's material
several more, and picking the wrong subject means waiting for it to finish.

## Decision

### 1. Cooperative, because a thread cannot be killed

In Python a thread cannot be killed from outside. Anything that says otherwise
is lying, and lying here is exactly what the `DELETE` this project refused to
copy does.

So stopping is cooperative: **each job finds out at its next progress report**.
`report()` is the only place where it can find out, and it is a place the job
already passed through between one step and the next.

### 2. And that means the current step finishes

It is not an implementation detail that can be hidden behind a spinner. If the
step that is running is a call to the model, that is a minute or two.

**The screen says so**, in these words: "It stops after the step it is on. If
that step is writing something, it takes a minute or two — and whatever it has
already made is kept."

Measured: a real stop during a week's generation took **81 seconds**, which is
how long the guide it was writing took to finish.

### 3. Four answers, because they are four different things

Lumping them all into "canceled" is what makes a stop button untrustworthy:

| | |
|---|---|
| **queued** | It never gets to run. Instant and complete, nothing done. |
| **running** | It stops at its next step; the one in progress finishes. What is already written stays. |
| **already finished** | There is nothing to stop, and saying "canceled" would be lying about work that finished. |
| **does not exist** | 404, the same as reading it. |

### 4. What it already wrote stays

Three weeks of material are three weeks of material. Undoing it would be worse
than keeping it, and pretending it has been undone, worse still. The message
says **how far it got**: "Stopped at: week 2 | ideas 6 anchored 6".

### 5. `POST /stop`, not `DELETE`

The difference is the point. This does not delete the task and, if it is
running, does not stop it now: it **asks** it to stop. A `DELETE` would promise
what the inherited one promises.

## What turned up when it was tried for real

The first real stop sat at "stopping" for **more than five minutes**. The
provider had gone down and `execute()` was in its retry loop — waiting 20 and
then 40 seconds **without reporting anything**.

Two problems from the same place: there was no checkpoint at which to find out
about the stop, and whoever was watching the screen saw a minute of silence that
looked exactly like a hung task.

`execute()` now receives the progress channel. The retry is announced — "provider
unavailable (…); retry 1/2 in 20s" — **and for that very reason it is a point
where the job can stop**. The two things turned out to be the same thing.

## Consequences

`stopping` is a state of its own and not a flavor of `running`, because it is a
different promise. `rescue_orphans` also closes it at startup: the flag that
would have stopped it lived in the process that has just died.

And the flag is cleared no matter what, because an id left set would stop the
next task that reused it.

## What was not done

- **Undoing what was done.** See decision 4.
- **Stopping in the middle of a call to the model.** It cannot be done without
  killing the thread, and nobody pretends otherwise.
