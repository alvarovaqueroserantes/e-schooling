# 001 — Where the family interface lives

**Date:** 2026-09-07 · **Status:** accepted · **Stage:** 5

## Context

Stage 5 asks for three things: a panel to manage profiles, a view where the
child sees only what has been approved, and real per-family authentication. It
is the first stage that runs into the rule of not touching the legacy core, so
before writing any code we measured what each option really costs.

### Friction measured, not assumed

Upstream commits over the last six months:

| File | Commits | What it means |
|---|---|---|
| `frontend/src/components/layout/AppSidebar.tsx` | 3 | cheap to touch |
| `api/main.py` | 10 | moderate |
| `frontend/src/lib/locales/es-ES/index.ts` | **28** | expensive, and there are **15 languages** |

The result contradicts the starting intuition: **the problem is not the menu,
it is the translations**. Adding an entry to the sidebar touches a file almost
nobody changes; translating its label means editing fifteen files of about a
thousand lines each that upstream rewrites constantly.

## The deciding argument is not the merge, it is security

Even if the friction were zero, putting the child view inside the adult's
application would be a mistake. That Next.js app gives access to the sources,
the models, the settings and the API keys. Hiding the menu entry does nothing:
the routes are still there, and `/settings/api-keys` is one URL away. A child
with the iPad and a bit of curiosity gets there.

Document 05 asks us to minimize exposure of the minor's data; serving them a
full administration application goes in the opposite direction.

## Decision

**The adult's panel lives inside the legacy Next.js app. The child view lives
outside it.**

- **Family panel**: new routes under `frontend/src/app/(dashboard)/familia/`, <!-- english-guard: allow -->
  which are new files and therefore additive. We accept **one line** in
  `AppSidebar.tsx`, the low-churn file.
- **The text strings are ours**; they do not go through the legacy translation
  system. That avoids the fifteen-language hotspot entirely. If the panel ever
  needs translating, it will be done with a module of our own.
- **Child view**: a separate, read-only surface that serves only approved
  material and exposes no administration route.
- **The API for our tables lives in a service of our own**, not in `api/main.py`.
  Open Notebook's routers are registered by hand —22 explicit calls— so adding
  ours would mean editing that file. Since the child view needs its own server
  anyway, the panel's API is hosted there: one more process, zero legacy Python
  files touched.

## Consequences

- The fork can still be updated with a merge: the only shared file modified in
  the whole stage is one line of `AppSidebar.tsx`.
- A new process appears that `dev-stack.sh` has to start and watch.
- The panel will not be translated automatically into the languages upstream
  supports. It is an accepted cost in exchange for not fighting fifteen files.
- Real authentication is outside this decision and needs one of its own: it is
  the part that truly cannot be solved without replacing a piece of the core.

## Alternatives considered

- **Everything inside the Next.js app.** Truly isolating the child would
  require route and role middleware, which means touching the core anyway, with
  more surface where a gap could be left open.
- **Everything outside.** Zero legacy files touched, but it forces us to rebuild
  from scratch the source and note management the fork already solves.
