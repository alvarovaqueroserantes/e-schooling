# 027 — A backup someone has restored, and a walkthrough that checks

**Date:** 2026-09-10 · **Status:** accepted · **Stage:** cross-cutting

## Context

The two left on the "holding up on its own" list.

A year of a child's records lives in two places — SurrealDB and
`data/uploads` — and there was neither an export nor a dump. For a tool whose
value is *the record of what was taught*, it was the biggest gap the MVP had
left.

And the automated walkthrough: **I am correcting something I got wrong.** I
wrote that it covered "2 screens of 7". That was false — my search only saw the
routes written out literally, and the others are visited by clicking links. It
already went through ten screens. What it really lacked was not routes: it was
that it **checked nothing**.

## Decision

### 1. The backup is checked by restoring it, in the same command

**A backup nobody has ever restored is not a backup**, it is a big file. So
`--check` does not look at the size or count braces in the dump: it actually
imports it into a separate namespace on the same server, counts eleven tables
and compares them with the live database.

Measured against this installation: a 31.6 MB dump in 0.3 s, a check restore in
28 s, eleven tables matching.

And it is done in the same command as the backup, not in a second one. Leaving it
for later is leaving it undone.

Separate and not on top, because checking a backup must not be able to break
what it protects, and the test namespace is deleted no matter what — one
abandoned with 31 MB inside for every failed attempt is a leak that only gets
noticed when the disk runs out.

### 2. The whole dump every time, the files incrementally

An uploaded file never changes: its name is a uuid we gave it. The one already in
the backup is identical, and checking the name is enough — there is no need to
read 500 MB of audiobook to decide it is still the same file. Copying everything
again on every backup is how people stop making backups.

The database, on the other hand, changes as a whole, and it is 31 MB.

### 3. The encryption key is not stored; its fingerprint is

Without `OPEN_NOTEBOOK_ENCRYPTION_KEY` the restored credentials cannot be
decrypted, and finding that out on the day a restore is needed is too late. The
manifest carries a sha256 trimmed to twelve characters: it is good for warning
that "this is not the same key" and good for nothing else. A backup with the key
inside is a backup that decrypts its own secrets.

It is a **warning and not a refusal**: the material and the records restore
fine; what cannot be decrypted are the providers' credentials. Refusing over that
would be refusing to recover a year of work over an API key.

### 4. Restoring on top of data is refused

It is the operation that wipes out a year of work if it runs on the wrong
machine, so the refusal comes first, not last. On an empty database — a new
machine, or one that lost its disk, which is the real case — it asks nothing.

### 5. The walkthrough now checks, not only records

The 1,033 tests in `tests/` are of pure functions: **none opens the product, none
goes through the BFF, none notices that a screen has stopped rendering.**
`--check` walks the same route without recording and without pauses and, at each
stop, checks that the screen has content and is not an error screen.

Little, and hard to argue with, on purpose. Asserting on the text would make a
test that has to be fixed every time somebody changes a word, and those end up
deleted.

`/together` is added: a whole screen that nobody walked through.

**The first version failed on healthy screens.** It required a visible `<main>`,
and the child view has no `main` — the BFF serves it as plain HTML — so the check
fell over on the half of the product that matters most. That is the worst kind of
test there is: the one that has to be switched off. It now reads from `main` when
there is one and from `body` when there is not.

## Consequences

- `doctor.py` warns if there is no backup, if the latest one is **unchecked** —
  which does not count as a backup — or if it is more than a month old.
- `backups/` goes into `.gitignore`: 31 MB of a family's data does not belong in
  a repository.
- **The half of the walkthrough that needs a session has not been run here.** It
  needs the family's password, which is not mine; the machinery was verified
  against the landing page and the child view, which are public, and against a
  nonexistent screen and a missing anchor, to see that it complains. The full
  walkthrough is `--check --password`, and until somebody runs it, that is where
  things stand.
