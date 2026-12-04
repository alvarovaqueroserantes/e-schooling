# 11. How it is built

Document 02 described the planned architecture: a fork of Open Notebook with a
layer on top. That is how it turned out, but with a piece that was not in the
plan and ended up being the central one.

---

## The topology

```
The family's browser
     │  HTTPS · its own session, httpOnly cookie
     ▼
plataforma/  (3001)          Next.js 16 — the only public surface
     │  server to server
     ▼
e-schooling/server/  (5056)  the BFF: identity, vocabulary, citations, tasks
     ├──► Open Notebook API (5055)   internal network, password-protected
     └──► SurrealDB (8000)           our own tables
```

And separately, linked from nowhere: the inherited frontend on 3000, which is
the technical panel.

## The piece that was not in the plan: the BFF

The service on port 5056 was born in Phase 5 as the "family panel API". Today it
is the center of the product, and the reason is not a matter of style.

**The inherited API has a single shared password**, sent in the clear as
`Authorization: Bearer`, with no users and no sessions. Its security model does
not allow for multiple users. From that follows something that is not
negotiable: **that API cannot be exposed to a family's browser**. Something has
to sit in front of it.

That something does four jobs:

### 1. It keeps the credential

The inherited API's password is a machine credential: it identifies the
process, not a person. It lives on the server and never reaches the browser.

Without `OPEN_NOTEBOOK_PASSWORD` set, the inherited middleware **switches off
authentication entirely** — anyone who can reach port 5055 can read and delete
all of it — and it is a failure with no symptoms: everything works just as well,
except that it works for anyone. That is why `dev-stack.sh` refuses to start
without it.

### 2. It translates the vocabulary

In a single place, and the proof is in `plataforma/src/lib/api.ts`: its types
are named in the product's words (`Subject`, `Material`, `Document`, `Week`), and
the inherited `notebook` and `source` are left there only in code names — ids,
fields and a citation type.

| Open Notebook | eSchooling |
|---|---|
| notebook | subject |
| source | material |
| insight / transformation | teaching guide · story · quiz |
| note | document |
| embedding, vector search | *(never shows up)* |

### 3. It resolves the citations

`anchor_citations.py` leaves the citation as text: a blockquote line with its
timestamp, because that reads well in any Markdown viewer. To make it
**clickable**, `[12:34]` has to become a link to second 754 of the video, and
that requires knowing the source. That is server work.

### 4. It splits the text into typed blocks

**The frontend does not receive Markdown.** It receives a list of blocks that
are already classified — heading, paragraph, bullet point, citation, table,
"unsupported" warning — and renders them.

Two reasons. The security one: that text was written by a language model, and
turning it into HTML on the client would give it a way to inject markup. And the
maintenance one: a model's output has no stable format, so whoever parses it
needs guards, and one parser with guards is better than five.

---

## Where each thing lives

| | |
|---|---|
| `plataforma/` | The product. Next.js 16, React 19, Tailwind 4. |
| `plataforma/src/i18n/` | The copy. English as the source of truth, Spanish typed against it. |
| `e-schooling/server/app.py` | The BFF routes, identity and the child view. |
| `e-schooling/server/product.py` | The product vocabulary. It knows nothing about FastAPI: it receives the account already identified. |
| `e-schooling/server/ask.py` | Retrieving, and writing answers with their citations. |
| `e-schooling/server/tasks.py` | The queue for long-running processes. |
| `e-schooling/tools/` | The terminal tools. They still work from the command line; the service calls them as functions. |
| `e-schooling/prompts/` | The prompts, versioned. Installed with `tools/transformations.py`. |
| `e-schooling/schema/` | Our own SurrealQL migrations, with their own version table. |
| `tests/eschooling/` | The tests for the guards. |

## Our own tables

Apart from Open Notebook's, which are left untouched:

| Table | What it is for |
|---|---|
| `guardian` | The adult. One per account. |
| `student_profile` | The child: age, how they learn, interests, language, and their access token. |
| `curriculum_unit` | The subject: one notebook, one child, one name, a number of weeks. |
| `curriculum_week` | The week: objective, source, approved, and its three documents. |
| `family_account` | The account: email and password hash. |
| `eschooling_session` | Open sessions, by token hash. Revocable. |
| `eschooling_task` | Long-running processes with their progress. |

---

## How the families were isolated

Each account has its own `guardian`, created at sign-up, and **only sees what is
its own**. This was tested by registering a second family and trying to reach
what belonged to the first: it gets nowhere, neither by listing nor by asking
for it by identifier — subject, week, record, task, child link, approve,
generate, delete: 404 on all of them.

Three details hold that up, and they were decided on purpose:

- **Scope is decided at the top, not at the bottom.** `ask.answer_question()` does not
  accept "unscoped": it always receives the list of notebooks that family can
  read. An optional parameter with a dangerous default is a trap waiting for
  someone not to pass it.
- **The same 404 for "does not exist" as for "is not yours".** Telling them
  apart would confirm that it exists, and a task's title carries the name of
  another family's subject.
- **Identifiers are validated before they are interpolated.** A RecordID is not
  quoted in SurrealQL, so escaping quotes protects against nothing.

## The task queue, and why it is our own

Open Notebook's job system is no use, and it is not a matter of taste:
`GET /api/commands/jobs` **always returns `[]`** — it is an unimplemented stub —
and `DELETE` cancels nothing, it only writes to the log. An interface built on
them would show an empty list and a fake cancellation.

So there is our own table and a single-threaded queue. Single-threaded on
purpose: local models share the GPU, and in parallel they knock each other over.

Progress is reported by whoever knows it. The alternative was for the service to
read the tools' console output and parse it; instead they have an explicit
channel (`tools/progress.py`), and their `main()` is a three-line wrapper around
a callable function.

---

## What was not touched

Not a single inherited file. Not `api/main.py`, not the routers, not the
Transformations engine, not the frontend — which after Phase E was left **byte
for byte identical to upstream**, because what we had added to it was removed as
well.

That is what lets the original project's improvements keep arriving with a
merge.

---

Next: [12. How the material is produced](12-how-the-material-is-produced.md).
The structural decisions, with their reasons, are in [`decisions/`](decisions/).
