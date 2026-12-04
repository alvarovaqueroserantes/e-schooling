# 020 — Measuring what has already gone wrong

**Date:** 2026-09-09 · **Status:** accepted · **Stage:** cross-cutting

## Context

The roadmap asks for automated quality metrics — "anchored ideas, unsupported,
length, language" — and notes that they have been done by hand three times.

Doing them by hand is not the problem. The problem is **when** they get done by
hand: after somebody notices something is off, which in this project has meant
after six unshuffled quizzes and after a whole batch of guides without a single
citation.

## Decision

### 1. It is not a metrics dashboard: it is the list of what has already failed

Every check is a failure this code has actually had:

- **a guide with ideas and no citations.** When the rename turned `parecido`
  into `similarity` inside a regular expression, anchoring stopped producing
  anything. Nothing failed. The guides simply stopped citing, and it took reading
  six of them to notice.
- **the answer key above the heading.** Asking for richer marking notes made the
  model write "Correct answer: A" under the question, where the guard's cut does
  not reach.
- **an unshuffled quiz.** Twice: once when the shape of the answer key changed,
  once when the shape of the options did. Both times the correct answer stayed
  where the model put it.
- **material in the old language**, which tells you what is worth regenerating.

A list of every metric that could be wrong is a list nobody reads. This one is
meant to be short and almost always empty.

### 2. The check uses the real guard, not a second opinion

`leaks()` uses `REVEALS`, which is the pattern deployed in the child view.
Writing a version of its own here would measure something that resembles what
does the protecting, and the two would drift apart the moment one of them
changed.

### 3. The language check is a heuristic, and it says so

A dozen words that abound in one language and are missing from the other, and
the question is only asked of texts longer than forty words. It is not language
identification: it is "is this the old material in Spanish?", which is a
question with two possible answers and much easier to get right.

## What happened when it ran for the first time

And this is the part worth telling, because **the failure was in the
measurement, not in the material**.

The first pass over this installation said:

- **"0 ideas, 8 citations"** in one guide. The idea pattern required a bullet, a
  number or bold text at the start, and that guide writes its ideas as bare
  lines. Eight citations without a single idea is not a shape that exists.
- **zero answer letters in three quizzes**, which were thereby silently exempted
  from the shuffle check. The key wrote them as `1. **B** – text` and the
  pattern did not account for the emphasis around the letter.

I caught both because the numbers were impossible, not because anything failed.
**A measurement that is confidently wrong is worse than having none**, because
it is exactly what people stop checking by hand as soon as they have it. The two
shapes that broke them are now the data for their tests.

With both fixed: 13 weeks, 90 ideas, 87 anchored, 0 unsupported, 43 disputed,
and **nothing worth looking at**.

## What was not done

- **Scoring the material.** It counts and flags; it does not say whether a guide
  is good. That is the adult's call, like everything else here.
- **Running it only after generating.** It would be a warning at the worst
  moment — while waiting for something else — and this report is for when
  somebody sits down to look.
