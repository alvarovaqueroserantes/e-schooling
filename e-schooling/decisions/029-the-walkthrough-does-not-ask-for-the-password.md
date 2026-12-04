# 029 — The walkthrough does not ask for the password

**Date:** 2026-09-10 · **Status:** accepted · **Stage:** cross-cutting

## Context

The walkthrough is the project's only end-to-end test: the 1,063 in `tests/` are
of pure functions and none opens the product. And until now it asked for the
family's password.

**A test that needs someone to type a password is a test that does not get
run.** It does not get run on a cold start, it does not get run before a merge,
and whoever is working on the code cannot run it if the account is not theirs.
In fact it had never been run in full.

## Decision

### 1. Checking opens its own session; recording still asks for the password

`--check` creates a session row in the database — the same one the service
creates at sign-in, with the sha256 of the token — and deletes it when it
finishes.

That does not lower the bar on anything: **whoever can run this already has the
database credentials**, which are strictly more than a family's password. It
does not open a new door; it uses one that was already open and closes it behind
itself.

Recording does still ask for it, because the video shows the sign-in form and it
has to be filled in for real.

### 2. What is lost, stated in the result itself

With a borrowed session **submitting the sign-in form is not exercised**. The
screen is looked at; that signing in works is not tested. The walkthrough says
so when it finishes instead of letting someone assume it.

### 3. And along the way, what the eye does not see

A screen can render completely and be broken inside: an exception in an effect,
a 500 from the BFF that the component swallows and replaces with an empty list.
None of that changes what is seen, and the browser knows all of it, so the
console errors and the 4xx/5xx responses from the whole walkthrough are
collected and counted at the end. Without stopping: the goal is to find out, not
to halt.

## Consequences

- **The first complete run: 15 screens, all alive, zero complaints from the
  browser.** Before believing it, the instrument was checked to see that it
  measures — it was fed a 404, an exception and a `console.error`, and it
  collected all three. A meter that reads zero without having been checked says
  nothing, which is the lesson of ADR 020.
- One thing came out of looking: **nothing prunes expired sessions.** It is not
  a security issue — `account_of` filters by date, so an expired one opens
  nothing — it is that the table grows with a floor that only rises: every
  sign-in leaves a row and none goes away. Seventeen, six days into the project's
  life, none expired yet because sessions last thirty days. They are pruned at
  startup, next to the tasks that were left half-done.
