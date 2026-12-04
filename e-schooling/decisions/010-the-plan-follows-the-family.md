# 010 — The plan follows the family, not the clock

**Date:** 2026-09-09 · **Status:** accepted · **Stage:** 4 of the improvement plan

## Context

The screen is called `/today`, and it said “you have not approved these weeks
yet”: a to-do list for the adult with the name of a morning. It did not know what
gets worked on today because it did not know two things —which days each subject
is worked and which week is due— and the second one is more delicate than it
seems.

The obvious way to know which week is due is to give each one a date in
September. It is what almost every planner does, and it is **the number one
reason a family abandons it**: week 7 falls on 20 October, the child is ill for
nine days, and from then on the screen is a red wall. What the software calls
“overdue” the family calls “the week my child had a fever”, and a tool that keeps
insisting stops being opened.

Alongside that, the structural part: the syllabus was a flat list of weeks with
the progression implicit in the order. A real syllabus —what a school calls
*scope and sequence*— groups weeks into units with a central idea, and
**declares** what builds on what.

## Decision

### 1. There is no date on which a week was due

And so there is no such thing as falling behind. **A week is due when the one
before it has been taught**, which is real data —`learning_session`, since
stage 1— and not a prediction made in September.

This is not an interface preference that can be softened later with a gentler
color. It is the absence of the data: there is no target date stored anywhere to
compare against. Adding one later “just as a reminder” brings back the whole red
wall, and that is why it is written down here.

### 2. What the calendar does store is three things

`days` on the subject (which days it is worked, 1 Monday to 7 Sunday),
`starts_on` (informational), and `teaching_break` hanging off the adult.

Breaks hang off the adult and not the subject because **a family does not take a
vacation from math**: when it stops, it stops everything. Sharing them is also
what makes three siblings' projections line up.

A subject with no days is “whenever we open it”, which is what everything did
before this existed. Telling “not today” to someone who never told us their days
would be inventing a rule for them.

And a break only costs a week if it eats **all** the days that subject is worked:
a long weekend from Thursday to Sunday takes nothing away from a subject worked
on Mondays and Wednesdays, and skipping the week anyway would set a thirty-week
course back for a break it never crossed paths with.

### 3. The projection comes from the real pace, or not at all

`pace()` measures weeks taught per calendar week **up to today**, not up to the
last session: a subject untouched since March is going slower than it was in
March, and measuring up to the last session would report the pace of the good
streak forever.

With fewer than three weeks taught it **returns `None`**, and the interface says
it does not know yet. Two sessions are a fortnight of enthusiasm; drawing an end
date through two points produces a number that looks like a measurement, on the
one screen a family might have to show. It is document 12's rule applied to
arithmetic: **what cannot be verified abstains.**

And the projection lands on the **last day worked** in that week, not on its
Monday: “the week of the 7th” is not a date anybody recognizes, and half the time
its Monday has already gone by.

### 4. Course → unit → week, in one pass and not two

Document 16 proposed two sequencer passes: first the units, then the weeks of
each one. **It is not done that way**, and it is worth saying why, because the
document was not wrong — it was solving a problem that does not arise here.

Its reason was the retrieve-before-generate pattern at two scales, because of
catalog size. But `shortlist()` already cuts the catalog down to three times the
number of weeks before the single call there is, so it fits. Two passes would be
six calls to the model instead of one —one to three minutes each on this laptop—
and twice the surface of fragile parsing, in exchange for nothing measurable.

So the sequencer emits both together:

    BLOCK 1 | Mesopotamia | 1-4 | Where writing and law appear
    WEEK 1 | SOURCE 3 | AFTER - | explain how the first cities fed themselves
    WEEK 2 | SOURCE 7 | AFTER 1 | compare the laws of two cities

The table is called `curriculum_block` because `curriculum_unit` is already
**the subject**. In the product's vocabulary (ADR 002) this is the unit, which is
what the family sees.

### 5. `AFTER` is optional, and has to stay that way

The model does not adopt a new field all at once: for a while it writes some
lines with it and others without it. A pattern that required it would stop
matching half the plan, **and that half would disappear without an error**.

That has already happened twice in the previous stage, both times with the quiz
shuffle. A third time is not needed to learn it.

### 6. A plan that parses but says little is flagged, not silently accepted

The sequencer's first pass with the new format returned, for an eight-week
course, **a single unit covering all of them** and a progression `AFTER 1`,
`AFTER 2`, `AFTER 3`… all the way to the end. Both parse, both are saved without a
warning, and both are the model returning the shape of the answer without the
answer: a unit that covers everything is the flat list with a title on top, and a
chain of dependencies says nothing the order did not already say.

The prompt can be tightened —and it was, with the arithmetic spelled out: the
weeks divided by five is the number of units— but tightening a prompt is not a
guarantee, it is a request. What is deterministic is **looking at what came
out**: `what_the_plan_says()` counts the units and looks at the shape of the
dependency column, and says so in the review note, under “Worth a second look”.

These are not warnings that the sequencer failed: they are observations about
what it produced, and that is why they are kept apart from the rejections.
Whoever reads the note is the one who decides whether to sequence again, and
noticing it by reading eight rows of a table is not free.

### 7. The progression informs, it does not block

A week that builds on weeks 2 and 3 says “builds on 2 and 3, which nobody has
taught yet” quietly, and prevents nothing. The plan is a proposal, and the family
moves through it however suits them; turning the dependency into a lock would be
the red wall again, through the door next to it.

What is rejected is a forward dependency: a week that declares it builds on a
later one is not a progression, it is a cycle, and the notice would point forward
forever.

## Consequences

`/today` says what gets worked on today, for which child and which week, and at
Christmas it says “Christmas” instead of going blank. Checked against the stack:
the subject goes quiet on 23 December and comes back on 6 January, which is the
first Wednesday outside the break —Monday the 4th is still a holiday, and Tuesday
is not one of its days—.

And along the way four misalignments from stage 3 turned up, all four without
symptoms, all with the same cause: four places that had to agree on what a
child's week is made of, and none of them talked to the others.

- `ready` required a quiz from everyone, so the whole course of a child on
  narration read as unprepared.
- Deletion went through three hand-written columns, so narration notes survived
  a request to delete the child.
- `PARTS` did not know about narration: recording “we did the narration”
  returned 400.
- And the syllabus row in the frontend repeated the first mistake, so the prepare
  button never went away.

The vocabulary now lives in `tools/formats.py`, and all four import it.

## What was not done

- **Alignment to standards (CASE).** It is still in document 16, and still
  optional and *a posteriori*. It needs an external API in a product whose premise
  is that the data does not leave the machine, and it is the piece of the
  milestone with the least value for our own use.
- **Dates per week**, not even “approximate” ones. See decision 1.
- **Blocking a week because of its progression.** See decision 6.
- **The family session** —one session with several children and different
  outputs— and **subject recommendations** from the embedded material. Both still
  stand, and they did not fit in this batch without making it unreadable.
