# 17. The material studio — milestone 3

This is where NotebookLM beats us today, and it is worth saying that plainly.
Its Studio produces in one click: an audio overview, a video overview, a mind
map, a study guide, a briefing document, FAQ and reports. We produce a guide, a
story and — depending on the child — a quiz, a narration or both.

This milestone closes that distance — and takes the chance to do something they
cannot.

---

## What we already have and they do not

Before the list of gaps, it is worth keeping in view what is already there:

- **The story** is written *for a specific child*: their age, how they learn,
  what interests them. It is not a simplified summary, it is a different
  document.
- **The teaching guide** uses backward design — first the objective and how it
  will be checked, then the activities — and every idea carries its
  **reliability tag** and its citation to the minute.
- **Unsupported ideas are flagged.** No competitor warns you that something has
  been made up.

That is not "a study guide": it is teaching material with traceability. The
distance to close is one of **formats**, not of quality.

---

## 1. Audio — done, and what it really cost

A six-year-old does not read fluently. A product that says "for children of all
ages" and only offers text is leaving out part of its audience.

Document 09 counted it as cheap "because it reuses the TTS already chosen". That
is half true: **Open Notebook already ships multi-speaker podcast generation**,
but a TTS was never configured.

And with open models, there is no need to pay anyone:

| Model | What it is | Why it fits |
|---|---|---|
| **Kokoro** | 82M parameters, runs on CPU | The lightest; good enough to read a story |
| **Chatterbox** | MIT, 0.5B, 23-25 languages, clones a voice from ~5 s | The most complete, and genuinely multilingual |

**Sources:** [open-source TTS comparison 2026](https://www.tryspeakeasy.io/blog/open-source-text-to-speech-2026),
[podcastfy](https://github.com/souzatharsis/podcastfy).

Two formats, not one:

- **The story read aloud**, for the child who cannot read yet. One voice, a calm
  tone, and the text highlighted in step for whoever is learning to read.
- **The conversational overview** between two voices, for the adult preparing
  the lesson while driving. It is the format NotebookLM made popular, and it
  works.

Chatterbox's voice cloning opens up something Google cannot offer: **the story
read in the child's mother's voice**. With that person's explicit consent and
their voice never leaving the machine, which is exactly what being local makes
possible.

> **How it was done, with numbers that were measured rather than taken from a
> table.** Kokoro, as an optional extra (`uv sync --extra audio`) because it
> pulls in torch, which is almost a gigabyte. On this laptop: 28 s the first
> time — the model downloading — and after that **1.2 s of work per 8.7 s of
> speech**. A real story of 2,742 characters comes out in 28 s and lasts 2:50.
> The 16 GB model on the GPU is left alone.
>
> **MP3, also measured:** that story takes 8.2 MB as WAV, 3.8 as FLAC and **1.2
> as MP3**. It is not that OGG is worse; it is that `libsndfile 1.2.2`, as it is
> installed, **crashes with a segfault** when writing it — exit code 139, with no
> exception to catch.
>
> And the part that is not about sound: **audio is a child-facing surface.**
> Generated from the raw note, a quiz reads the answers out to the child in a
> pleasant voice. That is why the `for_the_child` guard moved from
> `server/app.py` to `tools/`: it does not belong to the page, it belongs to the
> child. Details in [`decisions/014`](decisions/014-read-aloud.md).
>
> What was **not** done: the conversational overview in two voices, and voice
> cloning. The second needs the consent of a real person and a decision about
> where that sample lives, which is a conversation and not a function.

## 2. Syllabus map — done

A diagram of what a unit covers. It is the best answer to "what are we going to
see in these six weeks?".

It is generated from the syllabus, not from the sources: the structure already
exists in `curriculum_week`, so it is more a drawing problem than a model
problem. Mermaid or SVG, and it can be printed.

> **How it was done.** SVG generated on the server, and **without calling
> anything**: no model, no embeddings, no network. Everything it draws has been
> in the database since phase 4 — units with their idea, the declared
> progression, what is approved — and it had never been shown together. Not
> touching a model is not an optimization: it cannot invent anything, because it
> has nowhere to get it from.
>
> SVG and not Mermaid for three reasons, in order of weight: the frontend
> receives nothing it has to interpret (ADR 002), and a Mermaid string would need
> a renderer, which is a parser; it prints; and it adds no dependencies. It
> arrives as an `<img>` and is not injected into the page, which is the same
> door.
>
> The only delicate part of a file that draws: text has to stay text. Every word
> was written by a model into a field, and a `<` that survives stops being an
> objective and becomes markup, without anything failing. Details in
> [`decisions/013`](decisions/013-the-shape-of-the-course.md).
>
> What this is **not** is a *concept* map, with the terms and their
> relationships: that does need a model, and something that checks what it
> returns.

## 3. Flashcards — done

Question and answer, **cumulative**: week 7's include week 3's, which is how
spaced review works. Printable, because many families work on paper.

> **How it was done, and the two things that were decided the other way around
> from here.**
>
> **They are not generated from the guide: they are derived from the quiz.** The
> quiz is already question and answer, and since phase 3 its key carries the
> text of the correct option. Generating new flashcards would put unverified
> claims in a child's hands; deriving them inherits the shuffle, the guard on the
> answers and the marking notes. Cheaper too, but that is not the reason.
>
> **The spacing is not spaced repetition.** The real thing schedules according
> to whether the child got it right, and this platform does not know that: it
> records that a week was taught, never how it went. The cards come back after
> one, two, four and eight weeks, calculated from the week number alone — and
> only for the weeks **that were taught**. The claim is small and true: the card
> is there because time passed.
>
> A child with narration has no quiz, so has no flashcards. Said here instead of
> being discovered with an empty deck. Details in
> [`decisions/015`](decisions/015-flashcards-come-back-because-time-passed.md).

## 4. A printable session script — done

The teaching guide already has it inside. What is missing is the version you
take to the table: one sheet with the objective, the timings, the questions and
the material. No screen.

> **How it was done.** It is not a new document; it is the same one without the
> part that makes it a document: out go the key ideas with their tag and their
> citation, which are the reason the guide is reliable and exactly what you do
> not want in your hand while a nine-year-old waits.
>
> It calls nothing. What it does do is **read a model's prose**, which is the
> fragile move in this project, so sections are looked up **by name and never by
> number** — a saved guide numbers section 4 twice — and a section that cannot be
> found **gets reported**, not left blank: a gap the reader does not see is a gap
> they discover at the table.

## 5. More formats for the child

The story works for the little ones. Other ages and subjects need other formats:

- **Experiment or hands-on activity** — with things from around the house.
  **Done.**

> **How it was done, and why the guard has a different shape.** It is the only
> format where anchoring is no use: "use a candle" is not wrong about the
> material, it is wrong about a kitchen with a child in it. So the guard is a
> **list of what is allowed, not of what is forbidden** — 91 boring things —
> because "avoid anything dangerous" is a negative, and there is always one more
> dangerous thing nobody listed. Plus a second net over the whole text, because
> "put the mug in the microwave" asks for nothing outside the list.
>
> The rejection is **total**, not a trim: trimming would leave step four saying
> "now heat it up". Three attempts and it stops; no activity is a valid result.
> Checked by shrinking the list to six things: three attempts, three rejections,
> nothing saved. Details in
> [`decisions/018`](decisions/018-the-list-of-what-is-allowed.md).
- **Timeline** — for history. **Done.**

> **How it was done.** It is the only format where the interesting failure is
> not vagueness but **the wrong precision**: a misplaced date reads just like a
> correct one, and this gets printed. So **the model phrases and does not date**
> — every date has to appear literally in the source it came from, and the model
> is only shown the transcript chunks that contain a date, so it cannot write
> about an undated passage, because it never sees one. What gets dropped is
> counted, and the number is printed.
>
> No scale, on purpose: on an axis that fits four thousand years, everything
> ancient lands on the same pixel, so the jump is spelled out in words. And the
> page makes clear what it vouches for: the date is verified, the wording is the
> source's, typos included — this one calls Khufu "Curfew". Details in
> [`decisions/017`](decisions/017-the-model-phrases-but-does-not-date.md).
- **Debate** — two positions on something disputed, which is where the
  reference channel's material gives plenty to work with. **Done.**

> **How the debate was done, and what was decided the other way around.** The
> topic **is not chosen by a model**: it comes from the `[DISPUTED: reason]` tags
> the anchoring already wrote when comparing each idea with the source — 43
> across the twelve guides in this installation. A model asked for a controversy
> always finds one, and a manufactured argument in a child's material teaches
> that something settled is still open.
>
> **Which of them deserves a debate is not decided by a pattern either.** There
> was a filter on the length of the reason; it was measured against the real
> guides, and it threw out "construction theory" while keeping "interpretation
> by the speaker". There is no textual signal for that difference, so the choice
> is the adult's.
>
> And the model **can refuse**: if, on reading the source, the material does not
> leave the question open, it answers `NOT REALLY DISPUTED`, and that answer is
> saved and shown. It happened on the first real attempt. Details in
> [`decisions/016`](decisions/016-the-debate-is-not-made-up.md).
- **Unit project** — something handed in at the end of the six weeks.

Each one is a new transformation in `e-schooling/prompts/`, versioned and
installable, so the marginal cost of adding formats is already low.

## 6. Marking the quiz, with judgment — done

Not auto-marking it, which would change the pedagogy, but **helping the adult
mark it**. The quiz key now carries, for each wrong option, a line saying what
choosing it would suggest: which part was misread, which two things got swapped,
which name went unnoticed.

It cost more than the three lines of prompt it looked like, and in a way worth
remembering before adding the next format: asking the model for a richer key
made it move the key up into the child's part, and the cut at the heading did
not reach that far. The whole story is in
[decision 009](decisions/009-how-the-child-is-asked.md).

---

## The decision that governs this milestone

Everything above can be done locally. With cloud models it would come out better
and sooner: Gemini and ElevenLabs produce more natural audio, and a large model
writes better stories.

The rule, already decided: **local by default, cloud optional and per service**.
Each integration is switched on separately, saying what leaves and where it
goes, and the minor's profile never travels. The details are in document 18.

And there is a line that is not crossed: **the child's name does not leave the
machine**, not even with the cloud switched on. It is already implemented that
way in `profile_block()`.

---

## What is not done

- **Video overview.** It is expensive to generate and of little use compared
  with audio for this audience.
- **Auto-marking and grading.** Document 01 rules it out.
- **A chat for the child.** The child's surface has no text input, on purpose:
  everything the child sees has passed through the adult's approval, and a chat
  would open a door that principle keeps shut.

## Success criterion

> A six-year-old who cannot read yet opens their link, presses play, and listens
> to this week's story in the voice their family chose. Their twelve-year-old
> sister looks at the unit's mind map and reviews with flashcards that include
> what came in earlier weeks.

---

Next: [18. Models, MCP and tools](18-models-mcp-and-tools.md).
