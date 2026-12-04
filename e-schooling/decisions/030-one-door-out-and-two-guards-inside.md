# 030 — One door out, and two guards inside

**Date:** 2026-09-11 · **Status:** accepted · **Stage:** P1 and P2 of the move

## Context

There were **two paths** to a model, and they did not behave the same.

`generate_guide.execute()` did three things before asking for anything: it
checked that the model was on the GPU, it refused an input that would not fit in
the window, and it retried if the provider answered 502. All three are justified
by measured, documented failures — the window one has its own ADR, 023 — and the
nine tools that generate material went through there.

`ask.run_transformation()`, in `server/ask.py`, did **none of the three**. Same
models, same API, four lines with no guards. And it is the path a family reaches
by typing a question into the box.

In other words: the most exposed path was the least protected, and nothing in the
code said so.

That was already an asymmetry worth closing. What made it urgent is the move off
the laptop: as soon as the provider can be somebody else's API, you have to
decide **what leaves this house**, and a rule on one of two doors is a rule with
a hole next to it.

## Decision

Everything that goes out to a model goes through `e-schooling/tools/models.py`,
with two functions: `generate()` and `embed()`.

`execute()` still exists as a name and delegates. Nine files import it, and
moving nine calls to show how tidy things are is nine chances to get one of them
wrong.

### What it gains

1. **The provider becomes a choice.** `ESCHOOLING_LLM_PROVIDER` decides whether
   the checks that only make sense against Ollama run. Local, they run, because
   they are still correct; hosted, they stand aside, because a GPU check against
   somebody else's endpoint is not wrong: it means nothing.
2. **There is somewhere to put a guard** — the two below.
3. **A failure has one shape.** The retry was tuned to "Ollama restarted and is
   answering 502". A hosted provider answers **429** and usually says in a header
   when to come back; the old loop treated that as fatal and would have thrown
   away the rest of a twelve-week batch over a four-second pause.

### What it deliberately does not decide

**Which model to use.** That lives in each prompt's `model:` header, resolved to
a `transformation` row and from there to a credential. Putting it here as well
would make two sources of truth for a single answer. Switching providers is
editing data, not editing this file — and that is precisely why the provider
switch can be tested on the laptop, with the rollback one variable away.

## The two guards

They protect different things, and they look just alike enough for someone to
delete one believing it duplicates the other. That is why their docstrings say
so.

### `refuse_if_identifying` — on what goes out

The rule: **the material the family owns can go to a model; who it is for
cannot.** Two layers.

**The allow-list**, `SENT` in `generate_guide.profile_block()`. The profile is
built by walking a declared tuple instead of naming fields inside the function.
What that buys is the **direction of failure**: a new column in
`student_profile` — `notes`, `diagnosis`, `legal_name` — is invisible until
someone adds it there on purpose. Silence by default, not a leak by default. It
is the same shape ADR 018 chose for materials, and for the same reason: there is
always one more dangerous thing nobody listed.

**The net underneath**, which is not redundant, because **the name can arrive
through the material and not through the profile**. The question box is used by
a signed-in adult, so the adult types "why does Nora struggle so much with
fractions?" and that sentence goes straight to two transformations. No list of
allowed fields can see that; reading the payload can.

The access token is always looked for, and for another reason: it is the
unauthenticated URL that opens the whole child view. That value in a third
party's logs is the worst outcome available here, and unlike a name it has no
legitimate reason to come anywhere near a prompt.

### `check_evidence` — on whether what came back is worth anything

It replaces what `context_window.fits()` used to guard, and it is **strictly
stronger**.

The window check caught **one cause**: an input too long, which Ollama answers by
throwing away the start of the prompt — the instructions — and returning
plausible text in an invented format, without reliability tags, from which
nothing can be anchored. That failure ran for days.

But truncation is not the only way to get there. A model that formats
differently ends up in the same place. So does a provider that leaves its
reasoning inside the content. And the result is the most dangerous thing this
system knows how to produce: **a complete, plausible, well-written lesson without
a single piece of evidence in it**, saved without an error because everything
downstream treats "zero ideas" as "do nothing".

So the guard moves from the cause to the failure, and stops being something that
has to be revisited every time the provider changes.

It is not applied by default, and that is a decision, not an oversight: a story,
a quiz and a narration **carry no tags, on purpose** — "a story with `[12:04]`
every two sentences is not a story". Only the two places that generate teaching
guides ask for it.

### And a third that guards something else

`check_size` puts a ceiling on the input of a request. **It guards the money, not
the evidence.** Nothing here builds an input that large — the generators trim to
20,000 characters — so it only trips on a loop feeding on its own output, which is
what a bill nobody asked for looks like.

## The failure its own tests found

The net looked for the name as a substring. The girl in the test is called
**Bo**, and "bo" is inside "a·bo·ut": the guard rejected *"The pyramids were
built about 2500 BCE"* — ordinary material, in a household that owns it.

Deployed like that, it would have rejected every guide, and the platform would
have looked broken. **A guard that trips on healthy input is the worst kind of
guard**, because it ends up switched off, and then it is no longer a guard.

It goes by word boundaries, with a two-letter floor underneath, because a
one-letter name matches any stray "A".

## Consequences

- The question path gains three guards it did not have.
- The Ollama checks still exist and are still tested; they only stop running when
  they do not apply.
- `what_went_wrong.py` learns 401 and 429, and **nothing else**: the file lets
  through what it does not recognize precisely because a friendly, wrong message
  is worse than a technical, true one. The others will be added when they are
  seen.
- There is one door this guard does **not** cover, and it is worth saying:
  `ask.py` calls the inherited Open Notebook's `POST /api/search`, which embeds
  the family's question with **its own** credential, outside `models.py`. Either
  those embeddings stay local, or that credential is routed to the same place. It
  is undecided on purpose, and it must not be decided by the chance of which row
  happens to exist.

## Alternatives considered

**Putting the guard in `onclient.post()`.** It is the inherited API's client, and
`POST /api/notes` goes through it too, where the child's name does have to
travel: that is our own database. The boundary is not "goes out over HTTP", it is
"leaves our infrastructure".

**Putting the guard in `profile_block()`.** It is one producer, and there will be
more. The allow-list lives there because that is where what a profile is gets
decided; the net has to sit further down, where there is nobody left after it.

**A cost ceiling as a substitute for the window check.** It was the first idea,
and the wrong one: it guards the money, not the evidence, and it would not have
caught the failure from ADR 023. It has been added anyway, but as a separate
guard with its reason written down, so that it is clear which is which.
