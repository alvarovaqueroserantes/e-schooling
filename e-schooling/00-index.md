# eSchooling — project documentation

This is the index. The documents are numbered and meant to be read in
order.

If you want to **know what has been built**, start with 10. If you want to know
**why it was built this way**, start with 1.

## Part A — the design, written before building (September 2026)

They are the record of what was thought through before a single line was
written. They are left untouched on purpose: they are worth more as testimony
than corrected after the fact.

| # | Document | What it covers |
|---|---|---|
| 1 | `01-vision-and-market.md` | What eSchooling is, who it is for, and — honestly — how true it is that "nothing like it exists" |
| 2 | `02-architecture.md` | How it is built on the inside: the Open Notebook fork, the three layers, what gets touched and what does not |
| 3 | `03-pedagogical-model.md` | How it goes from "sources" to "teaching guide": Transformations, the curriculum sequencer, and the pedagogical research it rests on |
| 4 | `04-data-pipeline.md` | How content comes in (video, PDF, books) and turns into something the AI can use |
| 5 | `05-privacy-and-compliance.md` | What applies legally today (personal use) and what would apply if this became a product for other families |
| 6 | `06-technical-stack-and-costs.md` | What each piece is built with and what it costs, comparing the Google route and the open-source route |
| 7 | `07-roadmap.md` | The work plan in phases, in a concrete order |
| 8 | `08-hosting-and-monetization.md` | Where to run this in production and how to charge for it if it becomes a product |
| 9 | `09-complementary-features.md` | Researched ideas that were not in the original plan and fit well |

## Part B — the platform that exists

| # | Document | What it covers |
|---|---|---|
| 10 | [`10-the-platform-today.md`](10-the-platform-today.md) | What it does, screen by screen, following a family's journey. And what it does **not** do, stated just as clearly |
| 11 | [`11-how-it-is-built.md`](11-how-it-is-built.md) | The real architecture: the three layers, why the BFF, how families were isolated from each other |
| 12 | [`12-how-the-material-is-produced.md`](12-how-the-material-is-produced.md) | The pipeline with its measured figures, and the four guards with the scar each one left |
| 13 | [`13-what-it-cost-to-learn.md`](13-what-it-cost-to-learn.md) | The dead ends, so nobody repeats them |

## Part C — where it is heading

| # | Document | What it covers |
|---|---|---|
| 14 | [`14-the-business-case-2026.md`](14-the-business-case-2026.md) | The updated competitive map and where the defensible gap is |
| 15 | [`15-universal-ingestion.md`](15-universal-ingestion.md) | **Milestone 1.** Any source: PDF, Word, EPUB, audio, web pages |
| 16 | [`16-real-syllabi.md`](16-real-syllabi.md) | **Milestone 2.** Courses with units, a calendar and optional standards |
| 17 | [`17-the-material-studio.md`](17-the-material-studio.md) | **Milestone 3.** Audio, mind maps, flashcards and more formats |
| 18 | [`18-models-mcp-and-tools.md`](18-models-mcp-and-tools.md) | What gets connected, which model for what, and when a paid service is worth it |
| 19 | [`19-product-roadmap.md`](19-product-roadmap.md) | The order, with success criteria, and what is still blocked |

## Part D — running it

| # | Document | What it covers |
|---|---|---|
| 20 | [`20-moving-to-another-machine.md`](20-moving-to-another-machine.md) | How to get the repository running on another computer: what travels with a clone, what does not, and how the data is restored |
| 21 | [`21-model-landscape-2026-09.md`](21-model-landscape-2026-09.md) | Which models to test locally on the current laptop, and which hosted models make sense for a medium and a pro tier. Research as of 13 September 2026 |
| 22 | [`22-hosting-on-this-pc.md`](22-hosting-on-this-pc.md) | How to serve eSchooling from the owner's Windows laptop: what runs where, the one-time host setup, daily operation and giving an evaluator access |
| 23 | [`23-model-evaluation.md`](23-model-evaluation.md) | How models are compared on eSchooling's own fifteen prompts: eval sets, runs, metrics and the blind review |
| 24 | [`24-model-bakeoff-2026-09.md`](24-model-bakeoff-2026-09.md) | The first measured comparison of local models, and the free-tier routing it recommends |
| 25 | [`25-model-tiers.md`](25-model-tiers.md) | The free, medium and pro tiers: what each one is, switching and going back, what leaves the machine, and setting up a fresh database |

**And separately:** [`decisions/`](decisions/) keeps the structural decisions
with their reasons, and [`data-retention-policy.md`](data-retention-policy.md)
says what data exists and what is missing before this is opened to third parties.

## One-page summary

**What it is**: a platform where a parent chooses their own
sources (a YouTube channel, some PDFs, some books) and the AI builds,
from them, a complete curriculum — with a course structure, teaching
guides, stories, quizzes and audio — all of it citing where each thing
came from, just like NotebookLM but focused specifically on
homeschooling.

**Where it starts from**: a fork of Open Notebook (open source, MIT,
with its architecture already built and actively maintained), to which
a pedagogical layer is added that no product has today: a complete
curriculum sequenced over time, not just one-off answers.

**What sets it apart from what already exists** (see document 1 for the
honest detail): it is not that there are no competitors — there are — it
is that none of them combines "sources freely chosen by the parent" +
"complete, school-style sequencing" + "full control of the data,
self-hosted".

**Current status**: the product works end to end. A family signs in,
loads material, gets a sequenced syllabus, approves it, and their child opens a
link and sees a story and some questions — with the source of every claim and
the exact minute it is said. What exists, in detail, is in document 10; what is
missing, in 19.
