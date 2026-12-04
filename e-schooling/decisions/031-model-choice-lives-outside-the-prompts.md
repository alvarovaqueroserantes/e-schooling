# 031 — Which model a prompt uses lives outside the prompt

**Date:** 2026-09-13 · **Status:** accepted · **Stage:** 0.3 of the hosting, English and models plan

## Context

Every prompt in `e-schooling/prompts/` names its model in a `model:` header, and
ADR 030 settled that this header, not `models.py`, is where that answer lives.

That held while there was one machine and one provider. P3 added a second
provider, and `tools/provider.py` implemented the switch by **rewriting the
header of all twelve tracked prompt files**. The switch worked, and it left a
side effect that nothing reported: from that moment the checkout carried twelve
modified files that were not a change to the product, only this machine's
configuration.

Three things made that untenable:

1. **Branch work.** Twelve dirty files ride along every checkout and every pull,
   and any branch that edits a prompt collides with them.
2. **Worktrees and images see a different truth.** A clean worktree or a Docker
   image built from git gets the committed header, not the provider this machine
   actually runs, and nothing says so.
3. **What comes next needs more than one answer per machine.** The plan moves to
   local models with free, medium and pro tiers, where different tasks can use
   different models. A single header per prompt, rewritten in place, cannot hold
   that without turning every tier switch into a twelve-file diff.

## Decision

The `model:` header stays, as the **committed default**: the local model, the one
a fresh clone runs.

This machine's choice lives in a **local override file**, gitignored and
optional: `e-schooling/model-overrides.local.json`, or wherever
`ESCHOOLING_MODEL_OVERRIDES` points.

```json
{"default": "openai/gpt-oss-20b", "prompts": {"teaching-guide": "<model>"}}
```

`e-schooling/tools/model_choice.py` is the only place that combines the two. For
each prompt, the first of these that says something wins:

1. its entry under `prompts`, keyed by **file stem**,
2. the file's `default`,
3. the prompt's own `model:` header.

`transformations.py`, `context_window.py` and `provider.py` ask `model_choice`
and never read the header on their own. Switching `provider.py` to a hosted
provider writes the `default`; switching back to local removes it, so the
rollback is still one command and still lands on the headers.

## Why these details

- **Keyed by file stem, not by `name:`.** The `name:` header is the key of the
  transformation rows in the database. Using it here as well would make renaming
  a transformation silently orphan an override.
- **A broken file stops the tool.** An unknown key, an unknown prompt stem or a
  malformed file raises with a message instead of being skipped. A misspelt stem
  that did nothing would leave material coming from a model nobody chose.
- **Kept out of images.** `*.local.json` is in `.dockerignore` as well as
  `.gitignore`: an image built for another machine must not inherit this one's
  provider.
- **No reinstall on adoption.** Transformation rows store the resolved
  `model_id`, so moving an existing switch from the headers into the file changes
  nothing in the database.

## Consequences

- `git status` stays clean across provider switches, and the tracked prompts are
  source again.
- Tiers (stage 3D) become presets written into this file, not edits to the
  prompts.
- A machine can now differ from the committed default without that being
  visible in git. `provider.py --show` compensates: it prints the model of every
  prompt, where each one comes from, and the path of the override file it read.
- Inside Docker the override path is a container path. A Windows path in `.env`
  would silently mean "no override"; `--show` shows the path it resolved.
