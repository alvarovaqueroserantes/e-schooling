# 011 — Everyone at the same table

**Date:** 2026-09-09 · **Status:** accepted · **Stage:** 4 of the improvement plan

## Context

[ADR 006](006-same-material-for-several-children.md) already lets two siblings share
material —the same channel, the same books— without duplicating it. And it is
well solved for what it solves: each one has their own subject, their own
syllabus sequenced against their own profile, and their own guides, stories and
quizzes built from the same transcripts.

What families actually do with content subjects —history, science, geography— is
something else. They sit down **all together**, watch the same thing, and what
changes is what they expect from each child. The six-year-old recites two lines
of verse; the twelve-year-old takes on the argument.

That could be neither prepared nor recorded. Two parallel subjects are two
sessions; a family session is one.

## Decision

### 1. Children who already share a notebook can sit together

`teach_together()` groups by shared notebook and returns the groups with more
than one child. There is no need to ask: **it is exactly the setup the family
already made on purpose** when it created the second subject with “use the
material of”.

And the material on offer comes from that notebook and only from it. Offering
something one of the two cannot reach would be offering a session that cannot
happen.

### 2. Children go in as letters and come out as names

`STUDENT A`, `STUDENT B`, with their age and description, never their name. It is
document 05's rule, which until now enforced itself because `profile_block()` was
the only door and there was one child behind it.

With several there is a new and concrete temptation: labeling the blocks with the
names, because otherwise the adult cannot tell which is which. The letters exist
to have both — and `with_names()` puts the names back before anyone reads the
guide, because **two nine-year-old sisters cannot be told apart by age**, which is
exactly the case where a shortcut would have failed.

The substitution only touches a letter that heads a block. A looser pattern would
rewrite every heading in the guide, and the adult would read “## Sam Day at the
Museum” without knowing why.

### 3. The youngest sets how long the shared part lasts

`session_minutes()` has known since stage 3 how much each age can take. The part
they do together takes **the minimum**, and the number is written into the
profiles block instead of being left to deduction.

If the oldest set it, the six-year-old stops listening a third of the way in and
the rest of the family watches him squirm in his chair. Nothing fails; the
session simply does not work, and the adult has no way of knowing the software
was to blame.

What the older ones get in return is what they do **afterwards**, when the little
one gets up: the same material, taken further, on their own.

### 4. A session no longer requires a week

It is not a concession to this: it is a contradiction that had been there since
stage 1. The comment in migration 008 says the adult records “a museum, a walk, a
book read on the sofa”, and **none of the three is a syllabus week**. The API
forced them to be pinned to one, so the day at the museum counted as week 4 of
History.

With several children it becomes unavoidable. Syllabi are sequenced separately,
so two siblings who watch the same video rarely have it in the same week, and
often one of them does not have it in any week. Checked against the real data:
**across thirteen weeks spread over three children, not a single source appears
in two syllabi**. That child was taught all the same, and refusing to record it
would be the record lying from the other side.

So the week becomes optional and the session gains `source`: without it, a
session with no week is an hour with no content, and the report would say
“45 minutes” and nothing more. With it, it says “45 minutes with *The Nile*”,
which is what an evaluator asks. The report gives them their own section, “Taught
outside the syllabus”, because they are real but are not weeks of a plan, and
presenting them as such would say something false.

### 5. One session per child, not one per family

Forty-five minutes with a sibling is forty-five minutes **for each of them**, not
ninety for the household. The record is per child because the question is per
child: how many hours *this one* was taught.

One action, several rows. Each one lands in the week that child has for that
material, and in none when there is no such week.

## What was actually hard

Three things, and none of them was in the plan:

**`source.notebooks` does not exist.** The first version of the check “this
material is in a notebook they share” read it from the row, got `NONE`, and would
have rejected every material there is. The relation between notebook and source
belongs to upstream and is a graph edge, not a column. `sources_of()` now holds
the only query that finds it, and `notebooks_sources()` —which already knew it—
uses it instead of repeating it.

**`IF NOT EXISTS` does not change a field, and does not say so.** The whole
schema uses that clause, which is what makes applying a migration twice break
nothing. But making an existing field optional with `IF NOT EXISTS` **does
nothing, silently**: the field stayed required and the migration was marked as
applied. Plain `DEFINE FIELD` does not work either —it fails— and what is needed
is `OVERWRITE`. It is written down in migration 014: any future migration that
**changes** something already defined needs it.

**The model cites from memory.** The first family guide came out with “as
explained at 0:50-1:33” and “around 3:52-5:20”, times nobody checked. It is the
project's central rule slipping —the model never cites— and it cannot be
repaired: a wrong marker does not turn into a right one. The prompt now forbids
them, and the code **counts them and says so**, which is the same move the
sequencer makes with a plan that parses but says little. With the explicit ban,
the next output had none.

## Consequences

Nora (9) and Owen (14) share “Reference channel — History”, 96 materials.
Prepared in 50 seconds: a shared part that ends where the Egyptian story ends, a
question both of them can answer, and then Nora writing three sentences about
animals of the Nile while Owen defends a thesis on whether the myth justifies the
king's authority. **Different kinds of work**, not the same work made harder.

Recorded with one action: two sessions, one per child, both without a week
—neither has that video in their syllabus— and both with the material. Owen's
report shows them under “Taught outside the syllabus”, with the title, the
minutes and “the family”.

## What was not done

- **Inferring who was there** from who has that material in their syllabus. A
  family of three may want to sit two of them down, and inferring it would give a
  different, wrong answer. Who was there is stored.
- **Material from several notebooks in one session.** Two videos are two
  sessions; pretending otherwise would make it impossible to say what was watched.
- **Family stories and quizzes.** The story and the assessment still belong to
  each child, which is what stage 3 has just decided. What is shared is the
  session, not the assessment.
