# 018 — The list of what is allowed

**Date:** 2026-09-09 · **Status:** accepted · **Stage:** 5 of the improvement plan

## Context

The hands-on activity is the last of the five formats in document 17, and the
only one where **the guard cannot be anchoring**.

Every other check in this product asks the same question: does the source
support it? For an activity that question is beside the point. "Use a candle" is
not wrong about the material — it is wrong about a kitchen with a seven-year-old
in it.

## Decision

### 1. A list of what is allowed, not of what is forbidden

"Avoid anything dangerous" is a negative, and a negative can be walked straight
through without noticing: **there is always one more dangerous thing that nobody
put on the list**. "Only these things" cannot be walked through, and that holds
for the things nobody thought of too.

The failure mode of a list like this is **refusing a safe activity**, which costs
a minute. The failure mode of the other kind is letting through one that is not
safe.

91 entries, deliberately boring: paper, string, water, a cup. And what is left
out is left out in writing: scissors and any blade; matches, candles, fire, the
oven, the microwave and anything hot; batteries and anything that plugs in;
balloons, marbles and beads, which is what a choking hazard looks like; glass and
mirrors; cleaning products, medicines and anything to be tasted or swallowed.

### 2. And a second net over the whole text

Because an unsafe instruction can be built **entirely out of allowed things**:
"put the cup of water in the microwave" asks for nothing that is off the list.

It is not the guard — the list is — but it is what catches the case above. And it
also catches the list's real gap: "a box of matches" passes the list because
"box" is allowed, and only the net stops it.

### 3. Rejection is total, not a trim

An activity that asks for one thing off the list is thrown away **whole**.
Trimming the line would leave step four saying "now heat it" with nothing to heat
it with, which still reads like an activity and is a child improvising with fire.

### 4. Three attempts, then it stops

A model that has reached for the stovetop twice is not going to find the
paper-and-string version on the fifth try. And a loop that keeps insisting until
something passes is a loop that ends up slipping an unsafe activity through a
hole in the list.

**No activity is a valid result**, and the reasons are returned.

### 5. No safety notes

The prompt forbids them explicitly. An activity that says "be careful with"
something is admitting that the something is there; here it is not, and the
warning would suggest otherwise.

## Checked against the model, not only in tests

The first real activity came out **safe on the first attempt**: build a
cardboard pyramid, put a stone on top for the Ben Ben, and use a flashlight to
see how the light hits it from different angles. All from the list.

And to see the rejection for real, the list was shrunk to six things and the
request was made again. **Three attempts, three rejections** — glue, magnet,
ruler; cardboard, flashlight; box, stick, feather — and nothing saved. The model
kept reaching for things that were not there instead of finding the paper-only
version: exactly the behavior that needs stopping.

## What the test that compares the two nets found

`clothes pin` was on the allowed list **and** the net caught it because of `pin`.
The two contradicted each other: allowed by one, rejected by the other, so any
activity that hung something on a line was rejected for a reason that was not
true. A `pin` is a sewing pin; a clothes pin is not.

It was the test that compares the two lists with each other that found it, and
that is why it is written: they are two independent nets, and **any overlap
between them is a mistake in one of the two**.

## What was not done

- **Growing the list as needed.** It will grow, but one entry at a time and by
  hand. A list that grows automatically is not a list.
- **Generating the activity with the rest of the material.** Like the debate: not
  every week has one in it, and the step that checks it can refuse.
