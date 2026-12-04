# Data retention policy

Document 05 asks for it in writing from day one, even if it is informal: not
because it is mandatory today —the use is personal and within the family— but
because going from "just for me" to "a product for other families" should be a
configuration change and not a rebuild. Writing it now costs one page; writing it
after accumulating data about several minors costs much more.

**This is not legal advice.** Before opening the system to any family other than
your own, it needs review by a lawyer specializing in children's and educational
privacy.

## What data exists and where

| Data | Where it lives | Contains data about the minor |
|---|---|---|
| Child's profile | `student_profile` table | name, age, description, interests |
| Access link | `access_token` field | no, but it gives access to their material |
| Syllabus and objectives | `curriculum_week` table | no |
| Guides, stories and quizzes | Open Notebook notes | not directly |
| Source transcripts | `source` table | no |
| Chat conversations | LangGraph's SQLite | whatever was written in them |
| Family accounts | `family_account` table | no; the adult's email and password hash |
| Open sessions | `eschooling_session` table | no; the token hash and the browser's user agent |
| Tasks in progress | `eschooling_task` table | no; the subject's name |

## What leaves the machine

**With the current configuration, nothing.** All the models are local, through
Ollama: neither the transcripts nor the profiles nor the generated material reach
any external provider.

If a cloud provider is ever configured, what would leave is the profile block and
the transcript. **Never the child's name**, by design: the generators build that
block with the age, description, language and interests, and the name is left out
on purpose.

## How long it is kept

- **Profiles**: as long as the adult wants them. They are deleted when the adult
  decides.
- **Generated material** (guides, stories, quizzes, syllabi): indefinitely,
  because it is what feeds the activity record, which several places require to be
  kept. If that stops being the case, it is deleted along with the profile.
- **Access links**: until they are rotated or revoked. Rotating invalidates the
  previous one immediately.
- **Chat conversations**: “Ask” **keeps nothing**. Each question is answered and
  forgotten: there is no history, no thread, no context carried over. The gap that
  remains is the inherited chat, which does keep sessions in SQLite and can only
  be reached from the technical panel.
- **Sessions**: 30 days. Signing out deletes the row, so the session stops working
  instantly; changing the password closes every session of that account.

## How it is deleted

From the Children screen, in one action. It deletes the profile, the child's
subjects with their syllabus, and the guides, stories and quizzes written for that
child.

The material —the videos with their transcripts— **is the family's decision**,
through a checkbox that says how many there are. Both paths cost something, and
that is why the decision is not made for the family: keeping it leaves a notebook
the product no longer knows how to teach, because its subject has disappeared,
and deleting it throws away hours of downloading that cannot be recovered.

## What is already done (Phase E)

1. **Real per-family authentication.** Each account has its own adult and only
   sees what is its own. Verified with two families: the second cannot reach a
   single piece of the first one's data, neither by listing it nor by requesting it
   by identifier.
2. **Complete deletion of a child in one action**, notes included, with the
   decision about the material in the hands of whoever deletes.
3. **The inherited API is no longer open.** Without `OPEN_NOTEBOOK_PASSWORD` its
   middleware disables authentication entirely; it is now mandatory, and startup
   refuses to proceed without it. That credential identifies the process, not a
   person, and it never reaches a family's browser.

## What is still missing before opening this to third parties

1. **Verifiable adult consent**, which COPPA and the GDPR require as soon as the
   data belongs to other families' minors.
2. **Email verification and password reset.** Today a forgotten password is
   changed from the terminal with `e-schooling/tools/account.py`, which works for
   whoever administers their own machine and for nobody else.
3. **Encryption at rest for the database**, if it ever lives on a server and not
   on the family's laptop.
4. **Cleaning up the conversations of the inherited chat**, which keeps storing
   sessions in SQLite even though the product does not use them.

All four are blockers the day a family other than your own uses this. None of
them is an open hole anymore: they are missing pieces, not doors left unlocked.
