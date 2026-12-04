# 037 — Tiers are presets over the model choice

**Date:** 2026-09-14 · **Status:** accepted · **Stage:** 3D of the hosting, English and models plan

## Context

ADR 031 moved the model choice out of the prompts: a gitignored override file says which model
each prompt uses on this machine, and `model_choice.py` is the only place that layers it over the
committed `model:` headers. It said that tiers would become presets written into that file.

Three things arrived since, and none of them fitted the file as it was:

1. **The free tier is more than a model.** Document 24 §6, approved, puts every prompt on
   `gemma4:26b-a4b-it-qat` but turns reasoning on for four of them and raises the output budget to
   16,384 tokens for the quiz and 12,288 for the family lesson. The file could say the model, and
   nothing else.
2. **The request could carry parameters, and nothing sent them.** Stage 3A (ADR 033) added
   `max_tokens`, `temperature` and `reasoning` to the execute endpoint and to
   `models.generate()`, and kept every default where it was, on purpose: a default is a product
   decision and that stage produced evidence. Only the evaluator passed them.
3. **A fresh database cannot be set up from the file.** On 14 September two traps were found that
   LIVE, a new database, would hit: `POST /api/models/sync/ollama` reads an environment variable
   neither compose file sets and finds nothing from a container, and vector search needs a default
   embedding model or Ask silently finds no passages. Registering, linking and the window were four
   commands in three tools, and the provider switch did none of them for Ollama.

Document 21 §7 also recommends a medium tier (GLM-5.3-Flash on Fireworks) and a pro tier (GPT-5.6
Sol on Azure OpenAI in the EU Data Zone), each with facts only the owner can supply: an Azure
endpoint and deployment name, a model id document 21 does not state.

## Decision

**A tier is a preset in `e-schooling/tiers/`, written in the override file's own schema, and
switching to it copies it into the override file.** `free.json`, `medium.json` and `pro.json` are
committed.

### One schema for the override file and the presets

The override file gains two routing keys and seven metadata keys:

- `params` (for every prompt) and object entries under `prompts`, `{"model": ..., "params": ...}`,
  whose parameters go on top of the file's, key by key;
- `tier`, `description`, `provider` (`local` or `hosted`), `credential`, `embedding` (local
  tiers), `evidence` and `data_leaves_the_machine` (hosted tiers).

A file with none of the metadata is a plain override file and reads exactly as before. A file with
part of it is refused, as is every key, value or combination the schema does not understand: a
local tier with a key, a hosted tier that does not say what leaves, a reasoning control the
credential's provider path refuses (Stage 3A's rules).

`Choice` carries the prompt's parameters next to its model.

### Placeholders, refused where they would be used

A value only the owner can know is written as `<fill in …>`. A preset with one loads, so it can be
read and tested, and it is refused by `--tier`, by the evaluator and in an override file. The owner
fills in a copy outside git and passes its path to `--tier`.

### The parameters reach the request in the one door, and only on the model they were chosen for

`models.generate_detailed()` applies the task's parameters when the caller names no model and no
parameter. It finds the prompt through the installed transformation's `name` and the prompt
headers, and sends the parameters **only if that transformation is installed on the model
`model_choice` gives the prompt**. Otherwise it sends none and says, once every ten minutes per
transformation, that the transformations need reinstalling.

### `provider.py --tier` sets a tier up end to end

For a local tier it checks, before changing anything, that Ollama answers, that it has every model
the tier names, and that the default embedding model is unset or already the tier's. Then it
creates the Ollama credential through the API, or repoints one whose address does not answer from
here at `ESCHOOLING_OLLAMA_URL`; proves the API sees the models through that credential; registers
them through it; links them with the 32,768 window; and sets the default embedding model only if
none was set. For a hosted tier it prints what leaves the machine, requires the key in the
environment and `--confirm-hosted`, and creates the credential and the models. Then, for both: the
override file, the reinstall, `ESCHOOLING_LLM_PROVIDER`, and `--show`.

Going back is one command, `--tier free`.

### The committed default is the free tier's model

Every prompt's `model:` header now names `gemma4:26b-a4b-it-qat` (the `name:` headers are
untouched), and `provider.LOCAL_MODEL` with it. A clone with no override file runs the free tier's
model with the product's default parameters.

### `--to local` is `--tier free`; `--to hosted` stays the P3 switch

`--to local` becomes an alias, because "local" now has a routing and parameters and there is one
right way to set them. `--to hosted` keeps doing what P3 needed, the same gpt-oss-20b weights on
Groq or DeepInfra, because that measures a change of place without a change of model, which no tier
does. It now requires `--confirm-hosted`, and setting its default leaves any tier behind, since the
tier's entries and parameters were chosen for another model.

## Why these details

- **One schema, not a tier format beside the override file.** Two formats for one answer drift:
  a field added to one is forgotten in the other, and `--show` could not tell which tier a machine
  runs if the file it runs did not say. Copying the preset makes the override file its own record.
- **Parameters in the model choice, not in the generators.** Nine generators call one door. A
  budget written into `generate_child_material.py` would be code to change for every tier, and it
  could not differ between the free tier's gemma4 and the medium tier's GLM.
- **Per request, not stored on the transformation.** The execute endpoint takes parameters per
  request, and the transformation table has no columns for them; adding them would be a migration
  of the inherited schema for something a request already carries.
- **The installed-model guard.** Sixteen thousand tokens and reasoning on were chosen for one model
  on one GPU. Sent to whatever a stale installation really runs, they are a guess, and an `on` sent
  to an OpenAI-style path is a refused request. Sending the product's defaults is what every
  generation did before this stage, so the fallback is known to work.
- **No parameters rather than a refused generation.** Refusing would stop a family's document over
  a reinstall nobody ran. The warning names the fix, and `doctor.py` fails on the same mismatch.
- **The embedding default is never changed.** The index was built by the current model, and the
  thresholds were calibrated on its scores (document 21 §5). A new default would make search find
  nothing until a reindex, with no error.
- **The key stays out of files and arguments,** and `--confirm-hosted` is required with a
  disclosure printed first. Document 21 §7.0 asks for the child-profile rule to be restated before a
  hosted tier; the switch cannot decide that, but it can refuse to send the material out by
  accident.

## Consequences

- A tier is data: switching, reviewing and comparing one (`evaluate_models.py --tier free`, whose
  per-prompt parameters now take precedence over the candidate's and the item's) needs no code.
- A fresh database is one command away from generating: `provider.py --tier free`, then
  `transformations.py` and `doctor.py`.
- `doctor.py` reports the active tier and fails on a transformation left on another model, a
  missing default embedding model, and an Ollama credential that does not answer.
- Every generation reads the override file; with parameters in it, it also reads one row of the
  database. With no override file it reads nothing new.
- The medium and pro presets carry placeholders and have not been measured, and neither have the
  free tier's two raised budgets.
- The LIVE compose file passes only the Groq and DeepInfra keys to the bff service, so a hosted
  tier on LIVE needs the key passed to the one command that creates its credential.

## Alternatives considered

**A separate tier format, applied by a script.** Rejected for the drift above, and because the
machine would run a file that does not say which tier it came from.

**Parameters in the prompt headers.** Rejected: the headers are the committed default for every
machine, ADR 031 moved machine choices out of them, and the evaluator needs to run the same prompt
with other parameters.

**Falling back to the free preset when there is no override file.** It would give a clone the
free tier's parameters too, and it would add a fourth layer that no file states. The headers stay
the one committed default; `doctor.py` warns when no tier is set, with the command.

**Always sending the chosen parameters.** Rejected: parameters for one model reaching another,
silently, is the failure ADR 031 was written against.

**`--to hosted` as an alias of the medium tier.** Rejected: it would change the model as well as
the place, and nobody running P3's comparison again would get P3's comparison.
