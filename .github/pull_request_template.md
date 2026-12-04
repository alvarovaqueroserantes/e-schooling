## Summary

<!-- What this PR changes, in two or three sentences. -->

## Why

<!-- The problem it solves or the decision it implements. Link the plan stage, issue or ADR if there is one. -->

## How it was verified

<!-- Tick what applies and paste the relevant output below each item. -->

- [ ] eSchooling CI is green
- [ ] Tests pass in the container: `docker run --rm -v <worktree>:/app -v /app/.venv eschooling-python:dev python -m pytest tests/eschooling -q`
- [ ] `e-schooling/tools/doctor.py` shows no new failures against the DEV stack
- [ ] UI walkthrough with screenshots (required when `plataforma/` or `e-schooling/server/` changed)

## Risk and rollback

<!-- What could break, who would notice, and how to undo it: revert the merge, restore a backup, re-run a sync. Say so explicitly if a migration or a data change cannot be reverted. -->

## Checklist

- [ ] Every artifact is in English: code, identifiers, comments, docs, UI copy, commit messages and this PR
- [ ] No secrets committed (`.env`, `.env.*`, keys, tokens, backups)
- [ ] `e-schooling/schema/*.surql` filenames untouched: `migrate.py` records applied migrations by filename
- [ ] Prompt `name:` headers in `e-schooling/prompts/*.md` untouched: `transformations.py` keys database rows by name
- [ ] Docs updated where behaviour changed
- [ ] ADR added for structural decisions

## Screenshots

<!-- Before and after, for UI or server changes. Delete this section otherwise. -->
