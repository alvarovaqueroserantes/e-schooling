# 7. Roadmap

A concrete order, designed to validate quickly before investing in the
more costly parts (the family interface, production-grade authentication).

## Phase 0 — Done

- Extraction of the 96 URLs from the reference channel.
- Custom ingestion module working (YouTube + PDF + EPUB →
  `knowledge_base.jsonl`), tested with real data.

## Phase 1 — Fork and setup

- Fork `lfnovo/open-notebook`, deployed locally or on your own
  server (see document 6 for RAM requirements).
- Confirm that the es-ES locale and the Docling integration already cover
  what is needed without writing code.
- Configure the AI models (a cheap one for routine use, a more
  capable one reserved for complex tasks) via Esperanto.
- Load the first channel (the 96 videos) as real sources inside the
  fork, using its own ingestion pipeline.

**Success criterion for this phase**: being able to chat with citations about the
96 videos, inside the fork, with no new code yet.

## Phase 2 — First educational Transformation

- Create the "Teaching guide" Transformation (document 3): a prompt that
  takes a source + a simple age/level (still without a formal `StudentProfile`;
  it can be a free-text field at first) and generates a
  lesson plan.
- Test it by hand on several sources from the channel, adjusting the
  prompt based on what comes out.

**Success criterion**: generate a genuinely usable teaching guide
from a real video, without having touched the fork's engine.

## Phase 3 — Domain models

- Add `Guardian`, `StudentProfile`, `CurriculumUnit` following the
  design pattern the project already uses (document 2).
- Connect the `StudentProfile` to the Transformation from Phase 2, instead
  of the free-text field.

## Phase 4 — The curriculum sequencer

- Build the new LangGraph workflow that takes all the sources
  of a `CurriculumUnit` + desired duration + `StudentProfile`, and
  returns the scope-and-sequence (document 3).
- Chain automatically: for each week of the plan, trigger the
  "Teaching guide" Transformation on the corresponding source.

**Success criterion**: ask for "an 8-week History syllabus from
this channel, for a 12-year-old" and receive a week-by-week plan
with its teaching guide generated.

## Phase 5 — Family interface and real authentication

- A dashboard to manage student profiles.
- Separate adult/child views (the child only sees what the adult approved).
- Replace the fork's basic authentication with real per-family
  login (documents 2 and 5 — this becomes non-negotiable as soon
  as more than one adult or any minor's profile is involved).

## Phase 6 — Only if you decide to scale to other families

- A real legal review of children's privacy (document 5) before
  opening to any family other than your own.
- Define a written data retention policy.
- Reconsider at that point whether any piece should move to a
  managed service (document 6) to reduce the operational load of
  supporting third parties.

## What NOT to do yet

Do not build Phase 5 or Phase 6 before validating that Phase 4
(the sequencer) really generates useful curriculum. It is the piece with the most
uncertainty in the whole project — everything else is, to a greater or lesser
extent, assembling pieces that already exist and work.
