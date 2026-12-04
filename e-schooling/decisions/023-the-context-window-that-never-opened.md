# 023 — The context window that never opened

**Date:** 2026-09-09 · **Status:** accepted · **Stage:** cross-cutting

## Context

While verifying web ingestion (ADR 022), it turned out that a 30,000-character
source produced a guide **without a single citation**. Not a few: none, not even
the "no passage supports this" ones. The model returned plausible text in an
invented format and without reliability tags, and since the tags are the only
thing `anchor_citations.extract_ideas()` uses to find ideas, anchoring had
nowhere to start.

It was isolated first: the same happens with a 35,838-character **video** loaded
days earlier, so it was not the new ingestion.

What turned up while looking for the cause is worse than the failure.

`models/Modelfile.eschooling`, then in a folder called `modelos/`, <!-- english-guard: allow -->
declares `PARAMETER num_ctx 16384`, and its own
comment describes this failure precisely: "when that happens the model loses the
structure instructions: it returns a guide with a made-up format and no tags,
and therefore without a single anchored citation. **It fails silently, which is
the worst way to fail.**"

**That fix has never worked.** esperanto sends `num_ctx` on every request:

    # esperanto/providers/llm/ollama.py:118
    options["num_ctx"] = self._config.get("num_ctx", 8192)

and a request option beats a `PARAMETER` in the Modelfile. The model has been
running at **8,192** tokens while the README, document 18 and a docstring said
16k.

Ollama had been saying so in its own log the whole time:

    level=WARN msg="truncating input prompt" limit=8192 prompt=8426 keep=4

`keep=4` is the serious part: four tokens from the start survive, and the start
is where the instructions are.

And there is a third place where the wrong conclusion got written down. The
docstring of `relevant_excerpt()` said: "It is not that the context overflows —
there is room to spare, it is 16,384 tokens — it is that attention to the
instructions dilutes as the input grows". The first half was false. The second
is true, and it is a different thing.

## Decision

### 1. The value goes where esperanto reads it, not where it looks like it should go

`credential.config.num_ctx` (upstream migration 15) reaches
`AIFactory.create_language(config=...)` and from there esperanto.
`tools/context_window.py` sets it.

It takes **two** things, and it is easy to do only one: the value in the
credential, and **the model linked to that credential**. A model without a
credential takes the environment-variable path, where `config` stays empty and
the correct number in the database never reaches any request.
`gpt-oss-eschooling` was not linked, so setting only the value would have looked
done without changing anything.

### 2. It is checked by asking the model, not by assuming the write took effect

That is the lesson of the previous attempt: it was written, it looked right, and
nobody ever asked the model what window it had. `--check` loads the model **the
way esperanto loads it** — with `num_ctx` in the request — and reads `/api/ps`.

That detail cost a false negative while this very tool was being developed:
warming the model *without* the option loads it with the Modelfile's value, and
the check reported "16384, TOO SMALL" against a correctly configured
installation. It was measuring the Modelfile, which is the one number in this
whole business that never mattered.

And it still measures something that really can fail: when there is not enough
memory, Ollama settles for less and does not say so anywhere anybody looks.

### 3. 32,768, measured against this machine

The Modelfile's 16,384 was chosen to cover the longest transcript in the channel
(57,309 characters). The corpus now takes books and whole web pages: the longest
source in this database is an 83,374-character article, which is more than
20,000 tokens on its own.

Measured on a 24 GB M4 Pro: gpt-oss:20b loads at 16.3 GB with a 32,768 window
and stays at 100% GPU right after startup.

And it has a cost worth noting: the KV cache grows with the window, so 32,768
takes about 1.2 GB more than 8,192 under a 20 GB ceiling
(`iogpu.wired_limit_mb`). That brings the model closer to the problem
`dev-stack.sh gpu` already describes: when the language model and the embedding
model are loaded together, the split is recalculated with less free room and the
big one falls back to CPU. It has been seen degrading to 66%/34% during these
tests. `dev-stack.sh gpu` restores it, as always; what is new is that there is
now less headroom before it happens.

### 4. What does not fit is refused before it is sent

`execute()` counts the tokens — with `tiktoken`, which was already a
dependency — and refuses if they do not fit, leaving room for what the model
writes (gpt-oss reasons at length before answering, and that reasoning shares
the window with the input).

It is the rule of document 12 applied one step earlier than usual: **it can be
known in advance**, and knowing it beforehand is better than discovering it
through a guide that cites nothing. Ollama does not refuse: it trims the start
and answers anyway.

### 5. The `relevant_excerpt` budget stays at 20,000, for a different reason

It does not rise with the window. The part of the original observation that
**was** true is the gentle slope: six tags at 14,000 characters and ten at
8,000, both well inside any window. That is attention dilution, and it is real.
The zero-tag cliff was truncation, and that is something else. Now there is a
guard for each.

## Consequences

- Measured, before and after, on the same 35,838-character source that had
  failed twice: **`ideas 0 | anchored 0` → `ideas 5 | anchored 5`**.
- Every source in this database fits now; the longest uses about 21,000 of the
  32,768 tokens.
- `context_window.py --check` exits with code 1 if the window is not the one
  requested, so the next time this breaks there will be something that says so.
- The Modelfile's `PARAMETER` stays, with a warning above it saying it is inert:
  it is still the right thing for `ollama run` outside the product.
- The README, document 18 and the `relevant_excerpt` docstring, which claimed
  16k, have been corrected.
