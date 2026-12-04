# eSchooling — what to look at

Everything is up and running. This is the route that shows the whole product in a
few minutes, in the order that makes sense.

## Signing in

**http://localhost:3001**

```
familia@ejemplo.com
cuaderno-sereno
```

I generated the password myself when I closed up security, because nobody had
written down the Phase A one. Change it whenever you like:

```bash
uv run python e-schooling/tools/account.py --email familia@ejemplo.com --change
```

## The walkthrough

**1. The landing page** (before signing in). The pitch is the one from document
01, with no promises of magic: sources you choose, a sequenced syllabus, the data
in your home.

**2. Today.** What is ready for each child and what is waiting for your review.
You will see two weeks waiting for approval: they are real, not an example.

**3. Subjects → Historia antigua y mitología** (ancient history and mythology). <!-- english-guard: allow -->
The channel's 8 weeks, each with its objective and its source. All approved and
with material.

**4. A week → Teaching guide.** This is the heart of the project. Every idea
carries its reliability tag and **its citation with the exact minute**, clickable:
the video opens right where it is said. The model did not write those citations —
the code finds them by semantic similarity, and that is why they are exact.

Switch to **Story** and **Quiz** to see the same thing written for the child.

**5. Ask.** Try “Why were the pyramids not tombs?”. It takes between half a
minute and a minute. Each sentence carries its source as a superscript and, below,
the literal passage with its minute. Also try something the material does not
cover —“What does a giraffe eat?”— and you will see it says so instead of making
it up.

**6. Children.** The profiles, their access links, and deletion with the choice
about the material.

**7. Records.** The activity report, as a download. It is the document that
several US states require showing to an evaluator, and it is built entirely from
data that already exists.

## What the child sees

A direct link, with no session and no menu:

- **Child A (9 years old)** — http://localhost:5056/learn/I5upU_RuWhrQqqqHrglOpDaWwgfLc9mM
- **Child B (14 years old)** — http://localhost:5056/learn/Ridt20c18u2wbu37LNdEMAvZB4_A7Gym

They see only the approved weeks, they do not see the adult's guide, and **they do
not see the quiz answers**.

## The demonstration that says the most

Child B has two subjects. **“Historia antigua (nivel 14)” (ancient history, level
14) shares the 96 sources with Child A's subject**, without having downloaded
anything, and its syllabus is a different one:

| | Week 1 |
|---|---|
| Child A (9) | describe the story and the characters of the Epic of Gilgamesh |
| Child B (14) | compare the visions of humanity in the Aeneid and the Odyssey |

Same material, each sibling at their own level.

## If something is slow

The large model falls back to the CPU when it shares the GPU with the embeddings
model, and “Ask” uses both. If an answer takes minutes instead of seconds:

```bash
./e-schooling/tools/dev-stack.sh gpu
```

## What is NOT done, and why

None of these is an open door; they are missing pieces.

- **Legal review of children's privacy.** It needs a lawyer. It is not code.
- **Verifiable adult consent.** The method that counts as “verifiable” is set by
  the FTC and depends on that review. An “I consent” checkbox today would look
  like compliance without being it.
- **Password reset and email verification.** They need a mail server, which
  would bring an external service into a product whose premise is that the data
  does not leave your machine.
- **Stopping a long task at once.** There is a Stop button, and it stops, but a
  thread cannot be killed: the step in progress finishes first.
- **Voice for those who cannot read yet.** Document 09 considers it cheap
  “because it reuses the TTS already chosen”, but there is no TTS configured.

The first three are what blocks opening this to a family other than yours. It is
written down in `e-schooling/data-retention-policy.md`.

## Commands

```bash
./e-schooling/tools/dev-stack.sh status | stop | start | gpu | logs <service>
uv run pytest tests/eschooling/    # 37 guard tests, 0.2 s
uv run pytest tests/               # those plus the 656 upstream ones
```
