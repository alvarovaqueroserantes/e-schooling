# 10. The platform today

Documents 01-09 describe what was going to be built. This one describes what was
built, which is not quite the same thing.

If you are coming from the design documents, the biggest difference is this:
they were a plan for a layer of tools on top of Open Notebook, and what exists is
a product with an identity of its own that uses Open Notebook inside without it
showing from the outside.

---

## What it is, in one sentence

You choose the videos, books and documents you want your children to learn
from, and out comes a week-by-week course: guides for you, stories and exercises
for them, and the source of every claim with the exact minute it is said.

## The three surfaces

| | Where | Who gets in |
|---|---|---|
| **The product** | `localhost:3001` | the family, with their account |
| **The child view** | `localhost:5056/learn/<token>` | the child, with a link, no account |
| **The technical panel** | `localhost:3000` | whoever administers it: models, credentials, debugging |

The technical panel is the frontend inherited from Open Notebook. Nothing in the
product links to it, and the family never sees it.

---

## A family's journey

This is the complete circuit, and all of it works from the browser. It was run
end to end before being called done.

### 1. Create a subject

Two decisions: for which child, and how many weeks. The subject can **share the
material** of another one —the same channel for two siblings— without
downloading anything twice.

Above the name box is what the material already loaded **could become**:
grouped by affinity, each group with its proposed name, how many materials it
holds and how closely they go together. A button puts the name in the box. That
is where it makes sense: choosing one of those names is choosing exactly that
group, because the sequencer later picks by affinity to the name.

### 2. Add material

Two paths, and both from the product.

**Videos.** You paste YouTube addresses, one per line. The transcripts are
downloaded **keeping the timestamps**, which is what later makes it possible to
cite the minute.

It takes about 27 seconds per video, on purpose: requesting them in a burst makes
YouTube block the IP for hours. The screen gives the estimated time before it
starts.

**Documents.** You drag in the PDFs. They are read page by page and each page is
marked with its own number, which is the video's minute under another name:
`[12:34]` and `[p. 47]`. The file is kept, so the citation to page 47 **opens the
document right there**.

> **Today's limitation:** for documents, PDF is what gets in. Word, EPUB and web
> pages are loaded through the technical panel, not from the product: each format
> needs its own reader and its own idea of what a position is. The rest is
> milestone 1 of document 15.

### 3. Propose the syllabus

The sequencer spreads the sources across **units and weeks** —four to six weeks
per unit, each with its central idea— with one objective per week written in
observable verbs and the progression **declared**: each week says which weeks it
builds on. It takes a few minutes.

**And it stops there.** It generates nothing more until someone approves.

### 4. Review and approve

Week by week. Approving asks for explicit confirmation, because in practice it is
irreversible: once a week is approved, its material is generated and the child
sees it. Unapproving it later does not erase what the child has already read.

### 5. Prepare the material

Two or three documents per week, depending on the child:

- **Teaching guide** — for the adult. Objective, assessment, key ideas with their
  reliability tag and their citation to the minute or the page, the session
  sequence, vocabulary, open questions and warnings. The session lasts what suits
  that age —20 minutes up to age 8, 30 up to 11, 45 after that— and the number is
  written in the profile; the model does not infer it.
- **Story** — for the child, in their language and at their level. This one they
  always get.
- **And how the child is questioned afterwards**, which is a property of the child
  and not a platform setting:
  - **Quiz** — questions to check what was understood, not to grade. The answer
    key explains, for each wrong option, what choosing it would suggest.
  - **Narration** — the child tells, in their own words, what they have
    understood, without anyone coaxing it out of them, and that account *is* the
    assessment. It is the Charlotte Mason method, widespread in home education.
  - **Both**, if the family wants.

### 6. The child opens their link

They see an index of their weeks and go into the one that is due. Only the ones
that are **approved and have material**. They do not see the adult's guide, nor
the verification apparatus, nor the quiz answers, nor —if narration is their
method— the list of what the adult listens for, which would be the answer itself
printed above the question.

And they mark the week done, which is the only thing that view writes.

---

## The other screens

**Ask.** A question about the material, and an answer where every claim carries
its source as a superscript, with the literal passage and the minute underneath,
clickable. If the material does not answer it, it says so instead of improvising.

**Records.** The report of what was taught —what, when, from which source and
towards which objective— as a download. Several US states require it to be
submitted, and it is built entirely from data that already exists.

**For the table.** Each week comes out as a printable sheet —objective, timings,
words and questions, without the verification apparatus— and as a deck of
flashcards that also brings back the ones from one, two, four and eight weeks
earlier. The cards come back because time has passed, not because anything
measures what the child remembers.

**Read aloud.** The story, for a child who cannot read yet or reads with effort.
It is generated on the CPU in under a minute and appears as a play button on the
child's page. It goes through the same guard as the page: a quiz does not read
the answers out to them.

**The syllabus map.** The whole syllabus on one page: the units with their idea,
the weeks with their objective, which are approved and which are not, and what
builds on what. It prints. Nothing generates it: it is what already exists,
drawn.

**Together.** A session with several children around the same material, when
their subjects share it. A shared part whose length is set by the youngest, and
then a block per child with a different kind of work — the nine-year-old writes
three sentences, the fourteen-year-old defends a thesis. It is recorded in one
action: one session per child, because forty-five minutes with a sibling is
forty-five for each of them, not ninety for the household.

**Today.** What is worked on today in each subject of each child, and the first
week nobody has taught yet. Each subject carries the days it is worked on and the
family carries its breaks; at Christmas the screen says “Christmas” instead of
going blank.

And a projection: at this pace, you finish around here. It comes from the
**real** pace —what has been taught, measured up to today— and with fewer than
three weeks taught it says it does not know yet, instead of drawing a line
between two points.

---

## What really exists right now

Figures counted against the database and the code, not from memory:

| | |
|---|---|
| Sources loaded | 117 in 3 notebooks |
| Subjects | 4, for 3 children |
| Syllabus weeks | 13 |
| Notes generated | 44, after cleaning up the orphans |
| Citations anchored to their position | 95, to the minute or the page |
| Ideas marked as unsupported | 0 |
| Sessions recorded | 6 |
| Our own code | ~2,650 lines of service, ~3,300 of tools, ~3,800 of frontend |
| Our own tests | 89, in 0.2 seconds |
| BFF endpoints | 27 |

---

## What it does NOT do

Stated in as much detail as what it does do, because it is half of the useful
information.

- **For documents, it only ingests PDF.** Word, EPUB, audio and web pages still
  come in only through the technical panel. The rest of milestone 1.
- **It does not align to curriculum standards.** The syllabus comes from the
  sources and the child's profile, not from Common Core or the LOMLOE.
  Milestone 2.
- **It does not generate the two-voice audio overview or a concept map.** The
  story is read aloud, and there are flashcards and a syllabus map; the
  conversation between two voices and a map of the terms and how they relate
  are the part of milestone 3 still open.
- **It does not stop a task instantly.** It does stop it: there is a button, and
  it stops. But a thread cannot be killed, so the step in progress finishes first
  — one or two minutes if it is calling the model — and the screen says so in
  those words instead of pretending. What was already done is kept.
- **It does not reset a password by email**, nor does it verify the email address
  at sign-up. Today the password is changed from the terminal with
  `tools/account.py`.
- **It does not give grades.** The exercises are for checking, not for grading.
  That also rules out the high school transcript with a grade point average,
  which is what families ask for when they reach that stage: it would be a
  change of values.
- **It does not grade the narration.** The adult listens; scoring a spoken
  account would be the product's first grade coming in through the back door.
- **It does not estimate time.** It records the hours someone enters and says how
  many sessions were left without any, instead of inferring them from the guide.
- **It does not generate a story or a quiz for a family lesson.** The session is
  shared; the assessment belongs to each child, which is what phase 3 decided.
- **It does not tell you that you are behind**, and it cannot: it stores no date
  by which a week should be taught. A week is due when the previous one has been
  taught. That is the number one reason a family abandons a planner, and it is
  decided on purpose ([decision 010](decisions/010-the-plan-follows-the-family.md)).
- **It does not align the syllabus to a state's standards.** That still belongs
  to milestone 2, optional and after the fact. It needs an external API, in a
  product whose premise is that the data does not leave your machine.
- **It does not have verifiable adult consent**, which COPPA and the GDPR require
  as soon as there is data about other families' minors. That is what blocks
  opening this up beyond the home — see `data-retention-policy.md`.

## What has to be accepted

- **It runs locally, on a laptop.** The large model shares the GPU with the
  embeddings model and falls back to the CPU now and then; there is a command to
  restore it (`dev-stack.sh gpu`), and why it happens is documented.
- **The task queue lives in the service's process.** If the service restarts,
  whatever was running dies; at startup it is marked as failed instead of
  spinning forever.
- **None of this has support from anyone.** Open Notebook's upstream moves
  almost daily, and the maintenance is our own.

---

Continues in [11. How it is built](11-how-it-is-built.md).
