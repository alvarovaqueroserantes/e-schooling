# 19. Roadmap

The order, with its success criterion. Each milestone ends in something that can
be shown working, just like the earlier phases.

---

## The order, and why this one

**1. Universal ingestion** (document 15) — because today only YouTube videos come
in, and that leaves out anyone who has their books as PDFs, which is almost
everyone. And because, once researched, it turned out to be **much less work than
it looked**: `content-core` already reads 56 formats, so it is interface and not
backend. Maximum unblocking, minimum risk.

**2. Real syllabi** (document 16) — because it is the biggest differentiator
against NotebookLM, and because it needs milestone 1 to be done: a 30-week plan
built only from YouTube videos is not a syllabus.

**3. The material studio** (document 17) — because it is what impresses most in
a demo but changes the proposition least. A beautiful audio track of a weak
syllabus is still a weak syllabus.

That order is deliberate: **substance first, shine after.**

---

## Milestone 1 — Universal ingestion

| | |
|---|---|
| **What** | PDF, Word, EPUB, audio, websites and Drive, from the product |
| **The expensive part** | Generalizing the position marker: page, chapter, section — the equivalent of a video's minute |
| **The cheap part** | The backend already reads the formats; what is missing is the interface, and removing the check that rejects anything that is not YouTube |
| **Risk** | That the citation loses its checkable link, and the differentiator with it. That is the real work of this milestone |

**Criterion:** a family drags in a 200-page PDF, an EPUB and three videos; all
five are loaded with their marker; and a guide cites page 47 of that PDF with a
link that opens the document right there.

**Met** for PDF, Word, EPUB and web ([ADR 022](decisions/022-a-position-that-is-not-made-up.md)),
with a correction the criterion did not foresee: a `.docx` **cannot** cite a
page, because Word does not store where pages break. It is marked by heading, or
by paragraph when it has no headings — which turned out to be the common case.
What remains is the family's own audio, which is one more loader and not a new
idea of position.

## Milestone 2 — Real syllabi

| | |
|---|---|
| **What** | Course → unit → week, declared progression, a real calendar, several subjects at once, and **optional** alignment to standards |
| **The expensive part** | The sequencer moves to two passes and the schema gains an intermediate table |
| **The cheap part** | Recommending subjects from the material: it is already embedded, so grouping by affinity is a query |
| **Risk** | That alignment to standards ends up dictating the syllabus. It goes in after the fact and optional, or it does not go in |

**Criterion:** a 30-week course in five units, with a calendar that respects
vacations, that says which of the state's standards it covers; and `/today`
saying what is on today in a child's three subjects.

## Milestone 3 — The material studio

| | |
|---|---|
| **What** | Audio for those who cannot read yet, mind map, cumulative flashcards, a printable session script, more formats for the child |
| **The expensive part** | Nothing, comparatively. Open Notebook already ships multi-speaker podcasts; a TTS still has to be configured |
| **The cheap part** | The mind map comes from the syllabus, which is already structured: it is drawing, not a model |
| **Risk** | Mistaking format for quality and competing with Google on its own turf |

**Criterion:** a six-year-old who cannot read opens their link, presses play and
listens to their story; their twelve-year-old sister reviews with flashcards
that include what came in earlier weeks.

---

## What got done before the milestones: the session

It came from comparing this roadmap with what families say outside the
repository, and it was not in any of the three milestones.

The platform knew what had been **prepared** and nothing about whether anyone had
**taught** it: the activity report used the date the guide was generated and
printed it as if it were the date of the lesson.

Now the child marks the week from their own link — the first thing that view
ever writes — the adult records what happened away from a screen, and the report
tells prepared weeks apart from taught ones, adds up hours and keeps a reading
list. Minutes are entered, not estimated: the guide carries its own estimates,
and adding them up would mean filling a document that has to hold up to scrutiny
with a guess.

The details, and what was dropped, are in
[`decisions/007`](decisions/007-what-actually-happened.md).

---

## And the second thing that slipped in: how the child is asked

The quiz was the only answer there was to "did it get through?", and it assumes
that understanding is shown by recognizing the correct option among three. A
large part of home education assesses the other way around: the child **tells
back what they have read**, in their own words, and that retelling is the
assessment.

Now it is a property of each child — quiz, narration or both — the length of the
session scales with age instead of being fixed at 45 minutes for everyone, and
the quiz key explains what each wrong option would suggest, which is the half
the adult actually marks with.

That last piece was the expensive one: asking the model for a richer key made it
move the key up into the child's part, and on the way it came out that the
option shuffle had been silently giving up for some time. It is told in
[`decisions/009`](decisions/009-how-the-child-is-asked.md), and the
conclusion applies to any format added later: **an abstention nobody sees is not
an abstention.**

---

## And the third: the plan follows the family

`/today` used to say "you have not approved these weeks yet", which is the
adult's to-do list with the name of a morning on it. Now it says what is being
worked on today, for which child and which week.

What had to be decided before writing anything: **there is no date on which a
week was supposed to be taught.** A week is due when the one before it has been
taught. There is no dated plan to fall behind on, so there is nothing that can
turn red — which is the number one reason a family abandons a planner. The
projected finish comes from the real pace and, with fewer than three weeks
taught, **it says it does not know** instead of drawing a line between two
points.

And the syllabus stops being a flat list: course → unit → week, with the declared
progression ("this one builds on 2 and 3"), which informs and does not block.

It is told in
[`decisions/010`](decisions/010-the-plan-follows-the-family.md), including why
the sequencer makes a single pass where document 16 asked for two.

---

## And learning together, at the same table

ADR 006 already shares material between siblings, but as two parallel subjects.
What a family does with history or science is sit everyone down together and
**change what it expects from each one**.

Now it is prepared in one action: a shared part whose length is set by the
youngest — if the oldest set it, the six-year-old stops listening a third of the
way in — and then one block per child with a **different kind of work**, not the
same work made harder. The children go into the model as letters and come out as
names, because two nine-year-old sisters cannot be told apart by age.

And it is recorded in one action: one session per child, not one per family.
Forty-five minutes with a sibling are forty-five minutes for each of them.

Along the way, **a session no longer requires a week**. It had required one since
phase 1, which contradicted its own comment: a museum, a walk and a book on the
sofa are not syllabus weeks, and they were being pinned to one. The report gives
them their own section.

It is told in
[`decisions/011`](decisions/011-everyone-at-the-same-table.md), including
what it really cost, which was not in the plan.

---

## And knowing how far the material you already have goes

96 videos loaded, thirteen weeks planned: almost everything there was went
unused, and nothing said so. Now the material is grouped by affinity — arithmetic
on the embeddings that already exist, not a model — and each group is proposed as
a subject with its name and its **closeness in plain view**, which is the number
that says whether it is a subject or a heap.

The recommendation is a **name to give the sequencer**: a subject shares the
whole notebook and `shortlist()` picks by affinity to the name, so proposing a
group is proposing its sources without moving or copying anything.

Of the other two items document 16 asked for — what gets studied at a given age,
and what material you are missing — **neither is done**, and that is not pending
work: both require the platform to decide what a child should learn. What is
said is what is left over. The reasoning is in
[`decisions/012`](decisions/012-what-your-material-can-become.md).

---

## The cross-cutting work, which is not a milestone but has to be done

- **Reindex with `bge-m3`.** **Done**: 1,547 chunks, all at 1024 dimensions, no
  mixing — which was the danger, because a cosine between two widths is not a
  worse search, it is a number that means nothing. The Spanish question about the
  pyramids now finds the right video, and the distance between languages drops
  from 0.24 to 0.05. **But it does not remove the query-translation step**, as
  this line used to say: that step did two jobs and only one was translating.
  Measured, the other — asking for the same idea phrased several ways — still
  finds five sources the question alone does not. And the similarity threshold
  was calibrated for `nomic`'s distribution: keeping it cut out good answers.
  ([decision 021](decisions/021-reindexing-and-the-step-that-was-not-redundant.md))
- **Canceling a task.** ~~Today it does not exist, and nobody pretends it does.~~
  **Done**, and without pretending: stopping is cooperative — a thread cannot be
  killed — so the step in progress finishes first, and the screen says so in
  those words. Measured: 81 seconds on generating a week. `POST /stop` and not
  `DELETE`, because it deletes nothing and, if the task is running, it does not
  stop it now: it asks. Testing it turned up a second problem: the provider's
  retry loop waited a minute **without reporting anything**, so there was nowhere
  for it to notice the stop, and anyone watching saw a silence identical to a
  hung task. Both are fixed by the same change.
  ([decision 019](decisions/019-stopping-without-pretending.md))
- **Material quality metrics.** **Done**, and not as a dashboard: it is the list
  of what has already gone wrong here — a guide that stopped citing, the key
  above the heading, a quiz that was never shuffled — so it does not happen
  silently again. Short and almost always empty, on purpose. The first time it
  ran, both failures were **in the measuring**: "0 ideas, 8 citations" in one
  guide and zero letters in three quizzes. Caught because the numbers were
  impossible.
  ([decision 020](decisions/020-measuring-what-already-went-wrong.md))

---

## What is still blocked, and not by code

None of these is an open hole; they are missing pieces, and they are not the kind
a programmer closes.

1. **Legal review of children's privacy.** It needs a specialized lawyer.
2. **Verifiable parental consent** (COPPA, GDPR). The method that counts as
   "verifiable" is set by the FTC and depends on that review. Building an "I
   consent" checkbox today would produce something that *looks like* compliance
   without being it, which is worse than not having one: it invites opening up
   the system in the belief that it is covered.
3. **Email verification and password reset.** They need a mail server, which
   brings an external service into a product whose premise is that the data does
   not leave your machine. It can be solved; it is a decision, not a technical
   obstacle.
4. **Encryption at rest**, if the database leaves the laptop.

**For personal use, none of them blocks anything.** They all block the day a
family other than yours uses this.

---

## And if at some point the decision is to scale

Document 08 already thought it through, and it still holds: Railway or a VPS
with Coolify to host it, and **Polar.sh** to take payments, because it handles
each country's VAT and saves months of tax compliance.

There is no need to decide it now. Trying to solve it earlier would be premature
work on something that can still change shape.

---

## Where we are

| Block | Status |
|---|---|
| Phases 1-5 of document 07 | closed |
| Platform phases A-E | closed |
| Same material for several children | done |
| Interface in English with i18n | done |
| The whole platform in English, material included | done |
| The session: what was actually taught | done |
| Narration, session length by age, and help with marking | done |
| The calendar that reschedules, and "this is on today" | done |
| Milestone 1 — universal ingestion | **closed**: video, PDF, Word, EPUB, Markdown, text, web, your own recordings and any synced folder ([ADR 025](decisions/025-the-folder-the-family-already-has.md)) |
| Milestone 2 — syllabi | done, except alignment to standards (which needs an external API and is not a priority for personal use) |
| Milestone 3 — the material studio | help with marking, syllabus map, sheet for the table, story read aloud, flashcards, debate and timeline done, and the hands-on activity — **milestone closed** |
| The context window | fixed; the Modelfile's `num_ctx` never made it past esperanto, and the model was running at 8k ([ADR 023](decisions/023-the-context-window-that-never-opened.md)) |
| Keeping itself running | folder watcher, a GPU that recovers on its own, the guide without citations now shows, and a `doctor.py` ([ADR 026](decisions/026-holding-up-on-its-own.md)) |
| Backup and full walkthrough | done: the backup is checked by restoring it, and the walkthrough went from recording to checking ([ADR 027](decisions/027-a-backup-someone-has-restored.md)) |
| Forgotten password, and what you see when something goes down | done ([ADR 028](decisions/028-getting-back-in-and-knowing-what-is-going-on.md)): a single-use link from the terminal, and failures translated into something you can act on |
| The full walkthrough, run | 15 screens, all alive, zero complaints from the browser ([ADR 029](decisions/029-the-walkthrough-does-not-ask-for-the-password.md)) |
| What is blocked on the lawyer | pending, and not code |

---

Back to the [index](00-index.md).
