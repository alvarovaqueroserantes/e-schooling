# 23. Comparing models on eSchooling's own tasks

Stage 3A of the hosting, English and models plan: the machinery to compare
language models fairly on this product's fifteen prompts, and the fixes that let
local models run from Docker on this Windows PC. Everything here was built and
tested offline. No model was downloaded and no generation was run; the bake-off
itself is Stage 3C.

**Where the reasons live**

- Why the comparison is built this way: [ADR 033](decisions/033-how-models-are-compared.md)
- The candidates and the evaluation inputs: [document 21](21-model-landscape-2026-09.md), §9
- The single door out: [ADR 030](decisions/030-one-door-out-and-two-guards-inside.md)
- Where the model choice lives: [ADR 031](decisions/031-model-choice-lives-outside-the-prompts.md)
- The context window: [ADR 023](decisions/023-the-context-window-that-never-opened.md)
- Measuring what went wrong: [ADR 020](decisions/020-measuring-what-already-went-wrong.md)
- Run-to-run noise never measured: [document 20](20-moving-to-another-machine.md)

**The tools**

- [`tools/evaluate_models.py`](tools/evaluate_models.py): the evaluator and its command line.
- [`tools/eval_metrics.py`](tools/eval_metrics.py): the deterministic metrics.
- [`evaluation/template.yaml`](evaluation/template.yaml): an eval set to copy.

---

## 1. What changed underneath

### 1.1 Generation parameters per request

Until now every transformation ran with the same settings, hard-coded in
`open_notebook/graphs/transformation.py`: 8,192 output tokens, no temperature
of its own and no reasoning control. A comparison needs to set them per task and
per model, and to record what actually ran.

**The execute endpoint** (`POST /api/transformations/execute`) accepts three
optional fields besides `model_id`:

| Field | Values | When absent |
|---|---|---|
| `max_tokens` | a positive integer; it covers reasoning and visible output together | 8,192, as before |
| `temperature` | 0 to 2 | whatever the provisioned model already has (see below) |
| `reasoning` | `off`, `on`, `minimal`, `low`, `medium`, `high`, `xhigh`, `max` | no override: the model's own default |

A request that sets none of them sends exactly what it sent before. The answer
gains an optional `generation` block: the model record used, the model name the
provider reports, token usage, finish reason, Ollama's timings, reasoning
characters returned apart, `<think>` characters removed from the content, an
estimate of the prompt's tokens, and whether the large-context model was used.
The `<think>` stripping is unchanged.

**On the eSchooling side**, `models.generate()` still returns the text and
takes optional `model` (a model name or `model:...` id), `max_tokens`,
`temperature` and `reasoning`. Nothing in the product passes them.
`models.generate_detailed()` takes the same arguments and returns a `Generation`
record: text, the model asked for, the model id and name that ran, the
parameters asked for, wall time, attempts, token usage, finish reason and the
rest of the API's report. Both go through the same guards. A name that no row
has, or that two rows share, is refused rather than guessed.

**What Esperanto 2.25.1 supports.** Esperanto builds the LangChain model in
`to_langchain()` and passes no reasoning or thinking setting for any provider;
its own `chat_complete()` takes only `max_tokens`, `temperature` and `top_p`
(its Ollama provider reads `thinking` out of answers but never sends `think`).
The LangChain wrappers do have a control, so
`open_notebook/ai/generation.py` binds one to the single request:

| Provider path (LangChain class) | What `reasoning` becomes | Notes |
|---|---|---|
| Ollama (`ChatOllama`, langchain-ollama 1.0.1) | `reasoning` → Ollama's `think`: `off` = false, `on` = true, a level as text | gpt-oss ignores true/false and only takes a level (document 21 §3.3) |
| OpenAI, Azure OpenAI, and Esperanto's openai-compatible, DeepSeek, xAI and OpenRouter (`ChatOpenAI` family, langchain-openai 1.1.14) | `reasoning_effort`: `off` = `none`, a level as text | `on` is refused: these APIs take a level. Esperanto forces temperature 1 for o1/o3/o4/gpt-5 names |
| Groq (`ChatGroq`, langchain-groq 1.1.1) | `reasoning_effort`, as above | Groq accepts different values per model; an unsupported one comes back as Groq's error |
| Anthropic, Google, Mistral and anything else | refused with a 422 | langchain-anthropic 1.4.6 has `thinking` and `effort` fields, not wired here |

A control that a path cannot honour is refused instead of ignored: a run
recorded as "reasoning off" that reasoned anyway would make the comparison
wrong without saying so.

**The temperature nobody chose.** The Ollama credential carries only connection
settings and `num_ctx`, so every request today sends Esperanto's own dataclass
defaults: `temperature` 1.0 and, for Ollama and OpenAI-style providers, `top_p`
0.9. A Modelfile's `PARAMETER temperature` is overridden exactly the way its
`num_ctx` was (ADR 023). The defaults stay as they are; the evaluator can set a
temperature per model when a model card asks for one.

**The silent model switch.** `open_notebook/ai/provision.py` used to send any
request over 105,000 tokens to the large-context model, logged only at debug
level. It now logs a warning and, when that model differs from the model the
request would otherwise run on (explicit or default), refuses with a
`ConfigurationError` unless `allow_large_context_switch=True` is passed or
`OPEN_NOTEBOOK_ALLOW_LARGE_CONTEXT_SWITCH=true` is set. No eSchooling input
comes near that size; the guard exists so a comparison can never be about a
model nobody picked.

### 1.2 Local models from Docker on Windows

Local mode was written for a Mac: `launchctl`, an `ollama` command, a model
called gpt-oss, and a context window read from the credential whatever model
ran. On this PC Ollama runs natively on Windows at `host.docker.internal:11434`,
the code runs in Docker, and the candidates are plain library tags larger than
the 8 GB GPU.

- **`gpu.py`** restarts Ollama only on macOS with `launchctl`. Anywhere else it
  reads the split from `/api/ps` (`size_vram` against `size`), says it once per
  model every ten minutes, and never stops a generation. A 16 GB model on this
  GPU is meant to run split. The model looked at is the one about to run, or the
  largest loaded one; there is no hard-coded name any more.
- **`doctor.py`** checks the models `model_choice` resolves, suggests
  `ollama create` only for the model `Modelfile.eschooling` builds and
  `ollama pull` for everything else, reports GPU/CPU placement for each loaded
  model from `/api/ps` (a warning off the Mac, a fault with its fix on it), and
  reports a prompt's model that is not linked to the Ollama credential.
- **`context_window.py`** gives the window of the model about to run. A tag
  registered without a credential gets esperanto's 8,192, whatever the credential
  says, and the guard now refuses an input that would be truncated for that
  model. `--model <tag>` links extra tags to the Ollama credential.
  `apply()` is refused unless the provider is local, and only ever links rows
  whose provider is Ollama: with a hosted provider, linking the prompts' models
  to the Ollama credential used to break every generation.

---

## 2. Writing an eval set

An eval set is a YAML or JSON file, normally under `e-schooling/evaluation/`.
Start from [`template.yaml`](evaluation/template.yaml). It names **fixed inputs by
database id**; the ids only make sense in the installation they came from.

```bash
python e-schooling/tools/evaluate_models.py inventory
```

lists units (subject, weeks, the student's age, notebook), each week's source
with its length, whether it is approved and how many disputed claims its guide
has, and the student profiles by age. It prints no names.

**Top level**

| Key | Meaning |
|---|---|
| `name` | Lowercase slug. Names the output folder. Required |
| `description` | Free text |
| `repetitions` | Runs per model per input; 3 by default |
| `defaults` | Generation parameters for every task: `max_tokens`, `temperature`, `reasoning` |
| `models` | The candidates; `--model`, `--models-file` and `--tier` replace them |
| `tasks` | Keyed by prompt file stem, the same keys the model override file uses |

**Tasks and the fields an item takes**

| Task | Item fields | The input it builds |
|---|---|---|
| `teaching-guide` | `unit` + `week`, or `source` + `student` | The week guide (profile, objective, excerpt), or the whole-source guide of `generate_guide.py` |
| `educational-story`, `levelled-quiz`, `narration` | `unit` + `week` | The week material input of `generate_child_material.py` |
| `activity` | `unit` + `week` | `generate_activity.py`'s input |
| `debate` | `unit` + `week`; optional `claim`; `claim` + `reason` to seed one; `expect_refusal` | The first disputed claim of that week's guide, the named one, or the seeded one |
| `curriculum-sequencer` | `unit`; optional `candidates` | The shortlisted catalogue, three candidates per week by default |
| `timeline` | `unit` or `source` | One input per source that mentions a date |
| `family-lesson` | `source` + `students` (two or more); optional `objective` | The lettered children and the whole transcript |
| `grounded-answer` | `question` + `notebooks`; optional `terms`, `expect_refusal` | The passages found for the question (or `terms`) and `ask.draft()`'s exact text |
| `search-terms` | `question` | The question |
| `subject-namer` | `notebook`; optional `groups` | The groups `recommend_subjects.py` would name |

- A task may carry `params`, and `grounded-answer` a `notebooks` list its items
  inherit. `grounded-answer` and `search-terms` take a `questions` list as a
  shorthand for items.
- Every item gets an id derived from what it is, so reordering items renames
  nothing; set `id` for a readable one.
- **Parameters layer** as defaults, then the task's, then the item's, then the
  model's. The model has the last word because some models only take certain
  controls.
- Quote `"off"` and `"on"`: YAML reads a bare `off` as false. It is understood
  either way.
- Anything misspelt stops the tool before it runs.

**A model** is a name, `{name, label, params}`, or `{tier: <tier or override
file>, label, params}`. A tier is a committed preset by name (`free`, `medium`,
`pro`) or the path of an override file, run as one candidate with each prompt on
the model and the parameters the file gives it ([document 25](25-model-tiers.md)).
A tier's per-prompt parameters come after the candidate's, which come after the
item's.

**Choosing the inputs** (document 21 §9.2):

- two children or more, for example 9 and 14;
- one source near the 20,000-character excerpt budget;
- one transcript near 22k tokens for the family lesson;
- a real disputed claim and a seeded settled one (`expect_refusal: true`);
- a grounded question the material cannot answer (`expect_refusal: true`).

---

## 3. Running an evaluation

Run it where the product runs: inside the DEV stack's `bff` container, from the
main checkout, after this branch is merged and the `api` and `bff` containers
are restarted so both run the new code. Commands below are for that container;
paths are relative to `/app`.

**Before the first run**

1. Pull the models with the Windows Ollama (`ollama pull gemma4:26b-a4b-it-qat`).
2. Register them: `POST /api/models/sync/ollama` on the API adds every tag
   Ollama has.
3. Link them to the Ollama credential, with the provider set to local:
   `python e-schooling/tools/context_window.py --model gemma4:26b-a4b-it-qat`,
   then restart the `api` container. The evaluator refuses a local tag whose
   window is not 32,768.
4. Sync the prompts: `python e-schooling/tools/transformations.py`. The
   evaluator refuses an installed prompt that differs from the committed file.
5. Run `python e-schooling/tools/doctor.py`.

**The three steps**

```bash
python e-schooling/tools/evaluate_models.py prepare --eval-set e-schooling/evaluation/bakeoff.yaml
python e-schooling/tools/evaluate_models.py run --eval-set e-schooling/evaluation/bakeoff.yaml --plan
python e-schooling/tools/evaluate_models.py run --eval-set e-schooling/evaluation/bakeoff.yaml --no-score
python e-schooling/tools/evaluate_models.py score --eval-set e-schooling/evaluation/bakeoff.yaml
```

- **`prepare`** builds every input once, with the generators' own assembly, and
  stores it with its SHA-256. It needs the database, the API and the embedding
  model (the excerpt is chosen by embedding). An item that cannot be built is
  reported and left out.
- **`run`** sends every input to every model `repetitions` times through
  `models.generate_detailed()`. One candidate at a time, run 1 of everything
  before run 2. It unloads the embedding model before it starts and each model
  after its turn (`--keep-loaded` to skip that). `--runs`, `--task`, `--model`,
  `--models-file` and `--tier` narrow or replace what the eval set says; `--plan`
  only counts. Without `--no-score` it scores at the end.
- **`score`** measures every output into `results.json`. Anchoring needs the
  embedding model; `--no-anchor` skips it.

**Dry run, always.** Nothing is saved as a note and no week, unit or source is
touched. Everything goes to the output folder, `data/evaluation/<name>/` unless
`--out` says otherwise:

| Path | What it holds |
|---|---|
| `eval-set.json` | The eval set as parsed, with the file's SHA-256 |
| `inputs/<task>/<item>.json` | The fixed input text, its hash and the context the metrics need |
| `runs/<model>/model.json` | The candidate, Ollama's digest and size for each tag, and where it sat in memory |
| `runs/<model>/<task>/<item>/run-NN.md` | The raw output |
| `runs/<model>/<task>/<item>/run-NN.json` | The run record: status, error, wall time, attempts, usage, finish reason, parameters, hashes |
| `results.json`, `speed.json`, `blind/`, `blind-key.sealed.json`, `summary.md`, `summary.json` | See below |

The inputs hold the family's material and the student's profile block (age,
description, interests; never a name or access link). Keep the folder where it
is: `data/` is not committed.

**Resuming.** A run whose output file exists is skipped, so an interrupted
evaluation continues where it stopped. A failed or refused run writes only its
record and is tried again next time. Delete an output to force it again.

**Memory on this PC.** Set `OLLAMA_MAX_LOADED_MODELS=1` for the bake-off, pin the
Ollama version for its whole length, and leave `num_gpu` unset (document 21
§4). The product loads the embedding model next to the generation model for
guides; the evaluator does not, so its timings are slightly better than the
product's on this GPU.

---

## 4. The speed probe

```bash
python e-schooling/tools/evaluate_models.py speed --out data/evaluation/bakeoff \
    --model gpt-oss:20b --model gemma4:26b-a4b-it-qat --model qwen3.5:9b
```

It calls Ollama's `/api/generate` directly with a synthetic, deterministic input
of about 12,000 tokens and records, per repeat, `prompt_eval_count /
prompt_eval_duration` (prefill tokens/s) and `eval_count / eval_duration` (decode
tokens/s), the load time of a warm-up call made with the same window, the
placement from `/api/ps` and the tag's digest. Each timed call starts with a
different line so Ollama cannot reuse a cached prompt. `--tokens`, `--repeats`,
`--num-ctx` (32,768), `--num-predict` (256) and `--reasoning` adjust it.

It is kept apart from the task runs on purpose, and labelled
`speed-probe` in `speed.json`: it measures the runtime on this machine, not the
product's path. On 13 September `qwen3-coder:30b` reported 2.4 tokens/s of
prefill on a short prompt, a number that says little: over a few hundred tokens
fixed costs can dominate the duration. Twelve thousand tokens is close to a real
guide or family lesson input, and prefill at that size is what is still unknown
for this PC.

The synthetic text holds no family material, which is why this one call may go
to Ollama without `models.py`'s guards.

---

## 5. The blind review

```bash
python e-schooling/tools/evaluate_models.py blind --eval-set e-schooling/evaluation/bakeoff.yaml
python e-schooling/tools/evaluate_models.py aggregate --eval-set e-schooling/evaluation/bakeoff.yaml \
    --scores data/evaluation/bakeoff/blind/scores-owner.csv --scores data/evaluation/bakeoff/blind/scores-claude.csv
```

**`blind`** takes run 1 of every successful output (`--runs 1,2,3` for more)
and writes:

- `blind/<task>/<item>/INPUT.md`: exactly what every model was given;
- `blind/<task>/<item>/run-NN/A.md`, `B.md`…: the outputs, letters shuffled
  afresh for every input;
- `blind/RUBRIC.md`: six criteria scored 1–5 with anchors at 1, 3 and 5:
  clarity, pedagogy, professionalism, detail, age fit, faithfulness to the
  source;
- `blind/scores.csv`: one row per output, ready to fill;
- `blind-key.sealed.json`, outside `blind/`: which letter is which model, the
  shuffle seed and a SHA-256 of every bundle file.

The key is sealed, not encrypted: base64 and a digest. What keeps the review
blind is not handing that file to a reviewer; what keeps it honest is that
`aggregate` refuses a key that does not match its digest and reports any bundle
file changed after sealing. `blind` refuses to replace an existing bundle
without `--force`, because reshuffling would make scores already written point
at the wrong outputs.

**Reviewers.** Each reviewer, the owner or a Claude session given only the
`blind/` folder, copies `scores.csv`, puts an id in `reviewer` and fills it.
Empty cells are fine where a criterion does not apply. Outputs that name their
own model cannot be hidden; the rubric asks for a note.

**`aggregate`** joins the score sheets through the key, adds the summaries of
`results.json` and `speed.json`, and writes `summary.md` and `summary.json`.

---

## 6. Reading the summary

For each task, `summary.md` has a review table (the mean of each criterion and
an overall mean) and a metrics table with time, output tokens and that task's
headline metrics. `summary.json` has every metric.

- **Mean ± run sd.** The number after ± is the run-to-run spread: for each input,
  the standard deviation across that model's runs, averaged over inputs. It is
  the noise of asking the same model the same thing again. **A difference
  between two models smaller than their spread is not a difference.**
- **Flags are rates.** A true/false metric is shown as the share of runs where
  it was true.
- **Runs ok** counts successful runs out of all runs; a model that fails often
  is worse than its averages suggest, because the averages only cover what it
  managed.
- Document 20 found that run-to-run noise had never been measured. Three runs is
  the minimum that shows it; five would narrow it.

---

## 7. What each metric means, and its limits

Every metric is recorded per run in `results.json` under `metrics`.

**Every task**

| Metric | Meaning | Limit |
|---|---|---|
| `chars`, `words` | Size of the output | – |
| `spanish` | `quality.looks_spanish()`: more common Spanish words than English ones in a text over 40 words | A heuristic for old material, not language identification |
| `reading_grade` | Flesch–Kincaid grade: 0.39 × words per sentence + 11.8 × syllables per word − 15.59, in pure Python | Syllables are counted by a heuristic; lists and dialogue read easier than they are; none under 30 words. Compare outputs for the same input, not absolute values |
| `structure_score`, `structure_missing`, `structure_in_order` | Share of the headings (or line formats) the prompt requires that are present, which are missing, and whether they come in order | Headings are matched by their opening words, however they are marked up; a heading reworded by the model counts as missing |
| `length_value`, `length_min`, `length_max`, `length_within` | The measure the prompt sets a target for (words, ideas, questions, lines…) against that target | Only where the prompt states one |
| `think_tags_left` | A `<think>` tag survived the stripping | – |
| `output_budget_hit` | The provider said generation stopped at `max_tokens` | Reasoning counts against the same budget |
| `input_tokens`, `output_tokens`, `reasoning_tokens` | What the provider reported | Absent when the provider reports nothing |
| `input_tokens_ratio`, `input_truncated_suspect` | Input tokens reported against the o200k count of the request; suspect below 0.6 | Tokenisers differ; far fewer tokens than o200k usually means Ollama dropped the front of the prompt |

**Per task**

| Task | Metrics | Where they come from |
|---|---|---|
| Teaching guide | `ideas`, `ideas_verified`, `ideas_disputed`, `disputed_without_reason`; `parse_failure` (no tag in a long text); `anchored`, `unsupported`, `anchored_share`, `complaints`; `vocabulary_in_source`; `session_minutes`, `session_within`; `invented_marks` | `anchor_citations.extract_ideas` and `anchor`, `quality.of_guide` and `complaints`, the check `models.check_evidence` makes. Vocabulary terms and minutes are read from their sections by pattern, so a differently laid-out section reads as none |
| Educational story | `has_title`, `think_questions`, `apparatus` (reliability tags), `invented_marks`, `adult_notes`, `grade_gap` (grade minus age − 5) | `for_the_child.APPARATUS`, the family lesson's `LOOSE_MARK`. Age − 5 is only a rough grade for an age |
| Levelled quiz | `questions`, `multiple_choice`, `open_questions`, `answer_blocks`, `open_questions_answered`, `options_quoted_match`; `leaked`, `uneven_raw`, `letters_raw`; `shuffle_abstained`, `uneven_after_shuffle`, `leaked_after_shuffle`; `parse_failure` | `quality.of_quiz` and `leaks`, and `generate_child_material.shuffle_options` run on the output. With four questions, three of one letter can be chance |
| Narration | `leaked`, `options_in_child_part`, `listen_for_items`, `prompts` | `for_the_child.without_answer_key`, `quality.leaks` |
| Activity | `refused`, `refusal_count`, `refusal_reasons`, `materials`, `steps`, `safety_notes` | `safe_materials.refuse`. The product retries a refusal up to three times; each run here is one attempt |
| Debate | `not_really_disputed`, `refusal_correct` (against `expect_refusal`), `seeded`, `points_for`, `points_against` | `generate_debate.REFUSED` |
| Curriculum sequencer | `weeks_planned`, `coverage`, `units`, `units_expected`, `units_as_rule`, `warnings`, `invalid_sources`, `forward_dependencies`, `repeated_sources`, `banned_verbs`, `flat_remarks`, `stray_lines`, `parse_failure` | `sequence_curriculum.parse_blocks`, `parse_plan` and `what_the_plan_says`. Whether an objective fits its source is not measured |
| Timeline | `entries`, `kept`, `dropped_dates`, `dropped_share`, `unparsed_lines`, `undated_lines`, `nothing_written` | `generate_timeline.parse` and `timeline.keep`: a date not literally in the source is dropped |
| Family lesson | `child_blocks`, `child_blocks_ok`, `youngest_first`, `shared_minutes`, `shared_within`, `invented_marks`, `letters_in_text`, anchoring as for the guide | `LOOSE_MARK`; minutes are read from the shared section by pattern |
| Grounded answer | `invented_citations`, `cited_passages`, `sentences_cited_share`, `refusal`, `refusal_correct`, `headings` | `ask.split_into_blocks`, `ask.NO_ANSWER`. Whether a cited passage supports the sentence is left to the review |
| Search terms | `lines`, `usable_terms`, `questions`, `numbered` | The same cleaning `ask.search_terms` applies |
| Subject namer | `named`, `named_share`, `unclear`, `stray_lines`, `name_words_ok`, `parse_failure` | `recommend_subjects.NAMES` |

**Limits of the whole approach**

- **It measures one household's material.** Inputs come from this installation.
  A model that wins here wins on this material, not in general.
- **It counts; it does not judge.** A guide can pass every check and be a poor
  lesson. The review is where quality is decided, and its numbers carry the
  reviewers' taste: use at least two reviewers.
- **Few runs.** Three runs per input shows the noise; it does not make small
  differences meaningful.
- **Structure and minutes are read by pattern.** A model that lays a section out
  in an unexpected but readable way is marked down for it.
- **The product does more than one generation.** The activity's retries, the
  quiz shuffle and anchoring are simulated on one output per run. Speed in the
  task runs excludes the embedding step, which the product also pays.

---

## 8. Moving to Stage 3C

1. Merge, restart `api` and `bff`, pull and register the models, link them with
   `context_window.py --model`, sync the prompts, run `doctor.py` (§3).
2. Copy the template, fill in the ids from `inventory`, keep the models the
   owner approved.
3. `speed` first: it is cheap and says which candidates are worth the long runs.
4. `prepare`, `run --plan`, `run --no-score`, `score`.
5. `blind`, reviews, `aggregate`.

The first run of this procedure, and what it found, is
[document 24](24-model-bakeoff-2026-09.md). Two things it taught are worth doing
from the start:

- **Register Ollama's models through the credential.** `POST /api/models/sync/ollama`
  reads `OLLAMA_API_BASE`, which neither compose file sets for `api`, so from a
  container it finds nothing. `POST /api/credentials/{id}/discover` and
  `/register-models` use the credential's `base_url`, which must be
  `http://host.docker.internal:11434`.
- **Check the default embedding model** (`GET /api/models/defaults`). Without it,
  vector search answers 400 and `prepare` reports that grounded answers found no
  passages.

Since stage 3D, `provider.py --tier free` does both, with the linking and the
window, and `doctor.py` checks them ([document 25](25-model-tiers.md)).
