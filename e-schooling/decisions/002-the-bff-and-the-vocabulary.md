# 002 — Our own service becomes the BFF, and translates the vocabulary

**Date:** 2026-09-08 · **Status:** accepted · **Stage:** B (our own platform)

## Context

[Decision 001](001-where-the-family-interface-lives.md) created a service of our own on
port 5056 for the family panel and the child view. Stage B needs something more:
**everything** already in the database —96 videos, an 8-week syllabus, guides
with citations anchored to the minute, stories and quizzes— has to be visible in
a product of our own, without going through the legacy frontend.

The question was where to put the missing logic. There were two possible places:
the browser (Next.js calling both APIs) or the 5056 service.

## The deciding constraint

The legacy API has **a single shared password**, sent in the clear as
`Authorization: Bearer`, with no users and no sessions. Today, with no
`OPEN_NOTEBOOK_PASSWORD` set, authentication is switched off entirely.

From that follows something that is not a matter of style: **that password
cannot reach a family's browser**, because the day it is switched on it will be
the same for every family. The only place it can live is the server. That
already forces something to sit in front, and that something is the service
that already exists.

## Decision

The 5056 service goes from “panel API” to **the product's BFF**. The new logic
lives in `e-schooling/server/product.py`, which knows nothing about FastAPI or
cookies: it receives the already identified account and returns data. `app.py`
registers the routes and requires the session.

It does three jobs that would otherwise have to be repeated in every client:

### 1. It translates the vocabulary

| Open Notebook | eSchooling |
|---|---|
| notebook | subject |
| source | material |
| insight / transformation | teaching guide · story · quiz |
| note | document |
| embedding, vector search | *(never appears)* |

It is the cheapest change and the one that most transforms how the product is
perceived, and it happens in a single place. The proof that the translation is
complete is that not one word of the legacy project is left in
`plataforma/src/lib/api.ts`.

### 2. It resolves the citations

`anchor_citations.py` leaves the citation as text: a blockquote line with its
timestamp, because that reads well in any Markdown viewer. To make it
*clickable*, `[12:34]` has to become a link to second 754 of the video, and that
requires knowing the source. It is server work.

Being clickable is not decoration: all of Stage 2 went into getting the model to
stop inventing citations, and the conclusion was to take that task away from it.
Being able to open the video at the exact second is what turns that decision into
something the adult can check.

### 3. It splits the text into typed blocks

The frontend **does not receive Markdown**. It receives a list of blocks that are
already classified —heading, paragraph, bullet point, quote, table, “unsupported”
notice— and paints them.

Two reasons. The first is security: this text was written by a language model,
and converting it to HTML on the client would give it a way to inject markup.
The second is this project's recurring lesson: **a model's output has no stable
format**, so whoever parses it needs guards, and one parser with guards is better
than five.

## What was NOT decided here

- **Isolation between families.** Stage B requires a session on every route and
  checks that each subject belongs to the account's adult, but the link between
  `family_account` and `guardian` is resolved by adopting the only adult there
  is. With two or more, it answers 409 and asks for a choice: that is Stage E.
- **Writing.** Stage B is read-only. Adding material, sequencing, approving and
  generating are Stage C actions, and they need a task table of our own, because
  the legacy job system always returns `[]`.

## Consequences

- A new client (an app, a script) talks to the BFF and gets the product's
  vocabulary without reimplementing anything.
- The legacy frontend stays intact, with no links to it from the product. This
  was checked by switching it off: our own product works fully without it.
- If upstream changes, the BFF touches few endpoints and they are covered by its
  OpenAPI, so breakage is detected on update and in a single place.
