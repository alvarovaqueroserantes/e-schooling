# 015 — Flashcards come back because time passed

**Date:** 2026-09-09 · **Status:** accepted · **Stage:** 5 of the improvement plan

## Context

Point 3 of document 17: question-and-answer flashcards, **cumulative** — week 7's
include week 3's—, printable because many families work on paper.

Two decisions do almost all the work, and both are about **not asserting**.

## Decision

### 1. Flashcards are derived, not written

The obvious thing is a prompt that turns the guide into flashcards. It is the
wrong thing.

The quiz already exists, it is already question and answer, and since stage 3 its
key carries **the text of the correct option** next to the letter. So a flashcard
is the question on the front and that text on the back: content that has already
been through the shuffle, the answers guard and the marking notes.

Generating new flashcards would put **unverified claims in a child's hands**;
deriving them inherits everything the quiz earned. It is cheaper too —39 model
calls that are never made— but that is not the reason. The reason is that in this
project the model does not assert anything without something checking it, and a
flashcard is a claim with the answer printed on the back.

### 2. The spacing is a function of time, not of the child

A flashcard comes back one, two, four and eight weeks after it first appeared.
Doubling intervals, computed **from the week number alone**.

Real spaced repetition schedules according to whether the child got it right.
This platform does not know that: it records that a week was taught, never how it
went, and it refuses to grade in four documents. A schedule that pretended to know
would be inventing **the one measurement the whole project declines to take**.

So the claim the screen makes is small and true: **this card is here because time
passed**, not because anybody thinks you have forgotten it.

And only the weeks **that were actually taught** come back — it has known that
since stage 1. A flashcard from a week nobody reached is not review, it is
homework arriving early.

### 3. Half a flashcard is not a flashcard

If the question or the answer is missing, the card is not created. And a quiz
whose key cannot be read **yields no cards at all, and it says which quizzes those
were**, instead of guessing a back.

Whoever turns a card over and finds the wrong answer learns that the deck cannot
be trusted, and from then on it is furniture. It is the one outcome worth avoiding
entirely.

### 4. Cut lines, not a fold

A fold forces double-sided printing with the back mirrored, and the first person
who tries it finds every answer upside down. The sheet puts front and back on the
same card, and whoever wants real cards cuts them out.

## Consequences

Nora's week 6, with six weeks taught, comes out with **16 flashcards**: its own
and those from weeks 5, 4 and 2. Each one says which week it comes from, and the
ones coming back look different from the new ones — in the border and in the
words, because “week 2” is what explains why it is there.

## What was not done

- **Flashcards for a child on narration.** They have no quiz and are not going to
  have one, so they have no flashcards. A model could give them some, and we would
  be back to the unverified claim. It is stated here instead of being discovered
  through an empty deck.
- **Marking a flashcard as known.** It is the first step toward scheduling by
  whether the child got it right, which is decision 2 in reverse.
- **The two open questions.** They carry no answer on purpose: they are there to
  be talked through. A flashcard with a blank back is not a flashcard.
