# 13. What it cost to learn

The dead ends, so nobody repeats them. They are here because a project that only
documents what it got right teaches half the lesson.

---

## Citations: five attempts before giving up

Asking the model to cite seemed the obvious thing. It does not work, and it fails
in ways that get harder and harder to detect:

1. **v1** — it cited, but the next marker instead of the previous one.
   Systematic, not random.
2. **v2** — it was told explicitly "the previous marker". No change.
3. **v3** — with the guide in Spanish and the source in English, **it translated
   the quotes and presented them as verbatim**. Sentences that did not exist
   anywhere, quotation marks and all. This is the dangerous failure: it looks
   correct.
4. **v4** — a reminder at the end of the prompt. It improved and kept failing.
5. **v5** — the task was taken away from it.

**The lesson**: when a model has to do a mechanical, verifiable task, you do not
ask it — you do it in code. The citation became exact by construction, and
fabrication detection came along as a bonus.

## YouTube: it was not a rate limit, it was a quota

First batch: 12 videos with 1 second between requests → IP block.

The natural diagnosis: go slower. Second batch: **25 seconds** between requests
→ blocked after 10.

It was not a rate limit but a **total quota**. Spacing the requests out does not
help; it only takes longer to end up in the same place. The way out was to stop
asking YouTube for anything: download the audio and transcribe it locally with
Whisper, which also gives better text — correct punctuation, no filler words —
and handles the videos with no subtitles.

## The GPU ceiling: two steps, and one is not enough

`gpt-oss:20b` was running 73% on CPU. Forty minutes per guide, and 2 out of 4
failed with a `502` that explained nothing.

**First hypothesis, wrong:** not enough RAM. The frontend was shut down to free
some. Zero effect.

**The real cause:** macOS was not giving it enough GPU memory. And the fix takes
**two** steps:

```bash
sudo sysctl iogpu.wired_limit_mb=20480          # 20 GB of 24
launchctl kickstart -k "gui/$(id -u)/com.ollama.ollama"
```

Restarting Ollama is essential: it works out its GPU budget at startup, so
without the restart the setting has no effect.

| | Before | After |
|---|---|---|
| Split | 73% CPU / 27% GPU | **100% GPU** |
| Time per guide | ~40 min | **1.9 min** |
| Failures | 2 of 4 | **0** |

**And it has to be watched.** Ollama restarts on its own every so often and
recalculates the budget from the memory that is free *at that instant*: if that
happens under load, it comes back degraded without warning. It happened three
times in one afternoon.

The second trigger was found in Phase D: when the language model and the
embedding model are loaded together, the split is recalculated with less free
room. **"Ask" uses both in the same request**, so it triggers this every time.

There is a command so you do not have to diagnose it by hand:
`dev-stack.sh gpu`.

## I reported a problem that did not exist

Reviewing 8 quizzes, I said that **14 questions were inconsistent**. It was not
true.

My check required the answer to repeat the option's text word for word, and the
model paraphrases it. The code was fine; the check was wrong.

**The lesson**: before reporting a failure, check that the check is correct. A
false positive with concrete numbers sounds far more credible than a real
failure.

## I corrupted the quizzes with an improvement

Shuffling the options was a good idea. The implementation reordered them without
being able to update the answer letter when a format was not covered by the
regular expression. The result: quizzes where the correct answer pointed at
something else. No errors, no warnings.

That is where the rule that governs the whole project comes from: **a
transformation that cannot verify its result abstains**.

## Three leaks that only showed up when someone looked for them (Phase E)

A second family was registered **before** fixing anything, to see what it could
reach:

1. `GET /api/familia/resumen` answered **200 with no header at all** and dumped <!-- english-guard: allow -->
   every adult, every child with name and age, and their subjects. Five
   endpoints like that, including one that minted any child's access link on
   request.
2. **The new account took over the first one's children.** `guardian_of()`,
   then called `guardian_de()`, adopted the only adult there was, as a bridge
   while there was only one family. With one family already inside, the new
   account ended up *linked* to that adult: it did not just read the children,
   it became their owner.
3. **Ask read anyone's material.** A `notebook_id=None` that meant "across
   everything on the machine". The least visible leak: there is no list to be
   suspicious of, just an answer that looks normal.

**The lesson**: a bridge that depends on an assumption ("there is only one
family") has to be removed the day the assumption stops being true, and the only
way to remember is to test it.

## The child could see the quiz answers

During phases B and C, the whole answer sheet reached the child view: the child
could read the correct answer three lines below the question.

The code assumed that "the quiz was written for the child and goes out as is".
The assumption was wrong **by one section**.

## Two CSS bugs you cannot see in a screenshot

When wiring up dark mode:

- `--green-900` was not overridden, and it is the heading color via
  `--forest-deep`. Very dark green on a dark background: **invisible headings**.
- In the child view I put the dark block at the top of the stylesheet, and
  `.part` sets its background further down with the same specificity. The last
  one wins: a white card with almost-white text. In a screenshot it looks like
  "a weird gray"; it was found **by measuring the computed color**.

And a third one of the same kind: my sweep for Spanish text looked for accents,
and "Asignaturas" has none. The back link of an entire screen slipped through. <!-- english-guard: allow -->

**The lesson**: reviewing by eye is not reviewing.

## An `except` that did not catch what it had to

The task queue caught `except Exception`. The tools, which were born as terminal
programs, report a foreseeable failure with `raise SystemExit("message")` —
which **does not inherit from `Exception`**.

The result: the task stayed "running" forever and the screen waited for an
ending that was never going to come. Exactly the failure of the inherited job
system that led to writing that table in the first place.

## Database errors disguised as data

SurrealDB does not return an HTTP error code when it rejects a statement: it
answers **200 with `status: "ERR"`** and the message inside the `result` field.

Four tools read that field without looking at the status, so they iterated over
the error string as if it were rows. It reproduces with an `ORDER BY` on a table
with no index: it returned "83 quizzes" that were the 83 characters of the
message.

## Two more dead ends, in case anyone tries them again

- **`qwen2.5:14b`** looked like the middle ground between the small model and
  the large one. In the only test it was given, **it invented a timestamp that
  did not exist**. Discarded.
- **Shutting down the frontend to free RAM** changed nothing, because the limit
  was not free RAM.

---

## The pattern, if it had to be summed up in one sentence

Almost every expensive failure in this project has the same shape: **code that
interprets a model's output and breaks without saying anything**. They raise no
error, they leave no trace, and the result looks correct.

That is why there are four guards, why the tests are exactly those guards, and
why they were checked by breaking them on purpose.

---

This is where the part about what exists ends. Next:
[14. The business case in 2026](14-the-business-case-2026.md).
