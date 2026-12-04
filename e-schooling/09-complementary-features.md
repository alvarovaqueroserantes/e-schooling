# 9. Complementary features

Ideas that came out of researching communities, forums and adjacent
products — they were not in the original plan and, with varying degrees of
priority, fit well with what was already designed.

## The one that adds the most value for the least effort: portfolio and automatic record-keeping

In the United States, the legal requirements for homeschooling vary
enormously by state — from none (Texas) to very strict
(New York requires a plan at the start of the year, four quarterly
reports of hours and content, and an annual assessment; Pennsylvania
and Ohio require a portfolio review by a certified evaluator).
Keeping that record by hand is, as several sources agree, one of
the tasks homeschool families hate most.

**This is almost solved already by the architecture that was chosen**: every
generated `SourceInsight` (every teaching guide, every quiz) already has a date,
a source and an associated objective — it is literally the raw material of a
report of "what was taught, when, and with what material". Adding a
view that exports this in the format each state asks for (attendance,
subjects covered, work samples) turns a mandatory legal record
into an almost free by-product of using the platform
normally — unlike the competition, where keeping the record
is a separate task.

**Where it fits**: as a new view in the family dashboard (document
2, Phase 5), not as a new transformation — it is a report on the
data that already exists.

## Differentiation per sibling from the same material

EduGenius (one of the competitors in document 1) points to this as
its most valued feature: a family with several children of different
ages wants the *same* base material (the same channel, the same
books) but adapted to each one's level. The architecture already
allows it naturally: one `Source` can feed several
Transformations, one for each `StudentProfile` — there is no need to
duplicate the content, only to generate a different teaching guide per
profile from the same source.

## A content safety layer, beyond human review

Document 5 already establishes that no content reaches the child without
the adult reviewing it first. As an additional layer (not a substitute), it is
worth adding an automatic classifier that flags generated content
that strays from what is expected (inappropriate topics, wrong
tone) *before* the adult reviews it — it reduces the manual review
load as the catalog of generated content grows.

## Accessibility for the youngest

If the goal really is "children of all ages", part of the
audience (those who do not yet read fluently) cannot use a
text-only interface. Given that the chosen stack already includes text-to-speech for the
podcast format (document 6), extending that same piece so the
child can *listen to* the generated guide or story, not just read it, is
a natural extension more than a new feature.

## A feature for later, not now: sharing curriculum between families

A case study of a similar product documented that adding
community features (shared plans, homeschool co-op-style
coordination) tripled usage. It only makes sense
from Phase 6 of the roadmap (when several families are already
using the system) — mentioning it now is only so the idea is not lost,
not to build it ahead of time.

## Priority summary

| Idea | When to build it | Relative effort |
|---|---|---|
| Portfolio/automatic record-keeping | Phase 5 | Low — the data already exists |
| Differentiation per sibling | Phase 3-4 | Low — the architecture already allows it |
| Content safety classifier | Phase 5 | Medium |
| Voice accessibility | Phase 4-5 | Low — reuses the TTS already chosen |
| Sharing curriculum between families | Phase 6+ | High — it means a social network inside the product |
