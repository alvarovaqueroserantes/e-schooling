# 16. Real syllabi — milestone 2

Today's sequencer spreads sources across weeks, and it does that well. But a
real syllabus — what a school calls *scope and sequence* — is more than a list of
weeks, and it is the biggest differentiator against NotebookLM.

This milestone turns it into a syllabus a family can show an evaluator without
blushing.

---

## What the current syllabus lacks

| Today | A real syllabus |
|---|---|
| Loose weeks with one objective | Units that group weeks, with a central idea |
| Progression implicit in the order | Declared progression: what builds on what |
| One objective per week | Objectives per unit, per week and per session |
| No cumulative assessment | A unit wrap-up that checks several weeks' worth |
| No calendar | Real dates, with vacations and the family's pace |
| No standards | Optional alignment to what the state requires |
| One isolated subject | A course: several subjects living side by side in the week |

---

> **Status:** everything is done except section 3 — standards — and so is the
> family lesson that came out of the external research (phase 4, September
> 2026). Of section 5, the first item was done, which was the valuable one; the
> other two were dropped with good reason, and that reasoning is written down.
> The details, and what was decided the other way around from what is written
> here, are in
> [`decisions/010`](decisions/010-the-plan-follows-the-family.md),
> [`011`](decisions/011-everyone-at-the-same-table.md) and
> [`012`](decisions/012-what-your-material-can-become.md).

## 1. A three-level structure

**Course → unit → week**, instead of just weeks.

- **Course**: "Ancient history, 30 weeks, for a 9-year-old".
- **Unit**: "Mesopotamia" (weeks 1-6), with its central idea and its closing
  assessment.
- **Week**: what already exists.

This changes the schema — it would need a `curriculum_unit_block` table between
`curriculum_unit` and `curriculum_week` — and it changes the sequencer, which
moves to working in two passes: first it decides the units, then it spreads the
weeks within each one.

It is the same retrieve-before-generating pattern that is already used twice,
just applied at two scales.

> **How it was done:** the table exists and is called `curriculum_block`,
> because `curriculum_unit` was already the subject. **The two passes do not.**
> What called for them was the size of the catalog, and `shortlist()` already
> cuts it down to three times the number of weeks before the one call there is:
> it fits. Two passes would be six calls to the model
> instead of one, at one to three minutes each, and twice the surface of fragile
> parsing, in exchange for nothing measurable. The sequencer emits `BLOCK` and
> `WEEK` in the same output.

## 2. Declared progression

Today the progression exists but is implicit: the model puts things in order and
the result looks reasonable. A syllabus has to be able to say **what requires
what**.

Each week declares which other weeks it depends on. That makes it possible to:

- Warn if week 7 is approved without week 3 having been prepared.
- Rearrange the syllabus when a family skips a week because of illness.
- Show the adult the syllabus map, not just the list.

> **How it was done:** a `builds_on` field with week numbers, which the sequencer
> writes as `AFTER 2,3` or `AFTER -`. A forward dependency is rejected — it is not
> a progression, it is a cycle — and the warning **informs and does not block**:
> the plan is a proposal, and the family works through it however suits them.
> Turning it into a lock would be the red wall coming in through the side door.

## 3. Alignment to standards — optional

Document 07 said "no alignment to curriculum standards". That no longer needs to
stay true.

**CASE Network 2** (1EdTech) exposes the standards of all 50 US states as JSON
through a REST API, with free access for non-commercial entities. The state
agencies themselves publish them in CASE format, and the network replicates them
in a single place.

**Sources:** [CASE Network 2](https://www.1edtech.org/1edtech-article/1edtech-and-common-good-learning-tools-launch-major-upgrade-to-database-of-state),
[CASE specification](https://www.imsglobal.org/spec/case/v1p0/jsonld).

### How it fits without betraying the proposition

This is delicate. Document 01 says that **the adult decides what gets taught**,
and many families homeschool precisely to step outside the school framework.
Imposing Common Core would contradict the proposition.

So alignment is **optional and after the fact**:

1. The syllabus is generated just as it is now: from the sources and the
   profile.
2. If the family asks for it, each objective is **mapped** to the standard it
   most resembles, and the coverage is shown: which standards the course touches
   and which it does not.
3. Never the other way around. The standard does not dictate the syllabus; it
   serves to answer an evaluator and to spot gaps.

And for Spain, the LOMLOE has no published equivalent in CASE, so another route
would be needed there.

## 4. A real calendar

A 30-week syllabus with no dates cannot be followed. It needs:

- A start date and a pace (five sessions a week? three?).
- Vacations and breaks.
- What to do when delays pile up: rearrange, not delete.

With that, `/today` stops saying "this is what is prepared" and starts saying
**"this is on today"**, which is what its name promises.

> **How it was done, and the part that was decided the other way around:** there
> is no date per week. None. Giving each week a date in September is exactly
> what produces the red wall as soon as a child falls ill, and "rearranging" on
> that basis still leaves a plan to fall behind on. A week is due when the one
> before it has been taught. What is stored: the days each subject is worked, the
> breaks — the adult's, not the subject's: nobody takes a vacation from math —
> and a projected finish drawn from the real pace, which **abstains** with fewer
> than three weeks taught.

## 5. Recommending subjects

Today the family types the name of the subject into a text box. It could be much
more useful:

- **From the loaded material**: "your 96 videos are enough for three subjects:
  ancient history, comparative mythology and archaeology".
- **From the age**: what is usually studied at 9, as a suggestion and never as
  an obligation.
- **Spotting gaps**: "to cover this whole subject you would need material on X"
  — and offering to look for it.

The first item is the most valuable and the cheapest: the material is already
embedded, so grouping by affinity is a query, not a model.

> **How it was done, and what was dropped.** The first item, done: spherical
> k-means over the embeddings that already exist, seeded by farthest point so the
> answer does not change from one question to the next. The 96 videos come out
> as three subjects with their closeness in plain view, and the recommendation is
> literally **a name to give the sequencer** — nothing is moved or copied,
> because `shortlist()` already picks by affinity to the name.
>
> The other two **are not done, and they are not pending work**. "What is
> usually studied at 9" has to come from somewhere: either I write it or a model
> invents it, and both amount to the platform deciding what a child should learn,
> which is what document 01 rejects. "You are missing material on X" needs to
> know what complete would look like, which means a standard: same problem. What
> is said, because it can be measured without inventing a canon, is what is
> **left over** — how many materials do not fit into any group.

## 6. Several subjects at once

A real course is four or five subjects living side by side. Today each one lives
on its own. It needs a **cross-cutting** week view: what is on this week across
all of a child's subjects, and how much time it adds up to.

> **How it was done:** `/today` lists what is on today across all the subjects of
> all the children, each with the first week nobody has taught yet. What it does
> not have yet is the total time, which needs the duration per session and not
> just per week.

---

## What this milestone does not do

- **Marks or grades.** Document 01 rules them out, and they are still ruled out.
- **Generating the syllabus from the standard.** That would be the opposite
  product.
- **Standards from other countries** beyond the US, until there is demand.

## Success criterion

> A family creates a 30-week course split into five units, with a calendar that
> starts in September and respects the Christmas break; sees which of their
> state's standards it covers and which it does not; and `/today` tells them
> what is on today in their child's three subjects.

---

Next: [17. The material studio](17-the-material-studio.md).
