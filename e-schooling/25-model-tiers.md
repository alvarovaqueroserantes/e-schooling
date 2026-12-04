# 25. Model tiers: free, medium and pro

**Date:** 14 September 2026 · **Stage:** 3D of the hosting, English and models plan ·
**Status:** built, tested offline, and the free tier confirmed by a run on this PC (§2.1); not yet switched on in DEV or LIVE

A tier is the answer to "which model writes each document, and how": the model and the
generation parameters of every prompt, plus what it takes to set that up on a machine. There
are three, committed as presets in [`tiers/`](tiers/), and one command moves between them.

**Where the reasons live**

- Why a tier is a preset over the model choice: [ADR 037](decisions/037-tiers-are-presets-over-the-model-choice.md)
- Where the model choice lives: [ADR 031](decisions/031-model-choice-lives-outside-the-prompts.md)
- The free tier's evidence: [document 24](24-model-bakeoff-2026-09.md), §6
- The medium and pro tiers' evidence and costs: [document 21](21-model-landscape-2026-09.md), §7 and §8
- How models are compared, and how a tier is run as a candidate: [document 23](23-model-evaluation.md)

**The tools**

- [`tools/model_choice.py`](tools/model_choice.py): the schema, the presets and the per-prompt answer.
- [`tools/provider.py`](tools/provider.py): `--tier`, `--show`.
- [`tools/models.py`](tools/models.py): where the parameters reach the request.
- [`tools/doctor.py`](tools/doctor.py): the checks a tier and a fresh database need.

---

## 1. What a tier is

### 1.1 One file, one schema

`model_choice.py` answers, for each prompt, which model it uses. The first of these that says
something wins:

1. the prompt's entry under `prompts` in this machine's override file;
2. the override file's `default`;
3. the prompt's own `model:` header, the committed default.

A tier is **that same override file with its metadata filled in**. `provider.py --tier free`
copies [`tiers/free.json`](tiers/free.json) into `e-schooling/model-overrides.local.json` (or
wherever `ESCHOOLING_MODEL_OVERRIDES` points), so the file this machine runs says which tier it is.
A plain override file, `{"default": "...", "prompts": {"stem": "model"}}`, still reads exactly as
it did.

| Key | What it holds | Required |
|---|---|---|
| `tier` | The tier's name: `free`, `medium`, `pro` | For a tier |
| `description` | What it is, in words | For a tier |
| `provider` | `local` (Ollama on this PC) or `hosted` | For a tier |
| `credential` | What the switch needs: `provider` (a name from `open_notebook/ai/provider_registry.py`), and as the provider needs them `base_url`, `endpoint`, `api_version`, `key_env` (the name of the variable holding the key, never the key) and `where` (where to get one) | For a tier; `key_env` and `where` for a hosted one |
| `embedding` | The embedding model vector search needs (`bge-m3:latest`) | Local tiers only |
| `evidence` | The document behind the routing | For a tier |
| `data_leaves_the_machine` | In plain words, what a hosted tier sends out | Hosted tiers, non-empty; empty for a local one |
| `default` | The model of every prompt without its own entry | For a tier |
| `params` | Parameters for every prompt: `max_tokens` (a positive whole number), `temperature` (0 to 2), `reasoning` (`off`, `on`, `minimal`, `low`, `medium`, `high`, `xhigh`, `max`) | No |
| `prompts` | Keyed by prompt file stem: a model name, or `{"model": ..., "params": ...}` with either or both | No |

A prompt's parameters are the file's `params` with its entry's `params` on top, key by key. The
prompt headers carry no parameters, so a prompt with no override file runs the product's
defaults: 8,192 output tokens, the model's temperature, no reasoning control.

Anything the schema does not know stops the tool with the file named: a misspelt key, a stem that
is not a prompt, a parameter out of range, part of the metadata without the rest, a local tier
with a key, a hosted tier that does not say what leaves. So do the reasoning rules of Stage 3A
(document 23, §1.1), checked against the credential's provider: Ollama takes `on`, `off` or a
level; the OpenAI-style providers and Groq take a level and refuse `on`; Anthropic, Google,
Mistral and every other path take no reasoning control at all.

### 1.2 Placeholders

A value only the owner can know, or one document 21 does not state, is written between angle
brackets, for example `"<fill in your Azure deployment name for GPT-5.6 Sol, created in an EU
Data Zone Standard region>"`. A preset with placeholders loads, so it can be read, shown and
tested. It is refused everywhere it would be used: `--tier` lists every placeholder and changes
nothing, the evaluator refuses it as a candidate, and an override file with one is refused.

### 1.3 How the parameters reach the request

Transformations store the model they were installed with, and the inherited execute endpoint
takes `max_tokens`, `temperature` and `reasoning` per request (document 23, §1.1). So the
parameters are applied per request, in `models.generate_detailed()`, the one door every
generation goes through:

1. **Only for a product call.** A caller that names a model or any parameter (the evaluator) gets
   exactly what it named, and the tier is not even read.
2. **Only if some prompt has parameters.** With no override file, or one without `params`,
   nothing is looked up.
3. **The prompt is found by name.** The installed transformation's `name` leads to the prompt
   file whose `name:` header it is (a mapping read once per process: prompts only change with the
   code). A transformation that is not one of eSchooling's prompts gets nothing.
4. **Only while it runs on the chosen model.** If the transformation is installed on a model other
   than the one `model_choice` gives its prompt (a tier switched without reinstalling, or a sync
   that skipped a model nobody registered), no parameter is sent, and the report channel says
   once every ten minutes per transformation that the transformations need reinstalling, with
   the command. Reasoning on and 16,384 tokens were chosen for gemma4, not for whatever is
   really installed.

An override file that cannot be read sends no parameters either, and says so; the tier is not
running, but the family's document is still generated as it was before stage 3D.

**The window guard holds back the output budget.** Locally, `context_window.fits()` refuses an
input that would not leave the request's `max_tokens` free in the model's window, because Ollama
counts the output, reasoning included, against the same window: the quiz's 16,384 tokens are held
back, not 4,096. The budget is the one the request carries, from the tier or named by the
evaluator, and never less than 4,096. The refusal says how many tokens the input needs and how
many the budget reserves.

---

## 2. The three presets

| Tier | Where | Model | Parameters | Evidence | Cost | Ready |
|---|---|---|---|---|---|---|
| [`free`](tiers/free.json) | This PC, Ollama | `gemma4:26b-a4b-it-qat` | Per prompt, below | Document 24 §6 | Electricity (document 21 §8) | Yes |
| [`medium`](tiers/medium.json) | Fireworks, `openai_compatible` | GLM-5.3-Flash | `reasoning` `low`, `max_tokens` 8,192 | Document 21 §7.1 | About $0.10 a family a month at r = 1 (document 21 §8) | Two placeholders |
| [`pro`](tiers/pro.json) | Azure OpenAI EU Data Zone, `azure` | GPT-5.6 Sol | `reasoning` `low`, `max_tokens` 8,192 | Document 21 §7.2 | About $3.37 a family a month at r = 1, promotional input price (document 21 §8) | Three placeholders |

### 2.1 Free

Document 24 §6, prompt by prompt, and a test holds the preset to that table:

| Prompt | Reasoning | `max_tokens` |
|---|---|---|
| `teaching-guide` | on | 8,192 |
| `debate` | on | 8,192 |
| `levelled-quiz` | on | **16,384** |
| `family-lesson` | on | **12,288** |
| `educational-story`, `narration`, `activity`, `timeline`, `curriculum-sequencer`, `grounded-answer`, `search-terms`, `subject-namer` | off | 8,192 |

- **Embedding model:** `bge-m3:latest`, the one the index was built with.
- **Nothing leaves the machine.**
- **The committed default is this tier's model.** Every prompt's `model:` header names
  `gemma4:26b-a4b-it-qat`, so a clone with no override file runs the free tier's model with the
  product's default parameters. Until 14 September 2026 the headers named `gpt-oss-eschooling:latest`,
  the gpt-oss:20b build of `models/Modelfile.eschooling`; that Modelfile is kept, and `doctor.py`
  still tells anyone who asks for that model to build it from there.
- **Confirmed on 14 September 2026** (eval set
  [`free-tier-2026-09.yaml`](evaluation/free-tier-2026-09.yaml)).
  - **What ran:** the whole tier as one candidate, with its parameters, against gpt-oss:20b at
    medium reasoning. Twelve tasks, 19 inputs prepared again from the transcripts after their
    repetition loops were cleaned, three runs each.

    **The free tier completed 57 of 57 runs.** None stopped at its budget and none came back
    empty. The raised budgets were needed: one quiz used 8,321 output tokens, more than the
    8,192 that emptied a quiz in the bake-off. The family lesson used at most 5,644.
  - **Where the free tier did better:**

    | Measure | Free tier | gpt-oss |
    |---|---|---|
    | Teaching guide: session within the child's minutes | 6/6 | 40% |
    | Teaching guide: timestamps written | 0 | 6.5 a guide |
    | Levelled quiz: structure | 1.00 | 1.00 |
    | Levelled quiz: parse failures | none | none |
    | Levelled quiz: uneven letters | 17% | 50% |
    | Narration: structure | 1.00 | 0.56 |
    | Story: length within the target | 100% | 67% |
    | Timeline: entries | 3.0 | 2.3 |
    | Timeline: dates dropped | none | none |

    - **Debate:** the settled claim was refused 3/3 by both, but gpt-oss also refused the real
      debate once.
    - **Family lesson:** both stated the shared minutes within the youngest child's limit, 3/3.
  - **Where it did worse:**
    - **Family lesson:** it labelled the children with their letters in only 1 of 3 runs, against
      gpt-oss's 3 of 3. It wrote "The nine-year-old" or "9 (9)" instead, so the adult's copy
      cannot put the names in. That is a prompt matter for stage 3E.
    - **Subject namer:** names within the word limit 78%, against 100%.
  - **Time per document:**

    | Task | Free tier | gpt-oss |
    |---|---|---|
    | Levelled quiz | about 5 min | 1.4 min |
    | Family lesson | 3 min | 1.1 min |
    | Debate | 1.7 min | 0.6 min |
    | Teaching guide | 2 min | 2 min |
    | Everything else | 2–30 s | 11–66 s |

  - **Activity:** one of its three activities was refused, because it offered "(e.g. kidney beans,
    chickpeas)" for dried beans. All three of gpt-oss's were refused: two mention cutting, and one
    lists the gods' names as materials.

### 2.2 Medium

GLM-5.3-Flash on Fireworks: MIT licence, index 42, $0.15 / $0.50 per million input / output
tokens, zero data retention by default for open models, a US provider whose serving region is not
documented. Its reasoning effort defaults to `max`, so the preset runs it at `low` inside the
8,192-token budget, as document 21 recommends.

**Fill in before switching:**

| Placeholder | What goes there |
|---|---|
| `credential.base_url` | Fireworks' OpenAI-compatible base URL, from its API documentation |
| `default` | The Fireworks model id of GLM-5.3-Flash |

**The key:** `FIREWORKS_API_KEY`.

**EU-hosted alternative: Qwen3.8-27B on IONOS**, in Germany, prompts never logged, €0.40 / €2.70
excluding VAT. It is the same `openai_compatible` path: in a copy of the preset, change
`credential.base_url` to IONOS's OpenAI-compatible endpoint, `key_env` to a variable of your own
(for example `IONOS_API_KEY`), `where` to IONOS's key page, `default` to IONOS's id for the model,
and the sentence naming the provider in `data_leaves_the_machine`. Whether IONOS passes a
reasoning control through is unverified, and at its default (`xhigh`) the model would spend the
whole budget reasoning: check it before adoption (document 21 §7.1).

### 2.3 Pro

GPT-5.6 Sol on Azure OpenAI, Data Zone Standard in the EU, through Open Notebook's native `azure`
provider: index 47; OpenAI's list price is $4 (promotional) / $20 and Azure's is unverified;
processed in European regions and not used for training. The reasoning level is `low` by analogy
with the medium tier, and not measured.

**Fill in before switching:**

| Placeholder | What goes there |
|---|---|
| `credential.endpoint` | Your Azure OpenAI resource endpoint, from the Azure portal |
| `credential.api_version` | The Azure OpenAI API version your deployment supports |
| `default` | Your deployment name for GPT-5.6 Sol, created in an EU Data Zone Standard region |

**The key:** `AZURE_OPENAI_API_KEY`.

**Quality alternative: Claude Opus 5**, index 51, $5 / $25, through the native `anthropic`
provider. The first-party API offers no EU residency, and the Anthropic path takes no reasoning
control, so its preset sets none. A copy for it, still with its one placeholder:

<!-- pro-anthropic -->
```json
{
  "tier": "pro",
  "description": "Hosted frontier, quality alternative: Claude Opus 5 through the native anthropic provider (document 21 section 7.2). No first-party EU residency; no reasoning control on this path.",
  "provider": "hosted",
  "credential": {
    "provider": "anthropic",
    "key_env": "ANTHROPIC_API_KEY",
    "where": "https://console.anthropic.com/settings/keys"
  },
  "evidence": "e-schooling/21-model-landscape-2026-09.md",
  "data_leaves_the_machine": [
    "The input of every document: excerpts of the family's sources, whole transcripts for a family lesson, and the passages found for a question.",
    "The student profile block: age, language, learner description and interests. Never a child's name or access link.",
    "The questions an adult types in Ask, and every document the model writes back.",
    "All of it goes to Anthropic's API, in the US or globally, deleted within 30 days (document 21 section 7.2)."
  ],
  "default": "<fill in the Anthropic API model id of Claude Opus 5>",
  "params": {
    "max_tokens": 8192
  }
}
```

Anthropic's tokenizer produces about 30% more tokens for the same text, which document 21's cost
model already counts.

---

## 3. Switching, and going back

```bash
uv run --env-file .env python e-schooling/tools/provider.py --show
uv run --env-file .env python e-schooling/tools/provider.py --tier free
uv run --env-file .env python e-schooling/tools/provider.py --tier /path/to/medium.local.json --confirm-hosted
```

**Going back is always one command: `--tier free`.**

`--show` names the active tier, the model of every prompt and where it comes from, each prompt's
parameters, the credentials and the models the installed transformations use.

`--to local` is `--tier free`. `--to hosted` is still the P3 switch: the same gpt-oss-20b weights
on Groq or DeepInfra, not a tier. It now asks for `--confirm-hosted` too, and it leaves any tier:
the tier's entries and parameters were chosen for another model.

### 3.1 What `--tier free` does

Everything that can be checked without changing anything is checked first, and a failure there
leaves the installation exactly as it was:

1. The preset is read and validated, and the current override file too, so a broken one stops
   the switch before anything is written.
2. **Ollama answers**, from where the tool runs, at the Ollama credential's `base_url` or, if that
   one does not answer, at `ESCHOOLING_OLLAMA_URL`. If neither does, it stops.
3. **Ollama has every model the tier names** and the embedding model. A missing one stops it with
   the `ollama pull` command for each.
4. **The default embedding model is unset, or already the tier's.** A different one stops it: every
   vector in the index was made by that model, so changing it needs the whole index rebuilt with
   `reindex.py` and the thresholds calibrated again (document 21 §5).

Then it changes what it has to:

5. **The Ollama credential.**
   - *Fresh database:* none exists, so it is created through the API, named `eSchooling (ollama)`,
     at `ESCHOOLING_OLLAMA_URL` (`http://host.docker.internal:11434` in both Docker stacks), with
     the 32,768-token window.
   - *Existing database:* one whose `base_url` does not answer from here, typically
     `http://localhost:11434` read from a container, is pointed at `ESCHOOLING_OLLAMA_URL`, and
     the tool prints the address before and after. One that answers is left alone.
6. **The API sees the models through that credential** (`POST /api/credentials/{id}/discover`).
   This is the proof that the api container, and not only the one running the tool, reaches
   Ollama. The legacy `POST /api/models/sync/ollama` reads `OLLAMA_API_BASE`, which neither compose
   file sets, and finds nothing from a container; the credential's endpoints do not have that trap.
7. **The models are registered** through the credential (`/register-models`): the tier's language
   model and the embedding model. Rows that already exist are counted, not duplicated.
8. **Linked, with the window:** the credential's `num_ctx` is set to 32,768 and every row of those
   models is linked to it, as `context_window.py` does. An unlinked row gets Esperanto's 8,192
   whatever the credential says.
9. **The default embedding model** is set, only if none was. Without it vector search answers
   nothing and Ask finds no passages, silently.
10. **The override file** is written from the preset.
11. **The transformations are reinstalled** on the tier's model (`transformations.sync()`).
12. **`ESCHOOLING_LLM_PROVIDER=local`** in the `.env`, with a copy in `.env.bak`.
13. **`--show`**, so the result is on the screen.

When it created, repointed or linked anything, it asks for the `api` service to be restarted:
Esperanto caches model instances, and a cached one keeps its old window. Restart `worker` with it:
the command worker runs the embeddings of added material, and caches its own.

### 3.2 What a hosted tier does

1. The preset is read, and **every placeholder is refused** with the list of what to fill in.
2. **What leaves the machine is printed** (§4), whatever happens next.
3. **The key variable has to be set** in the environment the tool runs in. It is never an
   argument, and never printed.
4. **`--confirm-hosted` has to be given.** Without it nothing changes.
5. The credential `eSchooling (<tier> tier)` is created through the API with the key and the
   preset's addresses; if it exists, its addresses are updated when they differ and its key is
   kept.
6. The tier's models are registered through it and linked to it.
7. The override file, the reinstall, `ESCHOOLING_LLM_PROVIDER=hosted`, and `--show`, as above.

The default embedding model is not touched: where embeddings go is `ESCHOOLING_EMBED_URL`'s
decision, and without it they stay on this PC's `bge-m3`.

### 3.3 Filling in a hosted preset

Do not edit the committed preset: it would dirty the checkout, and the LIVE worktree has to stay
clean for deploys. Copy it next to the override file and fill the copy in:

```bash
cp e-schooling/tiers/pro.json e-schooling/pro.local.json   # gitignored, like every *.local.json
```

On LIVE, the override file lives on the data volume (`/app/data`), so the copy goes there too, and
the key reaches the command through `docker exec -e` from a shell where it is set, not in the
command line:

```powershell
docker cp pro.local.json eschooling-live-bff-1:/app/data/pro.local.json
docker exec -e AZURE_OPENAI_API_KEY eschooling-live-bff-1 python e-schooling/tools/provider.py --tier /app/data/pro.local.json --confirm-hosted
```

`docker-compose.live.yml` passes the bff service only the variables it names, and names
`GROQ_API_KEY` and `DEEPINFRA_API_KEY` but not `FIREWORKS_API_KEY`, `AZURE_OPENAI_API_KEY` or
`ANTHROPIC_API_KEY`; the key is only needed while the credential is created, because the API keeps
it encrypted from then on. On LIVE the tool also cannot write `ESCHOOLING_LLM_PROVIDER`, which
lives in `.env.live`: set it there and deploy.

---

## 4. What leaves the machine on a hosted tier

Each hosted preset lists it in `data_leaves_the_machine`, and the switch prints it before it
changes anything:

- **the input of every document:** excerpts of the family's sources (up to 20,000 characters for a
  guide, a story or a quiz), whole transcripts for a family lesson, and the passages found for a
  question;
- **the student profile block:** age, language, learner description and interests;
- **the questions an adult types in Ask**, which become search terms and a grounded answer;
- **the prompts, and every document the model writes back;**
- **to whom:** Fireworks (medium), Microsoft Azure OpenAI in an EU Data Zone (pro), or Anthropic
  (the pro alternative), with each provider's retention terms from document 21 §7.

What never leaves, on any tier: **a child's name or access link.** `models.refuse_if_identifying()`
refuses the request before it is sent. Embeddings stay where `ESCHOOLING_EMBED_URL` puts them.

Document 21 §7.0 asks for the child-profile rule to be restated before any hosted tier is switched
on, and notes that OpenAI requires zero data retention before processing personal data of children
under 13. The confirmation flag is the disclosure; the restated rule is still the owner's decision.

---

## 5. Setting up a fresh database, such as LIVE

A new database has no credential, no models, no default embedding model and no transformations.
The free tier sets up all of it. On the host, first:

```powershell
ollama pull gemma4:26b-a4b-it-qat
ollama pull bge-m3
```

Then, inside the stack (LIVE shown; in DEV, `docker compose -f docker-compose.eschooling.yml exec bff`
from the main checkout):

```powershell
docker exec eschooling-live-bff-1 python e-schooling/tools/provider.py --tier free
docker restart eschooling-live-api-1 eschooling-live-worker-1
docker exec eschooling-live-bff-1 python e-schooling/tools/transformations.py
docker exec eschooling-live-bff-1 python e-schooling/tools/doctor.py
```

- `provider.py` already reinstalls the transformations; running `transformations.py` again after
  the API restart changes nothing when all is well, and it is what every deploy runs anyway.
- On LIVE it says there is no `.env`: the provider setting is in `.env.live`, where an empty
  `ESCHOOLING_LLM_PROVIDER` already means local.
- `doctor.py` has to pass. §6 lists what it now checks.

---

## 6. What the doctor checks for tiers

| Check | Fails when | Fix it names |
|---|---|---|
| `tier` | The override file cannot be read (a warning when there is no tier: the headers' model with default parameters) | `provider.py --tier free` |
| `transformation <stem>` | An installed transformation runs on a model other than the one chosen for its prompt | `transformations.py` |
| `default embedding model` | None is set | `provider.py --tier free` |
| `Ollama credential <name>` | Local provider, and there is no Ollama credential or its `base_url` does not answer from where the doctor runs | `provider.py --tier free` |

The existing checks are unchanged: services, the models Ollama has, the context window of every
chosen model, GPU placement, the index, backups and transcription.

---

## 7. Limits

- **Tested offline.** The switch was tested against a fake API, database and Ollama built from the
  real endpoints' behaviour. It has not been run against a real database; the first run in DEV is
  the check.
- **The free tier was confirmed with automatic metrics only** (§2.1). The blind reviews behind its
  routing are document 24's, made on inputs that still had repetition loops; the confirmation
  runs were not reviewed blind.
- **The hosted presets are unmeasured**, and their parameters come from document 21's advice, not
  from runs. Run each as a candidate (`evaluate_models.py run --tier <copy>`) before switching.
- **Long inputs meet large budgets.** The window guard holds back each request's `max_tokens`
  (§1.3), so a family lesson input over about 20,000 tokens is refused with its 12,288-token
  budget where it used to be sent; document 24 puts the largest family lesson input at about
  15,000 tokens.
- **The P3 providers and the LIVE stack's environment** still name only the Groq and DeepInfra
  keys (§3.3).
