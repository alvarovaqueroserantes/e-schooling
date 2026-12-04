# eSchooling

A curriculum layer for homeschooling, built **on top of** a fork of Open
Notebook. Everything that belongs to this project lives in this folder; the
inherited core —ingestion, chat, search and the Transformations engine— is not
touched, so that improvements from the original project keep arriving with a
merge.

## What is here

| | |
|---|---|
| `00-index.md` … `09-*.md` | Product design: vision, architecture, pedagogical model, roadmap. Meant to be read in order. |
| `tools/` | Our own scripts. The application does not import them: they talk to the API over HTTP. |
| `server/` | Our own service (5056): the dashboard's API and the child view. Kept apart from the core on purpose. |
| `decisions/` | Records of structural decisions. |
| `data-retention-policy.md` | What data exists, how long it is kept and what is missing before this is opened to third parties. |
| `schema/` | Our own tables (`guardian`, `student_profile`, `curriculum_unit`, `curriculum_week`, `family_account`, `eschooling_task`), separate from the upstream migrations. |
| `prompts/` | The prompts of our own transformations, versioned. They are installed with `tools/transformations.py`. |
| `deliverables/` | Executive documents to send outside, **with their source next to them**: the diagrams as SVG and the document in `platform-overview.js`. `generate.sh` rebuilds both. The screenshots are taken by `tools/screenshots.py`, not by hand. |
| `datasets/` | The 96 URLs of the reference channel. |
| `examples/` | Real outputs, to judge the quality without regenerating them. |

And outside this folder: **`plataforma/`** is the product the family uses
(Next.js, port 3001), and **`tests/eschooling/`** holds the tests for the guards.

## Bringing up the environment

Docker is not used: Docker Desktop does not work on this machine, and in any case
it only wrapped the database. SurrealDB runs as a native binary.

```bash
./e-schooling/tools/dev-stack.sh start     # status | stop | restart | logs <service>
```

Requirements: SurrealDB **v2** at `~/.local/bin/surreal` (Homebrew's v3 does not
work — the project pins v2), Ollama with the models, and a `.env` with
`OPEN_NOTEBOOK_ENCRYPTION_KEY`, `OLLAMA_API_BASE` and `OPEN_NOTEBOOK_PASSWORD`.

> **Setting it up on a new machine?** [20 — Moving to another
> machine](20-moving-to-another-machine.md) says what travels in a clone and what does
> not, in what order things are installed, and how to restore the data. The
> tests pass in a clean clone with no `.env`, no database and no Ollama; the rest
> does not.

That last variable **is mandatory, and startup refuses to proceed without it**:
without a password, the inherited middleware disables authentication entirely,
and anyone who can reach port 5055 can read and delete everything. Generate it;
do not make one up: `python3 -c "import secrets; print(secrets.token_urlsafe(24))"`.

Getting into the product takes an account, and it is created from the terminal
because password reset by email does not exist yet:

```bash
uv run python e-schooling/tools/account.py --email you@example.com --create
uv run python e-schooling/tools/transformations.py   # installs our own prompts
```

| | Port | What it is |
|---|---|---|
| Product | **3001** | what the family uses |
| eSchooling BFF | 5056 | identity, our own vocabulary and the child view |
| Open Notebook API | 5055 | inherited; **never exposed to the browser** |
| Technical panel | 3000 | the inherited frontend: models, credentials, debugging |
| SurrealDB | 8000 | the database |

The models are local, so **no API key is needed**:

| Role | Model |
|---|---|
| Chat, tools, long context | `llama3.1:8b` |
| Teaching guide, sequencer, story and quiz | `gemma4:26b-a4b-it-qat`, the free tier ([document 25](25-model-tiers.md)); set it up with `tools/provider.py --tier free`. Until 14 September 2026, `gpt-oss-eschooling` (see `models/`) |
| Open Notebook embeddings | `nomic-embed-text` |
| Citation anchoring | `bge-m3` (multilingual) |

## The tools

**`ingest_youtube.py`** — Loads videos keeping their timestamps. Open Notebook's
pipeline discards them (content-core extracts them, but the `Source` model has
nowhere to store them), and without them the minute cannot be cited. This loader
inserts them into the text before handing it over.

*Known limitation:* YouTube cuts off an IP after 10-12 videos, and spacing out the
requests does not help, because the quota is a total, not a rate. For large
loads, use the next tool.

**`ingest_whisper.py`** — Downloads the audio and transcribes it locally with
mlx-whisper on the GPU. No YouTube limits, and it gives better text than YouTube's
subtitles: correct punctuation and no filler words. It also covers the videos
without subtitles, which document 04 left pending.

**`what_went_wrong.py`** — Translates a failure into something a family can act
on. Faced with a refused connection, it does not guess which service went down:
it knocks on all four doors and says which one does not open — a urllib
`URLError` carries the URL nowhere, so there is nothing to deduce. Whatever it
does not recognize comes out as it is: a friendly, wrong message is worse than a
technical, true one.

**`backup.py`** — The backup, and the only proof that it works: restoring it.
`--check` imports the dump into a separate namespace, counts eleven tables and
compares them with the live database —31.6 MB, 28 seconds— and it does so in the
same command as the backup, because leaving it for later means leaving it undone.
Files are backed up incrementally; the encryption key is not stored, only its
fingerprint, so it can warn when the current key is a different one. Restoring on
top of existing data is refused.

**`doctor.py`** — Asks whether this installation has what it needs: the four
services, the variables, the migrations, the transformations, the models, the
context window, the GPU split, the index and the audio tools. No answer comes
from a configuration file: they come from the service, the model or the disk,
because a file saying something is fine is exactly what failed with `num_ctx`.
Each failure comes with the command that fixes it.

**`gpu.py`** — Checks that the large model is on the GPU before generating, and
restarts Ollama if it is not. Measured: unloading and reloading the model does
**not** fix it —the split stays stuck in the process— but restarting does, and it
costs 13 seconds against a guide that would take eight times longer.

**`ingest_folder.py`** — Reads a folder of material: the one Drive, Dropbox or
iCloud keeps in sync, or any other. Running it again is the normal way to use it,
and it is cheap —it recognizes by content what it has already read, even if you
have renamed and moved it. What it does **not** do is download files that live
only in the cloud: it counts them and leaves them alone, because reading them is
what makes the sync client download them. In a real OneDrive folder on this
machine, that was 35 files out of 37.

**`transcribe.py`** — Turns a recording the family uploads —a class, an
audiobook, a podcast— into text that still knows which minute it comes from. It
runs locally: nothing leaves the machine. It cuts the audio into ten-minute pieces
first, because mlx_whisper writes nothing until it finishes, and an audiobook
would mean twenty minutes of silence that, on top of that, could not be canceled.

**`repetition.py`** — Cuts Whisper's repetition loops before a transcript becomes
a source: a phrase of up to twelve words said back to back four times (ten, for
one or two words) keeps two copies and loses the rest. Every ingestion path runs
it on the segments, so what stays keeps its seconds. Measured before it existed:
48 of 117 sources had a loop, and roughly a fifth of all source text was loop.

**`clean_transcripts.py`** — The same cut for the transcripts stored before that.
A dry run by default; `--apply` needs a checked backup from the last day, rewrites
each source's search chunks (embedded again the way `reindex.py` does) before
its text, and finds nothing the second time.

**`anchor_citations.py`** — Anchors each idea in a teaching guide to the passage
that supports it. It was born from a failure: asking the model to cite does not
work. Across four versions of the prompt, it systematically cited the next
timestamp marker instead of the previous one, and with the guide in Spanish and
the source in English it went as far as translating the quotes and presenting
them as verbatim — sentences that did not exist.

Here the model no longer cites. It writes the ideas, and this step searches by
meaning for the block that best supports each one and adds its minute and the
original text. The citation is exact by construction. And if no passage is
similar enough, the idea is marked as unsupported: **fabrication detection for
free**.

### The transcript is not sent whole

With long inputs, the model stops following the structure it is asked for.
Measured on the most problematic source in the channel: with 28,498 characters it
returned **zero** tags, with 14,000 it returned six, and with 8,000, ten. It is
not that the context overflows —it is 16,384 tokens, with room to spare— it is
that attention to the instructions gets diluted as the input grows.

That is why `relevant_excerpt()` applies the same pattern as the sequencer:
retrieve before generating. It selects the passages related to the week's
objective, in chronological order and with their timestamps intact. The anchoring
afterwards still uses the full transcript, so the citations lose no precision.
And along the way it focuses the guide on what that week is after.

The 20,000-character budget comes from auditing the channel: sources of 16,600
to 22,500 characters gave between 6 and 9 anchored ideas, and the only one that
failed was the 28,498 one. Cutting lower would spoil guides that already worked.

**`calibrate_threshold.py`** — Dumps the ideas from the guides already generated,
with their similarity and the passage they were anchored to, so they can be
reviewed by hand and the threshold chosen with data.

**`context_window.py`** — Puts the context window where the model actually
receives it, and checks it by asking the model. The Modelfile's
`PARAMETER num_ctx` never gets through: esperanto sends its own `num_ctx` on every
request, and an option beats a PARAMETER, so the model was running at 8,192
tokens while this README said 16k. With that window, a long source gets truncated
at the front —where the instructions are— and the guide comes back without a
single citation. `--check` exits with code 1 if the window is not the one asked
for.

**`migrate.py`** — Applies the tables in `schema/`. It keeps its own version
table, separate from Open Notebook's: there, the migrations are listed by hand
and the version is an integer counter, so adding ours would cause merge conflicts
and, if the numbers ever coincided, the database would believe it was migrated
when it was not.

**`account.py`** — Creates the family's account, changes its password and, with
`--reset`, issues a single-use link to set the password from the browser. There is
no email, and none is needed: this is self-hosted, and running something on your
own computer proves it is you better than receiving a message in an inbox that
could be open in three other places.

**`domain.py`** — Creates and lists adults, children and units. Until the family
dashboard exists (Phase 5), it is the only way to manage them.

**`generate_guide.py`** — Generates a guide adapted to a specific child. The
profile does not fit in the Transformation's prompt, which is fixed, shared text:
it would take one copy per child. It goes in the input text, ahead of the
transcript, and `POST /api/transformations/execute` processes it with the
project's own model provisioning. Then it anchors the citations and saves the
result as a note.

**The child's name is never sent to the model.** Document 05 calls for minimizing
the data about the minor that reaches an AI provider, and adapting a guide takes
the age and the description, not the name.

**`sequence_curriculum.py`** — The sequencer: spreads a unit's sources across
weeks. It is the piece with the most uncertainty in the project.

The scale problem drives the design. The 96 transcripts add up to about
**473,000 tokens** and the model has **8,192**: they do not come anywhere near
fitting. So it first **retrieves** —which sources talk about this subject, by
meaning— and only then **sequences** over those, with a short descriptor of each.
That scales to any catalog.

The plan is saved in structured form in `curriculum_week`, and also as a readable
note: the table for the machine, the note for the person. And it stops there.

**`server/app.py`** — Our own service (port 5056), today the product's BFF: the
family's identity, our own vocabulary, resolved citations, the task queue and the
child view. It lives separately because Open Notebook's routers are registered by
hand in `api/main.py`, and because the child's material must not be served by
the adult's administration application.

The child is served their story and their quiz, not the guide. If a week does not
have material of its own yet, it falls back to the filtered guide —with the
assessment, the session script, the warnings and the verification apparatus
removed— as a last resort.

**`portfolio.py`** — A report of what was taught: what, when, from which source
and towards which objective. Document 09 points to it as what adds the most value
for the least effort, and it is right: **the data already exists**, every week
stores its objective, its source and its date. Keeping the record stops being a
separate task. It matters because it is mandatory in several states, and families
agree it is the most hated chore.

**`generate_child_material.py`** — Generates the story and the quiz for each
approved week. It came from looking at the child view on screen: the child was
reading *"Assessment: by the end of the session the student will be able to…"*
and `[VERIFICABLE]` tags. Filtering a document written for an adult is not the
same as writing one for a child, and document 02 already anticipated these two
artifacts of their own.

Here **no citations are anchored**, unlike in the guide: a story with `[12:04]`
every two sentences stops being a story. Traceability lives in the adult's guide,
since the adult is the one who decides whether the material is good enough.

The quiz options **are shuffled in code**, not in the prompt. Even with an
explicit instruction to vary the position of the correct answer, the model kept
putting it at “a” three times out of four; a child picks up that pattern before
the content.

It took five attempts, and they are worth not repeating:

- Strengthening the prompt did not help.
- Shuffling naively **corrupted the quizzes**: the model uses four different
  answer-key formats (`a) text`, `**b – text**`, `**b** – text`, and letters in
  either case) and, when one of them was not read, the options were reordered,
  leaving the letter pointing at something else.
- Identifying the correct answer by its text fails, because in the answer key the
  model paraphrases it instead of repeating it. The letter the model itself
  declares is what gets used.
- Pure randomness is not enough either: it can land three in a row on the same
  letter. The distribution of positions is balanced, and only their order is
  randomized.
- And the **options** come in as many formats as the answer keys: `a) text`,
  `A) text`, `**a**) text`, `   A. text` with indentation. Each fix uncovered
  another variant.

And two guards, which are what really matters: **if the answer key cannot be
read, nothing is shuffled**, and a question whose correct answer cannot be
identified is left intact. A transformation that cannot verify its result must
abstain, not carry on. The bold is also stripped from the options: in one quiz
the model highlighted precisely the correct one.

**`generate_week_guides.py`** — Generates the guide for each **approved** week. A
week that is not approved is skipped; nothing is generated "just in case". It is
the gate from document 03: the AI proposes, the adult decides, and nothing reaches
the child without the adult having seen it. It is resumable: what has already
been generated is not redone unless asked.

### What the calibration said

Thirty-nine ideas from 7 videos were labeled by hand. Two conclusions, one
expected and one not:

- **The embeddings model mattered more than the threshold.** `nomic-embed-text`
  is an English model, and we were asking it to match ideas in Spanish with
  transcripts in English. With `bge-m3`, which is multilingual, the hits clearly
  go up (an idea about Ra went from 0.55 to 0.78) and anchors appear that the
  other model missed. It is the default model now; it can be changed with
  `ESCHOOLING_EMBED_MODEL`.
- **No threshold separates them cleanly.** Hits score 0.61-0.78 and misses
  0.57-0.72: they overlap. Any useful cutoff lets misses through or throws hits
  away. That is why the threshold stayed low (0.50), discarding only the
  indefensible, and **the similarity is shown next to each citation instead of
  deciding for the adult**. Faking a binary verdict would attribute to the machine
  a certainty the data does not back — and it contradicts the division of roles in
  document 03.

Note: the anchoring's embeddings model is independent of the one Open Notebook
uses to search and chat, which is still `nomic-embed-text`. They serve different
purposes and do not need to match.

## Status

- **Phase 1 — closed.** Fork running, 96 videos loaded with timestamps, chat with
  citations verified.
- **Phase 2 — closed.** The "Teaching guide" Transformation generates by backward
  design and the citations are anchored by code, with the threshold calibrated on
  39 ideas labeled by hand. On a real video it produces eight ideas, all eight
  anchored to their passage and their minute, none unsupported.
- **Phase 3 — closed.** `Guardian`, `StudentProfile` and `CurriculumUnit` exist,
  and the teaching guide is now parameterized by profile instead of carrying a
  fixed age written into the prompt. Demonstrated on the same source with two
  children: it asks the 9-year-old to *"explain the origin stories of the gods"*
  and retell them in their own words; the 14-year-old, to *"explain how the myths
  reflect the evolution of social and political structures"*. It is the
  per-sibling differentiation from document 09, working.

  The level is modeled as **age plus a free-text description**, not as a school
  grade: many families homeschool to get out of that framework, and the nuance
  that really changes a guide ("reads well but gets lost with abstract ideas")
  does not fit in a closed label. `language` lives in the profile, not in the
  global configuration, because a family may teach one child in Spanish and
  another in English.
- **Phase 4 — closed.** The sequencer produces an 8-week syllabus from the
  channel, with all 8 sources correctly matched to their objective, observable
  verbs and a real progression: it starts with concrete characters, moves on to
  explaining and comparing, and ends up reasoning about evidence. The profile
  genuinely makes a difference — for the 9-year-old who likes animals, week 1 asks
  them to *"identify the characters of the Gilgamesh myth and the animals that
  represent their strength"*.

  After that, each approved week generates its teaching guide with the citations
  anchored. The plan takes about 9 minutes, and each guide between 80 and 100
  seconds.

  No alignment to curriculum standards: the syllabus comes from the sources and
  the profile. That is consistent with document 01 —the adult decides what gets
  taught— and it can be added later without redoing anything.
- **Phase 5 — closed.** The child view and real per-family authentication.

  The approach was rethought before building, with data from the upstream in
  hand ([decision 001](decisions/001-where-the-family-interface-lives.md)). The child view
  lives outside the adult's Next.js app, and not for merge convenience but for
  security: that application gives access to sources, models, settings and API
  keys, and hiding a menu entry protects nothing, because the routes are still
  there.

  The child gets in through a link with a long, random token, and sees only the
  approved weeks that have material. **That is not authentication**: it is a
  secret in the URL, revocable per child. The real authentication is the
  family's, and that one does exist.

## Our own product

The five phases of the [platform plan](decisions/002-the-bff-and-the-vocabulary.md),
all closed. Before them, this was a layer of scripts: it worked, but using it
took a terminal.

- **A — identity and access.** A landing page, a per-family session with an
  `httpOnly` cookie, and server-side sessions (the token's hash is stored, so they
  can be revoked).
- **B — the BFF and the reading screens.** The 5056 service grows: it translates
  the vocabulary, resolves citations into links with their exact second, and
  splits the text into typed blocks so the browser does not interpret Markdown
  written by a model.
- **C — the actions.** The whole circuit from the browser: paste some addresses,
  sequence, approve and prepare. With a task queue of its own, because the
  inherited job system always returns `[]`
  ([decision 003](decisions/003-the-task-queue.md)).
- **D — ask.** Answers about the material with the minute of each claim. It does
  not use the inherited `ask`, for three measured reasons
  ([decision 004](decisions/004-why-asking-does-not-use-the-legacy-ask.md)).
- **E — closing up security.** Real isolation between families, verified with
  two accounts; the inherited API is no longer open; and deleting a child takes
  one action ([decision 005](decisions/005-isolation-between-families.md)).

And after that, **the same material for several children** without duplicating
it ([decision 006](decisions/006-same-material-for-several-children.md)): two siblings
share the channel and each one has their own syllabus. On the same 96 sources,
week 1 asks the 9-year-old to describe Gilgamesh and the 14-year-old to compare
the Aeneid with the Odyssey.

## The guards, and their tests

The rule that repeats throughout the project:

> A model's output has no stable format. A transformation that cannot verify its
> result abstains; it does not carry on.

It is implemented in four places —the citation anchoring, the quiz shuffling, the
block splitter and the citations in “Ask”— and each one is there because
something broke **silently** before it existed. That is why the tests in
`tests/eschooling/` are exactly those guards, and nothing else:

```bash
uv run pytest tests/eschooling/    # ours, in milliseconds
uv run pytest tests/               # those plus the upstream ones
```

They were verified by disabling each guard on purpose and watching the
corresponding test fail. A test that passes with the code broken is worth nothing.

## The complete flow, end to end

From the browser, at http://localhost:3001, it is the normal journey: create the
subject, paste the addresses, propose the syllabus, approve and prepare. The tools
still do the same job from the terminal, and they are what the service uses under
the hood:

```bash
# 1. Who teaches, and whom
domain.py adult add --name "..."
domain.py student add --adult guardian:x --name "..." --age 9 --description "..."
domain.py unit add --notebook notebook:x --student student_profile:y \
    --subject "Historia antigua" --weeks 8

# 2. The syllabus. It stops here, on purpose.
sequence_curriculum.py --unit curriculum_unit:z

# 3. You review it and approve whatever convinces you
sequence_curriculum.py --unit curriculum_unit:z --approve 1,2,3

# 4. Only then is material generated
generate_week_guides.py --unit curriculum_unit:z
```

## The GPU ceiling: solved

`gpt-oss:20b` was running 73% on the CPU because macOS was not giving it enough
GPU memory. The fix took **two** steps, and one on its own is not enough:

```bash
sudo sysctl iogpu.wired_limit_mb=20480          # 20 GB out of 24
launchctl kickstart -k "gui/$(id -u)/com.ollama.ollama"
```

Restarting Ollama is essential: it works out its GPU budget at startup, so
without the restart the setting does not take effect. Careful: the `sysctl` is
lost when the Mac restarts.

**And it has to be watched.** Ollama restarts on its own now and then, and when it
does, it recalculates the budget from the free memory *at that moment*: if that
happens under load, it comes back degraded to 73% on the CPU without warning. It
happened three times in one afternoon, and it always shows up the same way: a
`502 Bad Gateway` that explains nothing.

So that it does not have to be diagnosed by hand every time:

```bash
./e-schooling/tools/dev-stack.sh gpu     # checks and, if needed, restores
```

| | Before | After |
|---|---|---|
| Split | 73% CPU / 27% GPU | **100% GPU** |
| Time per guide | ~40 min | **1.9 min** |
| Failures | 2 out of 4 | **0** |

With that, the transformation uses `gpt-oss:20b` and produces usable guides: eight
ideas, eight anchored, none unsupported. If the Mac restarts and the guides get
slow again, the `sysctl` was lost.

**Known residue:** the model translates titles and sections into the configured
language, but the key ideas sometimes stay in the source's language. The reminder
at the end of the prompt was strengthened and it improved, without being fully
solved.

## Why the teaching guide uses the large model

On the same videos, `gpt-oss:20b` keeps the structure and uses the tags with real
judgment, telling a value judgment ("the video describes the Iliad as almost
pornographic") apart from a fact. Where `llama3.1:8b` produced zero tags and
seventy stray words in English, the large model produced ten reasoned ones.

Two dead ends, in case anyone repeats them: closing the frontend to free memory
changed nothing, because the limit was not free RAM; and `qwen2.5:14b`, which
looked like the middle ground, made up a non-existent timestamp in the only test
it was given.

## Decisions made along the way

- **The language lives in `StudentProfile`** since Phase 3, because it is a
  property of whom you teach and not an application setting. The global prompt
  (Transformations → *Default Transformation Prompt*) remains as the default for
  whatever is generated outside a profile. The interface language and the content
  language are different settings and must stay that way: a Spanish parent
  teaching English needs the interface in Spanish.
- **Citations are never translated.** A citation is evidence; translated, it stops
  being evidence.
- **Insights cannot be edited through the API** (only `GET` and `DELETE`), so the
  verified guide is saved as a note in the notebook.
