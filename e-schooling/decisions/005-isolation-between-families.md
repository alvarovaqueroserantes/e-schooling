# 005 — Isolation between families, and what was left open

**Date:** 2026-09-08 · **Status:** accepted · **Stage:** E (locking down security)

## Context

Stage E's criterion is one sentence: *two different families use the system
without seeing each other's data*. Before fixing anything, a second account was
registered to see what it could reach. Three holes turned up, and the worst was
not the one I expected.

### 1. A full dump without any session

`GET /api/familia/resumen` answered **200 without any authentication header at <!-- english-guard: allow -->
all**, and returned every adult, every child with name and age, and all their
subjects. All five `/api/familia/*` endpoints were like that, including one that <!-- english-guard: allow -->
minted any child's access link on request.

They were ours, from Stage 5, and their only client was a `/familia` page that we <!-- english-guard: allow -->
had also added to the legacy frontend.

### 2. The new account took over the first one's children

This is the worst, because it was not an oversight but a Stage B decision that
aged badly. `guardian_of()`, then called `guardian_de()`, adopted the only adult
in the database, as a bridge while there was a single family. With one family
already in, registering a new account left it **linked** to the other family's
adult: it did not just read their data, it became their owner.

It is the kind of bridge that has to be removed the day the assumption that
justified it stops being true, and the only way to remember was to test it.

### 3. Asking read anyone's material

Stage D left `answer_question()`, then called
`responder(pregunta, notebook_id=None)`, and unscoped it searched everything in <!-- english-guard: allow -->
the installation. A family could ask something and get back, as the answer, a
passage from another household's video, cited with its minute.

It is the least visible leak of the three: there is no list to be suspicious of,
just an answer that looks normal.

## Decision

**Each account has its own adult**, created at registration. `guardian_of()` no
longer adopts: if the adult is missing, it creates one.

**The five sessionless endpoints are gone**, and with them the `/familia` page <!-- english-guard: allow -->
and its entry in the legacy frontend's menu. What was really needed —the child
link— was rebuilt in the product API, with a session and a check on whose child
it is. A side effect worth stating: the legacy frontend is now **byte-for-byte
identical to upstream**.

**Scope is decided at the top, not at the bottom.** `answer_question()` no longer
accepts “unscoped”: it always receives the list of notebooks this family may
read. The caller has to have decided it. An optional parameter with a dangerous
default is a trap waiting for someone not to pass it.

**The same 404 for “does not exist” as for “not yours”.** Telling them apart
would confirm that it exists, and a task's title carries the name of someone
else's subject.

## The legacy API is no longer open

Without `OPEN_NOTEBOOK_PASSWORD`, its middleware **switches authentication off
entirely**: anyone who reaches port 5055 can read and delete everything. It is a
failure with no symptoms —everything works just as well, only for anyone— so
documenting it is not enough: `dev-stack.sh start` refuses to start if the
password is missing or too short.

That password is a machine credential: it identifies the process, not a person.
It lives on the server and never reaches a family's browser, which talks only to
the BFF. The tools kept working without a line changed, because since Stage B
they all go through `onclient.py`, which reads it from the environment on every
call.

The binding was already `127.0.0.1` by default in `run_api.py`, so the port was
not exposed to the network — but with authentication switched off, any process
on the machine counted as a client.

## Deleting a child's profile

Document 05 asks for it in writing, and asks for it to be **one action**: a
deletion that requires remembering seven places leaves remnants in six.

The profile is deleted, along with its subjects and their syllabus, and the
documents written for that child. The family decides about the material, with a
checkbox that says how many videos it is, because both paths cost something:
keeping it leaves a notebook the product no longer knows how to show —its
subject no longer exists— and deleting it throws away hours of downloads that
cannot be recovered. Deciding for the family without telling them was not an
option.

## What is still missing

None of these is an open door any more; they are missing pieces.

- Verifiable consent from the adult (COPPA, GDPR).
- Email verification and password reset. Today the password is changed from the
  terminal, which works for whoever runs their own machine and for nobody else.
- Encryption at rest, if the database ever lives on a server.
- Cleaning up the legacy chat's conversations, which it stores as sessions in
  SQLite even though the product does not use them.
