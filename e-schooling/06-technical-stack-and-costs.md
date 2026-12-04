# 6. Technical stack and costs

## The underlying decision: it has already been made

Two complete routes were evaluated (documented in detail in earlier
analyses): composing Google services (Vertex AI Search + Gemini) or
building on an open-source stack. Since it was already decided to
start from an **Open Notebook fork** (document 2), the stack
decision is largely settled by that choice — Open Notebook is already
AI-provider-agnostic (via Esperanto) and does not depend on Google.
This document summarizes the concrete pieces and the reason for each one.

## Pieces by layer

| Layer | Choice | Why |
|---|---|---|
| Base product | Open Notebook fork | Architecture already built, MIT, active (see doc. 2) |
| PDF/book parsing | Docling | Already integrated into Open Notebook in a recent release; better than simple alternatives at tables and complex layouts, free |
| Vector database | SurrealDB (the one Open Notebook already ships) | Avoids maintaining a separate system; combines graph + vectors |
| LLM engine | A cheap model (DeepSeek/Llama via Groq) for routine tasks, a more capable model only when strong reasoning is needed (designing a full syllabus) | Esperanto already supports this cost-based selection out of the box |
| Podcast-style audio | The multi-speaker TTS engine Open Notebook already supports (several providers, including a local option) | Nothing new needs to be added |
| Orchestration | LangGraph (the one Open Notebook already uses) | Already settled by the choice of base |

## Estimated cost

- **Software**: zero — the whole chosen stack is open source.
- **Infrastructure**: a server with enough RAM for SurrealDB
  (comfortable minimum: 4GB, more if the source catalog grows a lot) —
  on the order of 5-20 USD/month on a small VPS, or free if it runs on
  your own machine.
- **LLM tokens**: if a low-cost model (DeepSeek/Groq) is used for
  routine use, spending for a personal usage volume
  normally stays in single-digit dollars per month; by reserving a
  more expensive model only for generating full syllabi (an
  infrequent task), the total monthly cost should stay low.
- If in the future you would rather not self-host anything, the Google route
  (Vertex AI Search + Gemini) remains available as an alternative — more
  convenient operationally, but with a higher per-use cost and less
  control of the data.

## Why this route can perform better, not just cost less

- No artificial limit on sources per project (NotebookLM
  plans limit it to between 50 and 600 depending on the paid tier).
- No daily limit on audio/podcast generation.
- The ability to mix models per task — Google forces the model
  that comes with each plan.
- Full control of the data — relevant as soon as minors' data
  is involved (see document 5).

## What has to be honestly accepted

None of this comes with official support from anyone. Maintenance
—updating dependencies, keeping up with the almost daily changes of the
Open Notebook project, making sure the chosen LLM is still the
cheapest/most capable one available— is your own responsibility. If at some
point the priority becomes "it works without anyone
touching it", it is worth reconsidering Google's managed route for
that specific piece, not as an all-or-nothing decision.
