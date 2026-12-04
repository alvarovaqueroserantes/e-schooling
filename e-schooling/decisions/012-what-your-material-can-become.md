# 012 — What the material you already have can become

**Date:** 2026-09-09 · **Status:** accepted · **Stage:** 4 of the improvement plan

## Context

The family types a subject's name into a text box. Whether there is any material
behind that name, it finds out three minutes later, when the sequencer comes back
with a syllabus made of whatever it had closest to hand.

In this installation there are **96 videos and thirteen planned weeks**. Almost
everything that was loaded is used by nothing, and nothing says so.

Document 16 had identified this as the most valuable and cheapest part of its
milestone 2, for the right reason: “the material is already embedded, so grouping
by affinity is a query, not a model”.

## Decision

### 1. The recommendation is a name to give the sequencer

This is what makes the feature come almost for free, and it is worth saying
before anything else. A subject **shares the whole notebook**, and `shortlist()`
then picks by affinity to the subject's name. So proposing “Ancient Mythology and
Civilizations” is proposing exactly the group of sources this code found
together.

**Nothing is moved or copied.** There is no new notebook, no duplicated sources,
no table relating groups to material. The group is a phrase, and the machinery
that already exists does the rest.

### 2. Grouping is arithmetic; naming is the only thing a model does

Spherical k-means seeded by farthest point. Both halves matter:

- **Spherical** because they are embeddings: what carries the meaning is the
  direction, not the length. Without normalizing, the “closeness” shown to the
  family stops being a cosine — measured: it comes out at 4.8 and 5.0 instead of
  between 0 and 1— and that is exactly the number that decides whether a group is
  offered.
- **Farthest point and not random**, because a recommendation that comes out
  different every time it is requested is not a recommendation. Measured too:
  **eight random seedings on the same data give eight different partitions.**
  There is no seed to remember and no run to repeat.

The name is the only call to the model, one for all the groups, and it is the
part that **is allowed to fail**: a name that does not fit the format is discarded
and the group is offered without one, which leaves the family typing the name, as
it does today anyway.

### 3. There are always k groups; only some are subjects

It is the awkward property of any partition: ask for five and you get five,
whether there are five things in there or not. A group is left out for two
different reasons, and both are stated:

- **too small** — three sources are not a term, whatever they have in common;
- **too loose** — its members are farther from their own center than the average
  across groups.

The floor is **relative** on purpose. Material from a single channel all looks
alike: an absolute threshold would reject everything or nothing. Measured with
the 96 videos: asking for three gives three groups and zero leftovers; asking for
five gives four subjects and **two materials that go with none of them**.

### 4. Closeness is shown, not hidden

Each group carries its number —0.75, 0.73— on the screen. It is what says whether
this is a subject or a heap, and hiding it would be asking the family to trust a
partition it cannot see.

### 5. What comes out is stored

Computing it costs embedding 96 descriptors and one call to the model: about a
minute. A screen that takes a minute to load does not get opened twice. It goes
through the task queue and is stored in `subject_suggestion`, and a new run
**replaces the previous one entirely**: half of last week's answer next to half
of this week's is not an answer.

## What was not done, and why

Document 16 asked for three things in this section. The first has been done. The
other two are not pending work: they are things that, looked at closely, this
product should not do.

**“From the age”: what is usually studied at age 9.** It sounds harmless because
the document says “as a suggestion and never as an obligation”. But that list has
to come from somewhere: either I write it or a model invents it. Either way it is
the platform deciding what a child ought to learn, which is exactly what
document 01 rejects and the reason many families do this at all. The honest
version of that idea —“what your material can give a nine-year-old”— is the
first one with the age written into the objective, and the sequencer already does
that.

**“Detecting gaps”: you are missing material on X.** To know what is missing you
need to know what being complete would look like, and that is a curriculum
standard. Same problem. What can be said without inventing a canon is **what is
left over**: how many materials fit in no group. It is the same information from
the other side, and it can be measured without deciding for anyone what they
ought to be teaching.

## Consequences

The channel's 96 videos come out as three subjects —“Conspiracy, Religion and
Civilization” (54), “Classical Literature and Empire” (33), “Ancient Mythology
and Civilizations” (9)— with their closeness in plain view. The third is exactly
what Nora and Owen are studying.

The suggestion appears **above the box where the name is typed**, because that is
what it exists for, and a button puts it in there.
