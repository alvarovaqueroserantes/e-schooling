# 24. The September 2026 model bake-off: which local model writes each document

**Date:** 14 September 2026 · **Stage:** 3C of the hosting, English and models plan ·
**Status:** results; the free-tier routing below waits for the owner's approval

This is the first measured comparison of models on eSchooling's own tasks, run with the
evaluator of [document 23](23-model-evaluation.md) on the shortlist of
[document 21](21-model-landscape-2026-09.md). Everything ran on this PC, on DEV material,
as a dry run: nothing was saved as a note.

---

## 1. Summary

**Recommendation for the free tier: one model, `gemma4:26b-a4b-it-qat`, for every task, with
reasoning switched on for four of them.**

| | gpt-oss:20b, medium reasoning (today) | gemma4:26b-a4b, recommended routing |
|---|---|---|
| Blind review, 12 tasks (1–5) | 3.50 | 3.97 with reasoning off everywhere; higher with it on where §6 turns it on |
| Tasks it wins or ties in review | 4 of 12 | 8 of 12 off; 5 of 5 on |
| Teaching guide | 105 s, about 6 timestamps a guide that it was told not to write | 115 s, none |
| Debate on a settled claim | refused correctly 2 of 3, and wrongly refused a real debate 1 of 3 | refused correctly 3 of 3, no wrong refusals |
| Short tasks (story, timeline, answers…) | 7–52 s | 2–24 s |

- **Why one model.** This GPU has 8 GB. Loading a model costs 15–46 s, and the embedding model
  shares the card. One model per task would spend that on every switch.
- **What it costs.** Two documents get slower: the levelled quiz (about 4 minutes instead of
  1.6) and the family lesson (about 3.5 minutes instead of 1). The reviews say they are also the
  two that improve most.
- **What is not decided here.** Medium and pro tiers stay as recommended in document 21 and are
  not activated. Presets and per-task parameters are stage 3D.

The comparison also found two product bugs and a data problem larger than any difference
between models (§7): the activity safety check refused every activity, and 53 of 115 stored
transcripts contain Whisper repetition loops.

---

## 2. What was compared

**Five configurations**, all local through Ollama 0.32.15, each on 19 fixed inputs, three runs
each: **285 runs, 283 completed.**

| Label | Model | Reasoning | Why it is here |
|---|---|---|---|
| `gpt-oss-20b-medium` | `gpt-oss:20b` (MXFP4, 13 GB) | medium, gpt-oss's default | Baseline: today's model, at the level the product sends implicitly |
| `gpt-oss-20b-low` | `gpt-oss:20b` | low | Whether its reliability survives a shorter reasoning budget |
| `gemma4-26b-a4b-off` | `gemma4:26b-a4b-it-qat` (15 GB) | off | Primary challenger (document 21 §4) |
| `gemma4-26b-a4b-on` | `gemma4:26b-a4b-it-qat` | on | Added after the first pass: gemma4 off argued a debate about a settled fact |
| `qwen3.5-9b-off` | `qwen3.5:9b` (6.6 GB) | off | Fast small model, nearly all on the GPU |

**Not compared:**
- **Groq `openai/gpt-oss-20b`.** Hosted generation for DEV was paused on 13 September for privacy.
- **`qwen3.6:35b`.** It needs RAM freed from Docker's WSL VM, which is the owner's call.
- **`muse-glimmer:30b`.** Optional, and estimated at 8–15 minutes a guide.

**Settings for every run:** the committed prompts, installed and checked; `max_tokens` 8,192; a
32,768-token context window, confirmed by loading each model; the Esperanto defaults
(temperature 1.0, top_p 0.9).

**The inputs** (`e-schooling/evaluation/bakeoff-2026-09.yaml`):
- two children, aged 9 and 14, each with the unit written for them;
- week excerpts cut to the 20,000-character budget;
- the longest transcript in the database for the family lesson;
- a real disputed claim and a settled claim seeded from its source for the debate;
- a question the material cannot answer for the grounded answer.

The DEV corpus is opinionated history lectures, so disputed and speculative claims are
everywhere. That is a hard test of faithfulness.

**Two inputs were worse than they looked** (§7.2): the family-lesson transcript is 6,152
characters of speech and 51,157 of one repeated phrase, and the age-9 excerpt ends in another
loop. Every model got the same text, so the comparison stays fair. Absolute quality on those two
inputs is lower than it would be on clean material.

---

## 3. Speed on this PC

**Speed probe:** a synthetic ~11,300-token input, 32,768 context, two repeats (`speed.json`).

| Model | Prefill tok/s | Decode tok/s | Load | Placement |
|---|---|---|---|---|
| gpt-oss:20b | 1,342–1,349 | 28.0–29.1 | 29 s | 41% GPU / 59% CPU (5.4 of 13.1 GB in VRAM) |
| gemma4:26b-a4b-it-qat | 631–939 | 27.0–27.2 | 46 s | 31% GPU / 69% CPU (4.5 of 14.7 GB) |
| qwen3.5:9b | 796–1,432 | 24.7–25.2 | 15 s | 79% GPU / 21% CPU (5.0 of 6.4 GB) |

The three decode within 20% of each other, so wall time is decided by how many tokens a
configuration writes, and reasoning tokens count.

**Wall time per document** (mean of the runs, seconds):

| Task | gpt-oss medium | gpt-oss low | gemma4 off | gemma4 on | qwen3.5 off |
|---|---|---|---|---|---|
| Teaching guide | 105 | 43 | 40 | 115 | 47 |
| Levelled quiz | 99 | 19 | 24 | 235 | 21 |
| Activity | 93 | 14 | 12 | 185 | 10 |
| Family lesson | 53 | 25 | 22 | 202 | 30 |
| Curriculum sequencer | 52 | 13 | 8 | 200 | 11 |
| Debate | 51 | 16 | 26 | 85 | 26 |
| Educational story | 44 | 26 | 24 | 78 | 28 |
| Narration | 33 | 8 | 10 | 139 | 4 |
| Timeline | 24 | 6 | 4 | 45 | 3 |
| Subject namer | 24 | 5 | 3 | 68 | 2 |
| Grounded answer | 15 | 5 | 5 | 49 | 4 |
| Search terms | 7 | 2 | 2 | 15 | 1 |

---

## 4. Quality: two blind reviews

Outputs were anonymised and shuffled per input (`evaluate_models.py blind`) and scored against
the six-criterion rubric (clarity, pedagogy, professionalism, detail, age fit, faithfulness).
Each round used fresh reviewers who saw only the bundle and the prompts. Only run 1 of each
configuration was reviewed; the automatic metrics in §5 cover all three runs.

### 4.1 Round 1: three configurations, all twelve tasks (57 outputs)

| Task | gpt-oss medium | gemma4 off | qwen3.5 off |
|---|---|---|---|
| Teaching guide | 3.08 | **3.92** | 3.08 |
| Family lesson | 2.83 | **4.00** | 3.00 |
| Educational story | 2.42 | **4.25** | 2.67 |
| Levelled quiz | 2.50 | **3.33** | 2.75 |
| Narration | 3.17 | **3.83** | 2.17 |
| Activity | **3.33** | 3.00 | 2.00 |
| Debate | **4.33** | 3.67 | 2.25 |
| Curriculum sequencer | **3.67** | **3.67** | 2.67 |
| Timeline | 3.70 | **4.60** | 3.90 |
| Grounded answer | 3.67 | 4.04 | **4.08** |
| Search terms | 4.67 | **5.00** | 4.67 |
| Subject namer | **4.67** | 4.33 | 2.67 |
| **Mean** | **3.50** | **3.97** | **2.99** |

### 4.2 Round 2: five configurations, the five tasks where reasoning could matter (40 outputs)

| Task | gpt-oss medium | gpt-oss low | gemma4 off | gemma4 on | qwen3.5 off |
|---|---|---|---|---|---|
| Teaching guide | 2.67 | 2.83 | 3.83 | **4.25** | 3.00 |
| Levelled quiz | 2.67 | 2.67 | 3.33 | **4.75** | 2.42 |
| Debate | **4.50** | 3.42 | 3.75 | **4.50** | 2.33 |
| Family lesson | 2.50 | 2.67 | 3.33 | **3.83** | 2.67 |
| Narration | 3.00 | 3.00 | **3.83** | **3.83** | 2.00 |

**The two rounds agree** wherever they overlap:
- gemma4 is ahead of gpt-oss on the guide, the quiz, the family lesson and the narration;
- gpt-oss is ahead of gemma4 with reasoning off on the debate;
- qwen3.5 is last on every strict format.

### 4.3 What the reviewers kept pointing at

The keys were unsealed only after both rounds were scored. A pattern counts here only when the
same configuration showed it in both rounds, or in the metrics as well.

- **gpt-oss, medium:**
  - wrote timestamps into guides although the prompt forbids it, copied from the input (§5);
  - tagged every idea of the age-9 guide `[VERIFIED]`, including the speaker's speculation;
  - in the age-9 quiz, its options repeated the answers word for word;
  - in the family lesson, it retold the talk and reversed the speaker's cause and effect;
  - used British spelling in the debate.
  - Its debate refusals were right.
- **gemma4, reasoning off:**
  - cleanest writer;
  - argued a debate about the settled claim;
  - gave the family lesson no minutes;
  - left the answers section out of the age-9 quiz;
  - put some guide tags the wrong way round (a plain fact disputed, a speculation verified).
- **gemma4, reasoning on:**
  - top-rated guides and quizzes in round 2, and the best-argued refusal of the settled claim;
  - its reviewed family lesson still had no minutes;
  - its failures elsewhere were budget failures, not writing failures (§5).
- **qwen3.5:**
  - contradicted the source in the age-14 guide and tagged the contradiction `[VERIFIED]`, with
    timestamps the source does not have;
  - copied the prompt's own examples into quizzes ("bread and beer", "king of Uruk");
  - wrote narrations without their adult sections;
  - planned five weeks for a three-week unit, invented a date in a timeline, and wrote subject
    names over the word limit.
- **gpt-oss, low:**
  - guides with no disputed tags and "No warnings";
  - timestamps the source does not have;
  - one family lesson planned for 91 minutes.

---

## 5. What the automatic metrics add

Means over three runs, from `results.json` (document 23 §7 defines every metric).

| Signal | gpt-oss medium | gpt-oss low | gemma4 off | gemma4 on | qwen3.5 off |
|---|---|---|---|---|---|
| Debate: settled claim refused (correct) | 2/3 | 2/3 | 0/3 | **3/3** | 0/3 |
| Debate: real claim refused (wrong) | 1/3 | 1/3 | 0/3 | **0/3** | 0/3 |
| Guide: session within the child's minutes | 40% | 33% | 83% | **100%** | 50% |
| Guide: timestamps written by the model, per guide | 6.2 | 4.3 | **0** | **0** | 1.3 |
| Guide: ideas anchored in the source | 100% | 100% | 100% | 100% | 100% |
| Quiz: structure score | **1.00** | 0.88 | 0.75 | 0.79 | 0.25 |
| Narration: structure score | 0.67 | 0.22 | 0.78 | **1.00** | 0.00 |
| Family lesson: runs stating the shared minutes within the youngest's limit | **3/3** | 0/3 (45 and 91 min) | 0/3 | 1/3 | 0/3 |
| Activity: refused by the safety check (fixed checker, §7.1) | 0/3 | 1/3 (scissors) | 0/3 | 1/3 (empty) | 2/3 (clay; cutting) |

**Timestamps.** gpt-oss's timestamps are copied from the input, not invented: every one checked
was in the excerpt. qwen3.5 wrote two that were not. The prompt forbids both, because the
product adds citations itself.

**Reasoning and the output budget.** With reasoning on, gemma4 wrote up to:

| Task | Most tokens seen |
|---|---|
| Activity | 8,192 (the whole budget), once |
| Levelled quiz | 8,192 (the whole budget), once |
| Family lesson | 6,373 |
| Curriculum sequencer | 6,319 |
| Narration | 5,780 |
| Teaching guide | 4,085 |
| Debate | 3,611 |

Twice, the reasoning used the entire budget and the document came back empty: one activity and
one quiz. Those are the two failed runs of the 285. The routing in §6 raises the budget where
reasoning is on and the documents are long.

---

## 6. Recommended free-tier routing

All tasks on `gemma4:26b-a4b-it-qat`:

| Task | Reasoning | `max_tokens` | Expected time here | Evidence |
|---|---|---|---|---|
| Teaching guide | **on** | 8,192 | ~2 min | Review 4.25 vs 3.83 off; minutes within the limit 6/6; no timestamps; most tokens 4,085 |
| Debate | **on** | 8,192 | ~1.5 min | Review 4.50; settled claim refused 3/3, real one never refused; most tokens 3,611 |
| Levelled quiz | **on** | **16,384** | ~4 min | Review 4.75 vs 3.33 off; one run of six ran out of 8,192 |
| Family lesson | **on** | **12,288** | ~3.5 min | Review 3.83 vs 3.33 off, but the least certain choice: minutes stated in 1 of 3 runs (gpt-oss 3 of 3, and a prompt fix for 3E); most tokens 6,373. Falls back to off if 3D's confirmation shows no gain |
| Educational story | off | 8,192 | ~25 s | Round-1 best, 4.25 |
| Narration | off | 8,192 | ~10 s | Tied with reasoning on (3.83), 14× faster |
| Activity | off | 8,192 | ~12 s | 3.00 against gpt-oss's 3.33 on one sample each, 8× faster; none refused. With reasoning on, one run of three was empty |
| Timeline | off | 8,192 | ~4 s | Round-1 best, 4.60; no dates dropped |
| Curriculum sequencer | off | 8,192 | ~8 s | Tied with gpt-oss (3.67); valid plans 3/3 |
| Grounded answer | off | 8,192 | ~5 s | 4.04, level with qwen3.5 (4.08); refusal correct 3/3; no invented citations |
| Search terms | off | 8,192 | ~2 s | 5.00 |
| Subject namer | off | 8,192 | ~3 s | 4.33 against gpt-oss's 4.67 on one sample each; names within the word limit |

### 6.1 Prompts added after the original comparison

The bake-off above measured the original twelve tasks. The learning consultant and learning
brief were added later, followed by source fit. They have not been measured in that comparison;
all three use the free tier's default model with reasoning off and 8,192 output tokens until a
separate evaluation records results.

| Prompt | Model | Reasoning | Output tokens | Evidence |
|---|---|---|---:|---|
| Learning consultant | `gemma4:26b-a4b-it-qat` | off | 8,192 | Default routing; not measured in the original bake-off |
| Learning brief | `gemma4:26b-a4b-it-qat` | off | 8,192 | Default routing; not measured in the original bake-off |
| Source fit | `gemma4:26b-a4b-it-qat` | off | 8,192 | Default routing; not measured in the original bake-off |

**Two settings are new and not yet measured.** The quiz at 16,384 tokens and the family lesson
at 12,288 have not run. Stage 3D confirms both with three runs before the tier is switched on.
The context allows them: a quiz input is about 6,000 tokens and a family lesson at most about
15,000, against a 32,768 window.

**Update, 14 September 2026:** stage 3D ran the whole tier on the cleaned transcripts. It
completed 57 of 57 runs with no empty output; one quiz used 8,321 tokens. Results are in
[document 25](25-model-tiers.md) §2.1.

**Where gpt-oss would still be the better choice:** none of the twelve tasks by this evidence.
It has measurable strengths:

- the quiz's structure score;
- the family lesson's minutes, 3 of 3;
- slightly better reviews for the activity and the subject namer.

They are small against its review scores on the same tasks and against its speed, and the
activity and namer differences rest on one output per model. The family lesson's minutes are a
prompt matter for 3E.

---

## 7. Found along the way

### 7.1 The activity safety check refused every activity (#61)

All nine activities of the first pass were refused, from every model, and none asked for
anything unsafe. The causes:

- the prompt says "say how many", but "4 buttons" was refused because only "button" is listed;
- the prompt says "one thing per line", but a list without bullets was refused;
- a `---` rule under the list was read as a material;
- "matches each god" was read as fire.

The product retries an activity three times and then saves nothing, so this feature was very
likely producing nothing. The fix also closes two gaps that the looser parsing would have
opened: "clay" hidden in a comma-separated line, and "cut a small window" with no blade named.
Rechecked on all fifteen activities of the comparison, every refusal left is real.

### 7.2 Whisper repetition loops in stored transcripts (#63)

A read-only dry run over DEV found:

- **53 of 115 transcripts** with loops;
- **309,788 of 2,238,012 characters (13.8%)**.

The worst is the family-lesson input above. The loops waste the context window, pollute search,
and reach children's material. #63 cuts them at ingestion, turns off faster-whisper's
`condition_on_previous_text`, turns on its VAD filter, and adds `clean_transcripts.py` for the
stored ones. That tool is a dry run by default and applies only after a checked backup.

**After the cleanup,** the guide, quiz and family lesson should be run again on the chosen
routing, so the numbers above can be compared on clean inputs.

### 7.3 The evaluator (this branch)

- **Empty output.** A run whose output is empty (budget spent on reasoning) is now a failed run,
  not an ok document inside the averages.
- **Partial rescoring.** `score --task` now keeps the other tasks' results instead of rewriting
  `results.json` with one task.
- **Family lesson complaint.** It is no longer blamed for missing `[VERIFIED]` / `[DISPUTED]`
  tags that its prompt does not ask for.

### 7.4 Prompt problems for stage 3E

Seen by the reviewers, across models:
- **Quiz:** options put in quotation marks; streaks of one correct letter; the prompt's own
  examples copied into questions; eight questions instead of six.
- **Narration:** the child's prompt names the answers; the adult sections are left out.
- **Guide:** speculative claims tagged `[VERIFIED]`; plain facts tagged `[DISPUTED]`;
  timestamps written anyway.
- **Family lesson:** the shared part's minutes left out by every configuration but gpt-oss
  medium.
- **Debate:** British spelling where US English is asked for.

**Update, 14 September 2026: stage 3E.** The seven prompts behind these problems were revised and
measured on the free tier. The eval set is
[`prompt-quality-2026-09.yaml`](evaluation/prompt-quality-2026-09.yaml): the same 10 inputs as the
tier's confirmation run, copied byte for byte, three runs each. All 30 runs completed.

| Measure | Before | After |
|---|---|---|
| Family lesson: children labelled with their letters | 1/3 | **3/3** |
| Levelled quiz: uneven correct letters | 17% | **0%** |
| Levelled quiz: options quoted word for word in the answers | 96% | **100%** |
| Teaching guide: ideas tagged verified / disputed | 5.0 / 2.5 | **3.5 / 4.2** |
| Activity: refused by the safety check | 1/3 | **0/3** |
| Subject namer: names within the word limit | 78% | **100%** |

- **Teaching guide:** the tags now separate plain facts from the speaker's frameworks and
  interpretations, which carry a reason.
- **Unchanged:** the quiz, narration and guide structure (1.00), the debate refusals (settled claim
  3/3, no wrong refusal), no timestamps, and the minutes within the youngest child's limit.
- **Output budget:** quizzes used up to 10,707 of their 16,384 tokens, so 8,192 would have cut two
  of the six.
- **Found by measuring:** the first revision of the activity prompt made the model head its last
  section "What you shows" in 3 runs of 3, and one activity still cut paper. The prompt now lists
  the three headings word for word and says paper is folded or torn. Measured again, the activity
  had the right headings and no refusal in 3 runs of 3.

---

## 8. Limits

- **Reviewers.** One reviewer family (Claude), in two independent rounds that agree. Document 23
  asks for two reviewers; the owner's reading of the child-facing documents would be the second.
  `blind/` holds the round-2 bundle and `review-round-1/` the first.
- **Samples.** One reviewed output per configuration and input. A difference smaller than about
  half a point on one task is not a finding.
- **Material.** One household's material: DEV's lecture transcripts, many with loops. The
  English demo corpus of stage 4 may rank differently on the child-facing documents.
- **Machine.** One PC, one Ollama version (0.32.15), `num_gpu` unset, temperatures not logged.
- **Metrics.** Structure and minutes are read by pattern (document 23 §7).

---

## 9. Next

1. 🚦 **Approve the free-tier routing** in §6, or change it.
2. **Merge the fixes** (#60, then #63; #61; #62), and clean DEV's stored transcripts with
   `clean_transcripts.py`. That waits for your go-ahead, after `backup.py`.
3. **Stage 3D, `feat/model-tiers`:**
   - presets free/medium/pro × task, carrying the reasoning and `max_tokens` per task;
   - a confirmation run of the quiz and the family lesson at the raised budgets, on the cleaned
     transcripts;
   - the free tier switched on in DEV;
   - the same setup documented for LIVE.
4. **Stage 3E:** the prompt problems of §7.4, measured against these results.

---

## 10. Reproducing it

The DEV stack must be running, with the models registered and linked (document 23 §3). Run
inside `eschooling-bff-1`:

```bash
python e-schooling/tools/evaluate_models.py speed --out data/evaluation/bakeoff-2026-09 \
    --model gpt-oss:20b --model gemma4:26b-a4b-it-qat --model qwen3.5:9b
python e-schooling/tools/evaluate_models.py prepare --eval-set e-schooling/evaluation/bakeoff-2026-09.yaml
python e-schooling/tools/evaluate_models.py run --eval-set e-schooling/evaluation/bakeoff-2026-09.yaml
python e-schooling/tools/evaluate_models.py run --eval-set e-schooling/evaluation/bakeoff-2026-09.yaml \
    --models-file e-schooling/evaluation/bakeoff-2026-09-arms.yaml
python e-schooling/tools/evaluate_models.py score --eval-set e-schooling/evaluation/bakeoff-2026-09.yaml
python e-schooling/tools/evaluate_models.py blind --eval-set e-schooling/evaluation/bakeoff-2026-09.yaml \
    --task debate --task teaching-guide --task family-lesson --task levelled-quiz --task narration
python e-schooling/tools/evaluate_models.py aggregate --eval-set e-schooling/evaluation/bakeoff-2026-09.yaml \
    --scores data/evaluation/bakeoff-2026-09/scores-claude-r2.csv
```

The input ids only exist in this installation's DEV database. The outputs, scores and keys stay
in `data/evaluation/bakeoff-2026-09/`, which is not committed: it holds family material.
