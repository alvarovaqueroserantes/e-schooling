# 038 — A learning brief shapes the plan

**Date:** 2026-09-24 · **Status:** proposed · **Stage:** learning brief, step 1 of 3

## Context

The project lead tested LIVE and found two faults in the plans:

1. **They ignored the child's age.** The sequencer prompt already said "match the ambition to the
   age", and the profile block already carried the age, yet a 12- and a 17-year-old learning about
   pyramids got the same weeks.
2. **They covered everything in the sources.** Nobody had said what the child should get out of the
   material, so the plan had no end point other than the catalogue itself.

The owner wants the fix to work like a consultant: a short exchange with the parent before any plan
is made.

## Decision

- **A `learning_brief` record per unit** (migration 023, unique on `unit`): the parent's goal and
  reason, the consultant's questions and the parent's answers, and the consolidated brief text.
- **Two prompts, two steps.** `learning-consultant.md` ("Learning consultant") reads the profile,
  goal and reason and asks three to five questions as `QUESTION n | ...` lines.
  `learning-brief.md` ("Learning brief") consolidates everything into four lines: `GOAL`,
  `PRIOR KNOWLEDGE`, `OUTCOME`, `EVIDENCE`. One line per item because local models follow that
  reliably and it parses strictly (`learning_brief.py`). Questions written without the format are
  rescued from lines ending in `?` and reported. An unusable brief falls back to the parent's own
  words, never to nothing.
- **The parent can edit the brief, and their edit wins.** Nothing regenerates it behind them.
- **Where the age and brief go.** The sequencer, week guide and child material always get a depth
  line for the child's age. When present, the learning brief also guides the plan and weekly
  material, and sources are ranked against subject plus goal. A unit without a brief still gets
  age-appropriate weekly material. The review note shows the brief.
- **Age as a stated depth, not an inference.** `depth_for(age)` names four bands in terms of what
  the child does (describe → explain causes → weigh interpretations). Stating it is the same choice
  `session_minutes` made: an inference the model has to make comes out differently every run.
- **Both calls are tasks** (`brief-questions`, `brief`), like the syllabus, and the BFF routes sit
  behind the same family check (`_unit_of_the_account`).
- **Model routing:** both prompts run on the free tier's defaults (reasoning off, 8,192 tokens), and
  both are tasks in the evaluation harness so they can be measured like the rest.

## Consequences

- Planning is still possible without a brief; the step is offered, not forced. Age-appropriate
  depth applies either way.
- The sequencer and weekly generators always see a depth line, so plans and child material for
  units without a brief can change. That is the first fault being fixed, not a regression.
- Starting again with a new goal clears the questions, answers and brief: they belonged to the old
  goal.
- Not in this step: recommending or ranking sources against the brief (a later branch), and
  measuring on real units whether the questions and briefs differ by age as intended. The
  evaluation template has items for that.
