# 007 — What actually happened, and who says so

**Date:** 2026-09-08 · **Status:** accepted · **Stage:** 1 of the improvement plan

## Context

The platform knew what material it had **prepared** and nothing about whether
anyone had **taught** it. `tools/portfolio.py` built the activity report from
`curriculum_week.updated` —the date the guide was generated— and printed it
under a column titled “Date”. For a document whose purpose is to say what was
taught, that is the wrong field stated with confidence.

Researching what homeschooling families really need, that gap shows up three
times, with three different faces:

- Older children work on their own with **checklists they tick off**; it is what
  gives them autonomy and takes pressure off the adult. Our child view had no
  action at all.
- A log of hours **reveals how long things really take** compared with what one
  expected. Our guides already emit estimates per step.
- Document 03 says *mastery learning* only applies “if tracking of the child's
  real progress is added later”. That tracking did not exist.

All three are the same piece.

## Decision

A `learning_session` table: one row per “this was done”. It is written from two
places, and **both are identified**.

### 1. The child marks it, and it is the first thing the child view writes

A button at the end of the week. No account, no form, no free text: the child's
page has no text input at all **on purpose** (document 17), and this does not
add one.

All the rejection logic lives in `server/sessions.py`, in a single query:

- the week has to be **that child's** —the token identifies a child, it is not a
  permission to write anywhere—;
- the week has to be **approved**, because an unapproved week is one the adult
  has not seen, and marking it would record a lesson that could not have
  happened;
- and a week that does not exist and one that belongs to someone else get **the
  same 404**, for the reason in [ADR 005](005-isolation-between-families.md).

This was checked by disabling each guard separately and watching its test fail.

### 2. The adult records what the software did not see

A museum, a walk, a book read on the sofa. A record that only counts what went
through the screen lies from the other side.

The child's rows and the adult's rows are kept apart (`logged_by`) because they
are not equally reliable, and a record that hides which is which cannot be judged
by whoever has to read it.

### 3. Minutes are stated, not estimated

`minutes` is empty until a person enters it, and stays empty otherwise.

The teaching guide carries its own estimates per step —“5 min”, “10 min”— and
adding them up would fill in the report very nicely. But this project's
expensive failures all have the same shape: code that interprets a model's
output and breaks without saying anything. **A count of hours nobody entered is
a guess dressed up as a measurement**, in a document a family may have to show an
evaluator.

So the report says “2 sessions taught with no time recorded” instead of making
it up. It is document 12's rule applied to a new place: **what cannot be
verified abstains**.

## Consequences

The activity report changes shape: it tells **prepared** apart from **taught**,
adds up hours per subject and per month, and gains a **reading list by title and
date** that comes for free because each week already stored its source.

And a piece of data appears that the product did not have: the difference between
what was planned and what was done. Things that could not even be considered
before hang from it —document 03's progress tracking, and crossing the
material's quality metrics with what was actually taught.

## What was not done

- **Grades.** A high school transcript with a grade point average is one of the
  things families ask for most once they reach that stage, and it is ruled out in
  four of this project's documents. We record hours, readings and sessions;
  grading would be a change of values, not a feature.
- **Marking parts from the interface.** `mark_done` accepts `part` and the data
  model stores it, but the child's button marks the whole week. Splitting it into
  three buttons is a product decision nobody has asked for yet.
- **Inferring the session from the child opening the page.** Opening is not
  doing, and a record built on that assumption is exactly the kind of data this
  project refuses to produce.
