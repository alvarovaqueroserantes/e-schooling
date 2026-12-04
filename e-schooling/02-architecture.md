# 2. Architecture

## Starting point: a fork of Open Notebook

It is not built from scratch. Open Notebook (open source, MIT
license, ~38,000 stars on GitHub and active, almost daily development)
already solves everything generic: source ingestion, chat with citations,
search, multiple AI providers. The starting point is a fork of that repository.

## The three layers (Open Notebook's real architecture)

```
Frontend (Next.js/React)  →  API (FastAPI)  →  Database (SurrealDB)
```

- **Frontend**: Next.js 15 + React 19 + TypeScript. It already includes
  complete Spanish language support.
- **API**: async FastAPI in Python. The AI logic is orchestrated by
  **LangGraph** (state machines for multi-step tasks).
- **Database**: SurrealDB — it combines a graph and vector search in
  a single system, without depending on an external vector store.
- **Multiple AI providers**: a library of the project's own,
  **Esperanto**, unifies 18+ providers (OpenAI, Anthropic, Google,
  Groq, Ollama, Mistral, DeepSeek...) with automatic selection by
  cost and a retry if a provider fails.

## The piece that makes the whole project viable: Transformations

Open Notebook already has a mechanism called a **Transformation**: a
prompt template that is applied to any source and saves the
result as a `SourceInsight`. Today it is used for things like "summary" or
"key points". **Adding "generate teaching guide" means creating a new
Transformation — it does not require touching the engine.** This is what
turns the project from "months of development" into "a relatively
thin layer over something that already works".

## What is not touched (so improvements from the original project keep coming)

- The ingestion, chat and search pipeline.
- The database and its driver.
- The Transformations engine itself (only new entries are added to it).

Keeping this intact makes it possible to bring in improvements from the original
project with a simple merge, instead of ending up with a fork that is impossible
to update.

## What does get built on top

### New domain models

- `Guardian`: the adult who decides what gets taught.
- `StudentProfile`: the child's age, level and interests — it parameterizes
  the prompts of the new Transformations.
- `CurriculumUnit`: builds on the `Notebook` concept that already exists
  — a Notebook comes to represent, conceptually, a whole subject or
  unit.

### New Transformations (configuration only, without touching the engine)

- *Teaching guide*: source + `StudentProfile` + subject → a lesson
  plan with an objective, activities and assessment.
- *Educational story*: source → a narrative adapted to the age.
- *Levelled quiz*: source + age → questions with adjusted difficulty.

### The only genuinely new development: the curriculum sequencer

A Transformation works on one source at a time. To "put together the full
12-week syllabus from these 40 videos" you need to
reason across several sources and over time — that is a **new LangGraph
workflow** (following the same pattern that Chat or Ask already use
inside the project), not a Transformation. See document 3 for the
detail of how this piece works.

### Interface

- Family dashboard: manage student profiles.
- Curriculum assistant: choose sources, set duration/subject,
  generate and review the syllabus before generating each teaching guide.
- Separate views for the adult (full control) and for the child (only
  what the adult approved).

### Authentication

Out of the box, Open Notebook only ships basic password
authentication — its own technical documentation marks "moving to OAuth/JWT"
as pending for production. As soon as there are profiles of minors, this
stops being optional: real per-family login is needed before
anyone else uses the system.

## Credits and license

MIT: legally it only requires keeping the copyright notice and the text of
the license in the code — it does not require showing "powered by" in the
interface. Even so, given that the project has an active community, it is good
practice to keep a discreet credit and, if something
generically useful gets built (such as a Transformation type that can be
parameterized by age), to propose it back as a contribution.

## Technical risk to watch

SurrealDB needs real RAM as the source archive grows — the
community itself reports problems below 2GB. The server has to be
sized with this in mind from the start.
