# 039 — Source fit and spaced recall

**Date:** 2026-09-24 · **Status:** accepted · **Stage:** learning brief, step 2 of 3

## Context

A coherent goal and age-appropriate sequence are not enough if the chosen material does not teach
the goal. Ranking a source by its title and opening text can find candidates, but it cannot show
that the plan's objectives are actually supported. The family also needs a lightweight way to bring
important ideas back after a week without turning missed reviews into overdue coursework.

## Decision

- **Check the goal against passages before sequencing.** The stable `Source fit` transformation
  breaks the family's goal into observable objectives and assigns each one `supported`, `partial`
  or `unsupported`. It sees only retrieved passages from the family's material. The existing
  title-and-opening-text ranking selects candidates; it is not evidence of fit.
- **A supported week carries a local citation.** The BFF validates the source record, exact mark
  and verbatim excerpt against that source's full text. The sequencer can use only objectives with
  verified support and must preserve their source and objective pairing. Partly supported and
  unsupported goals are left out and shown as gaps. If no goal is supported, no new plan is saved.
- **Show provenance without grading trust.** Author, publisher and publication date appear when
  supplied; missing values are shown as unknown. Reading fit by age is advisory and comes only
  from selected passages. The product does not calculate a reliability score or discover sources
  on the web.
- **Book notes remain family-authored material.** The family may add a title and their own notes,
  with author and edition optional. The app generates Markdown and sends it through the existing
  document ingestion path. It labels the result as notes, not the full book; answers and citations
  can use only those note passages.
- **Schedule parent-rated oral retrieval.** Completing a week creates its first review seven days
  later. “Remembered” advances 7 → 14 → 28 days; “with a hint” keeps the interval; “not yet” resets
  it to 7. The parent asks aloud from the existing quiz or narration, or uses the objective as an
  open question. The child enters no answer and is not automatically assessed.
- **Reviews never gate the course.** Due reviews remain available after their date and do not hold
  up later weeks. There is no streak. Existing sessions are not backfilled. Re-sequencing deletes
  only the affected week's review calendar when its source or objective changes.
- **Schema changes are additive.** Migration 024 creates optional per-week, per-profile review
  state without retroactive rows. Migration 025 stores the source-fit report and verified support
  on the unit and its weeks. Existing session records keep their meaning.

## Consequences

- A source that is merely topically similar can no longer justify a week's objective. Families see
  the passage and can add relevant material or adjust the goal when coverage is missing.
- Partial coverage can still produce a useful syllabus from its supported objectives, while making
  the omissions visible.
- The fit report is a grounded planning aid, not a verdict on source quality. Reading accessibility
  is also approximate and should be read as a prompt for adult judgment.
- Families can reuse their own notes when they do not have a digital copy of a book. Nothing in the
  notes workflow implies that eSchooling has read the book itself.
- Retrieval practice is a small adult-led habit that fits around family schedules. A missed date
  changes no other part of the course.
