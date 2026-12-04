# 006 — The same material for several children, without duplicating it

**Date:** 2026-09-08 · **Status:** accepted · **Stage:** after E

## Context

Document 09 names it as the feature families with several children value most,
and rates its effort as “low”:

> a family with several children of different ages wants the *same* base
> material (the same channel, the same books) but adapted to each one's level.
> (…) there is no need to duplicate the content.

Until now there was. `create_subject`, then called `crear_asignatura`, always <!-- english-guard: allow -->
created a new notebook, so giving the same channel to the second child meant
downloading the 96 videos again: forty-five minutes of waiting and two copies
that age separately.

It is not theoretical. While testing Stage C I created a second subject with four
videos that were already loaded, and the database ended up with **100 sources for
96 distinct videos**. The duplicates already caused a visible failure: Stage D
cited the same passage twice with different numbers, as if they were two
independent pieces of evidence.

## Decision

A subject can **share the notebook** of another subject in the same family,
through a `material_of` field when it is created. The original
subject is checked to be the family's own before the new one may read anything.

What is shared is the material, and only that. **Not the syllabus.** Each one
sequences its own syllabus against its child's profile, and from there come
different objectives, guides, stories and quizzes built from the same
transcripts. It is exactly the split document 09 describes: same channel, each
sibling at their own level.

## The consequence I almost missed

Sharing a notebook changes what deleting means. Stage E had added, sensibly, the
option to take the material along when deleting a child. With shared notebooks,
that **would take the videos away from the sibling**.

So deletion first checks whether any other subject uses that notebook and, if one
does, leaves it alone and says so (`shared_material`).
Checked by creating a third child with a shared subject and deleting them while
explicitly asking for the material to go too: the other two kept their 96.

It is the usual pattern in this project: a new feature is not only what it adds,
it is what it moves around in what was already there.

## What the screen says

Sharing material has an effect that is not obvious and has to be said: **whatever
you add to one subject reaches the other one too**. It is written in the
subject's header, with the name of the other subject and of its child, because
finding it out by surprise, when videos show up in another child's syllabus,
would be worse than not having the feature.

## What was not done

- **Unlinking a subject from its shared material** after it is created. It means
  deciding whether the notebook is copied or simply cut off, and nobody has asked
  for it yet.
- **Cleaning up the 4 sources already duplicated.** They are existing data in
  this installation, not a problem in the code, and deleting them is a decision
  for whoever owns them.
