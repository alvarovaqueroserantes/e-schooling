# 003 — Where long processes run, and who reports their progress

**Date:** 2026-09-08 · **Status:** accepted · **Stage:** C (the actions)

## Context

Stage C turns what were terminal commands until now into buttons: adding
material, proposing the syllabus, approving a week and preparing its material.
Three of those four take minutes —the sequencer nine, a batch of guides more,
and ingesting forty videos almost twenty— so the first decision is not about the
interface but about architecture: **an HTTP request cannot wait that long**. The
browser cuts it off, whoever started it cannot tell whether it is still alive,
and retrying duplicates the work.

## Why the legacy job system is not used

Open Notebook has one, and it does not work. This is not a matter of taste:

- `GET /api/commands/jobs` **always returns `[]`**: it is an unimplemented stub.
- `DELETE` cancels nothing; it only writes to the log.

An interface built on them would show an empty list and a fake cancellation.
For sources we do delegate to the specialized endpoint
`GET /api/sources/{id}/status`, which does work.

## Decision

A table of our own, `eschooling_task`, and a single-threaded queue inside the
5056 service (`e-schooling/server/tasks.py`). The request enqueues and returns an
identifier; the screen polls it.

### A single thread, on purpose

The local models share the laptop's GPU, and in parallel they knock each other
over: one falls back to the CPU, takes twenty times longer and ends up
returning a 502. It is the same reason the legacy worker runs with
`--max-tasks 1`. That is why the `queued` state, then called `en_cola`, exists:
whoever starts the second task has a right to know it is waiting, not hung.

### Progress is reported by whoever knows it

The alternative was for the service to read the tools' console output and parse
it. This project already knows how that ends —citation anchoring and quiz
shuffling are two scars from parsing poorly structured text— so the tools gained
an explicit channel (`e-schooling/tools/progress.py`): a function
`report(message, done, total)` that by default prints just as before, and that
the service replaces with one that writes to the table. Zero parsing, zero guards
needed.

That required extracting the body of each `main()` into a callable function
(`ingest`, `sequence`, `approve`, `generate`; then called `ingerir`, `secuenciar`,
`aprobar`, `generar`). The terminal commands keep working exactly the same: <!-- english-guard: allow -->
`main()` is now a three-line wrapper.

## What this decision costs

**If the service restarts, whatever was running dies.** That is the price of
keeping the queue in the process, and it has to be acknowledged out loud. The
mitigation is that on startup the tasks left half done are marked as failed,
with a message saying what happened and what to do. Leaving them spinning forever
in `running`, then called `corriendo`, would reproduce exactly the failure of the
legacy system that motivated this table.

A detail that almost fell back into that hole: the runner caught
`except Exception`, and the tools —which were born as terminal programs— report
a foreseeable failure with `raise SystemExit("message")`, which **does not
inherit from `Exception`**. The task stayed in `running` forever, and the
screen waited for an ending that was never going to come. `BaseException` is
caught.

## Alternatives considered

| Option | Why not |
|---|---|
| Run the tools as subprocesses | Better isolation, but progress would force us to parse their console output or to invent a `--task` flag. The explicit channel is cheaper and more reliable. |
| Use the `surreal-commands` worker | It belongs to the legacy project; putting our jobs there means touching `commands/` and registering them as its commands. The rule is that what is new goes on top. |
| A persistent queue (Redis, RQ) | One more infrastructure dependency for a product that today runs on a laptop. When this leaves the local machine, the table is already there and only its consumer changes. |

## Consequences

- Any future long process —transcribing with Whisper, generating a podcast—
  signs up to the same queue without inventing anything.
- The progress bar lives in the application frame and not on the screen that
  started the job, because whoever starts it goes somewhere else in the meantime.
- Cancellation **does not exist yet**, and it is not faked: there is no cancel
  button. Promising it without implementing it is exactly what the legacy
  `DELETE` does.
