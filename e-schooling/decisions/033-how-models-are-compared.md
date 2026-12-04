# 033 — How models are compared

**Date:** 2026-09-13 · **Status:** accepted · **Stage:** 3A of the hosting, English and models plan

## Context

Document 21 made the case that gpt-oss-20b is now a weak baseline and named a
local shortlist and hosted tiers. Its evidence is public benchmarks, and it says
plainly what that evidence cannot do: none of those benchmarks runs
eSchooling's prompts. The Artificial Analysis index is half agents and coding,
its versions have halved some scores within weeks, and the writing leaderboards
use adult prompts judged by crowds or by a model.

This product's own history adds three things a benchmark does not capture:

- **The failures that matter here are quiet.** A guide with no reliability tags,
  a quiz with its key above the heading, a timeline with a date the source never
  said: each one looks finished (ADR 020, ADR 023).
- **The output budget is shared.** Reasoning and the visible text both come out
  of 8,192 tokens, so a verbose model can lose on a prompt it would win with
  room.
- **Nobody knows how noisy a single run is.** Document 20 tried to measure it
  twice and both attempts failed, so a small difference between two models
  cannot be read today.

And the path a comparison would go through could not set anything per model:
no temperature, no reasoning control, a hard-coded budget, and a silent switch
to another model above 105,000 tokens.

## Decision

Models are compared by **running this product's prompts on this installation's
material, dry, with fixed inputs, several times, and reviewing the outputs
blind.** Public benchmarks choose the shortlist; this decides between its
members. The machinery is `tools/evaluate_models.py`, described in document 23.

### Fixed inputs, built by the product

An eval set names the material by database id. `prepare` builds every input once
with the generators' own assembly, factored into small functions for that, and
stores it with its hash. Every model and every run receives the same bytes.

A comparison where each model got a freshly retrieved excerpt, or different
passages for the same question, would be measuring retrieval as much as the
model.

### The product's own door, and nothing saved

Every request goes through `models.generate_detailed()`, the same door and the
same guards as the product (ADR 030), with the model and the generation
parameters named explicitly. A separate client straight to Ollama or to a
provider would measure a path the product does not use, without the privacy net
and without the window refusal.

Nothing is written back: no note, no week, no source. Outputs are files, which
also makes the evaluation resumable and every output inspectable afterwards.

### Several runs, and the spread reported next to every mean

Three runs per model and input by default. The summary reports, next to each
mean, the run-to-run spread: the standard deviation across one model's runs on
the same input, averaged over inputs. A difference smaller than that is not
treated as a difference.

### The product's checks, reused rather than rewritten

The deterministic metrics are the checks that already guard the product:
anchoring, the quiz leak and shuffle, the safe-materials list, the dropped
timeline dates, invented citation numbers, the debate's refusal, invented
timestamps, the syllabus parser. They are imported, for the reason ADR 020 gave:
a second implementation of a guard measures something that resembles it and
drifts away from it.

Three measurements are new and crude, and are labelled that way: a reading grade
(pure-Python Flesch–Kincaid, no new dependency), structure compliance against
each prompt's headings and line formats, and length against the prompt's own
target.

### A blind review for what counting cannot see

Quality, age fit and faithfulness are judged by reading. The outputs are
shuffled into lettered files per input, with the input beside them, a rubric of
six criteria with anchors at 1, 3 and 5, and a score sheet. The key is sealed
outside the bundle, with a digest, so the aggregator can refuse an edited key and
report outputs changed after sealing.

Reviewers are the owner and Claude sessions that receive only the bundle. Human
and model reviewers are kept as separate `reviewer` ids so their scores can be
compared rather than blended blindly.

### Speed is measured apart

Prefill and decode speed are measured directly against Ollama with a synthetic
input of about 12,000 tokens, apart from the task runs and labelled as such. It
measures the runtime on this PC, which is the largest unknown for the local
tier, and it sends no family material.

### Defaults do not change

The new parameters exist so a comparison can set them. **None of their defaults
moved:** 8,192 output tokens, the temperature the model already gets (Esperanto's
own 1.0 today), and no reasoning override. The product calls `generate()`
exactly as before and sends the same request body.

Two reasons:

1. **A default is a product decision, and this stage produces evidence, not
   decisions.** Changing the budget or the reasoning level for everyone before
   the bake-off would change the baseline the bake-off measures against.
2. **The rollback stays one variable away.** ADR 031 moved the model choice into
   an override file so a tier is data, not code. Per-task parameters will follow
   the same road once the evidence says which, rather than being baked into
   generator code now.

The one behaviour that did change is a refusal: a request that would silently
move to the large-context model is refused unless that switch is allowed. It
cannot fire on eSchooling's inputs, and a comparison that quietly ran on another
model would be worse than none.

## Consequences

- A model is adopted for a task only with this evidence: its metrics and review
  scores against the baseline, with the spread, on this material.
- Run-to-run noise is measured for the first time, so later changes to prompts
  can be judged against it too.
- A reasoning control a provider cannot honour is refused, not ignored; the
  mapping exists for Ollama, OpenAI-style providers and Groq only. Anthropic and
  the others need their own mapping before the pro tier is compared with
  reasoning set.
- The eval set names ids from one database. It travels with the installation,
  not with the code.
- The review costs hours of reading. That is the price of the one judgement the
  rest of the system cannot make.

## Alternatives considered

**Public benchmarks alone.** Rejected as the deciding evidence, kept as the
filter: they are why the shortlist has three models and not thirteen. They do not
run these prompts, these formats or this budget, and several of the failures
above are invisible to them.

**One run per model.** Cheaper, and it is how the provider switch was judged in
document 20. Without the spread, a two-idea difference in anchoring cannot be
told from noise, and the comparison would crown whichever model had the luckier
run.

**Scoring by a model alone (LLM as judge).** Fast and repeatable, and biased
toward outputs that resemble the judge's own style, with no reader who knows what
a nine-year-old can sit through. Claude reviews the same blind bundle as the
owner, as one reviewer among others rather than the verdict.

**Generating through the real generators with saving switched off.** It would
reuse the whole flow, but it rebuilds inputs on every run (retrieval included),
cannot pin a model per call, and a forgotten flag writes into a family's
material. Building the inputs once with the same functions keeps the assembly
without those risks.

**Changing the defaults as part of this stage.** For example a lower reasoning
level for gpt-oss or a larger budget. Rejected for the two reasons above: it
would move the baseline under the comparison meant to justify it.
