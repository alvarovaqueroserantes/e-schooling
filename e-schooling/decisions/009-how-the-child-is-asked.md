# 009 — How the child is asked, and how long the session lasts

**Date:** 2026-09-09 · **Status:** accepted · **Stage:** 3 of the improvement plan

## Context

The quiz was this product's only answer to “did it sink in?”. And it carries an
assumption worth saying out loud: that understanding is shown by **recognizing**
the right answer among three.

A large part of home education disagrees on purpose. The Charlotte Mason method
assesses by asking the child to **tell back what they have read**, in their own
words and without being coaxed along, and treats that retelling as the
assessment. It is not an oddity: it is one of the most followed approaches among
this audience, and it fits the refusal to grade that this project repeats in four
documents better than the test did.

Next to it was a second thing, smaller and sillier:
[`prompts/teaching-guide.md`](../prompts/teaching-guide.md) said “the total
should not exceed 45 minutes **for this age**” — for every age, because the
sentence was written into the prompt, which is fixed and shared. A lesson
designed for forty-five minutes and handed to a seven-year-old gets abandoned
halfway, and what the child learns from that is that work does not get finished.

## Decision

### 1. How a child is assessed is a property of the child, not a platform setting

An `assessment` field in `student_profile`: `quiz`, `narration` or `both`. A
family with two children may want narration for the seven-year-old, who does not
write much yet, and a quiz for the twelve-year-old, and neither choice is ours.
The default is `quiz`, so **no child's material changes because this column
exists**.

The story is always generated; what changes is how the child is asked afterwards.

### 2. The choice lives in a function, not in a line inside a loop

`materials_for()` in
[`generate_child_material.py`](../tools/generate_child_material.py). It was
tempting to leave it where it was born, in the middle of `generate()`, but there
it cannot be tested without a database, and the default ends up split in two:
one in the schema, another in the read. Now it is a one-line function with its
test, and an unknown value is read as `quiz` for the same reason as an empty one —
because the alternative is a child with no assessment and no error either.

Generating what this child is never going to see is a minute of the laptop's GPU
spent on nothing, per week and per child.

### 3. The narration is stored as a note, and the adult reads it first

`narration_note` in `curriculum_week`, sibling of `story_note` and `quiz_note`.
Same path, same place, same power to review and edit before the child sees it.
Nothing else is needed: stage 3 was made cheap on purpose, so that adding a
format would be one prompt file and one dictionary entry.

### 4. The same guard that cuts the answers cuts what the adult listens for

The narration note ends with **“What to listen for”**: four or five things that
would show the objective got through. It is the list of what the child should
say, placed right under the invitation to say it in their own words.

Reaching the child, it breaks nothing — no error, no trace, the page loads the
same. It simply turns the narration into a reading comprehension exercise with
the answers printed above the questions.

So it is not a new guard: it is one more name in the one that already existed.

    SOLUCIONES = (answers|answer key|what to listen for|soluciones)

A single place that says where the adult's part begins, in the forms the model
writes it (`## `, `### `, `**`). The Spanish `soluciones` (“answers”) is not dead
weight: material generated before the product went English-native is still in
the database, and this same guard is what keeps it from reaching a child.

### 5. The duration is stated as a number, not left to inference

`session_minutes(age)` in [`generate_guide.py`](../tools/generate_guide.py) —
20 minutes up to age 8, 30 up to 11, 45 from then on— and the number goes into
the profile block, which is input text and not the shared prompt.

The prompt could have said “fit the duration to the age”, and been trusted to. It
does not, for the same reason as the rest of this layer: inferring is exactly the
kind of silent judgment that comes out different on every run. The bands are the
ones home educators use; what the prompt contributes is the reason, not the
figure.

### 6. The quiz explains every wrong option, and that turned out not to be free

It was already proposed in document 17: for each multiple-choice question, one
line for **each wrong option** saying what choosing it would suggest — which part
was misread, which two things were swapped, which name went unnoticed. Knowing
that a child got question three wrong tells the adult almost nothing; knowing
that choosing (b) means they have Enkidu and Gilgamesh swapped tells them where
to go back to.

It looked like three lines of prompt. It was three lines of prompt and **three
holes**, all three of the same kind: nothing fails, nothing is traced, the page
loads the same.

**a) The key moved up into the child's part.** Asking for the explanation made
the model start writing “Correct answer: **A** — the transcript says…” directly
under the question, instead of in the section at the end. The cut at the heading
does not reach there. Checked by reading the first generated quiz: four answers
visible to the child.

So the cut is no longer enough, and a line-by-line sweep is added to it. It is
anchored to the announcement and not to the word —“Answer in one sentence” is a
question and has to survive—, which is the lesson from the previous time this was
over-fixed.

**b) The key points at a letter, and we move the options.**
`shuffle_options` reorders them so the right one does not always land on (a).
With the key on one line it did not matter; with one line per option, **each
reference** has to travel with the option it describes, or the note explains the
option that used to be in that slot.

**c) The model gets the letter wrong.** It wrote `Correct: (a)` with the text of
(b) next to it. That is why the key now **repeats the option's text** in quotes,
and the text wins over the letter: a mix-up like that gets corrected instead of
ending up written in the document an adult marks with. It is the only place in
the product where a mistake costs the child something directly.

### 7. Abstaining is fine; abstaining silently is not

`shuffle_options` already abstained when it did not understand the key, which is
document 12's rule applied as it should be. But it did so silently, and that is
why **it happened again, twice, in this same stage**: first when the key's format
became a block, then when the model started writing the options as `(a)` instead
of `a)`. Both times the shuffle stopped running, and the quiz came out with the
right answer wherever the model had put it.

Now it says so, in both situations: when it cannot read the key and when it
cannot read the options. An abstention nobody can see is not an abstention; it is
a failure with a clear conscience.

## Consequences

Nora (9) gets a story and narration; Emma (9) gets a story and a quiz; Owen (14)
stays as he was. The child view shows the invitation to tell it back and **not**
what the adult listens for — checked against the running stack, not just in
tests.

Nora's guide came out with “Session sequence (30 min)” and five steps adding up
to 29, where before it said 45 for any age.

Seven new guards, each checked by disabling it and watching its own test fail:
the “What to listen for” cut, the sweep for the leaked answer, the duration
bands, the choice of formats by profile, tracking the letters when shuffling, the
text over the letter, and the two spoken abstentions. Our own tests go from 73 to
89.

## What was not done

- **Marking the narration.** The adult listens; we do not score a spoken
  retelling. It would be the product's first grade, coming in through the back
  door and with a worse instrument than the quiz.
- **Grades, GPA and transcripts.** Decided before the stage started, and it still
  stands: it is among the most validated things external research turned up, and
  it is a change of values, not a feature.
- **Choosing the format week by week.** It belongs to the child, not to the week.
  If a family ever wants to alternate, `--only` already exists in the tool.
- **Regenerating old material.** Nora's weeks keep their quiz from when there was
  nothing else. Regenerating them is a command, not a migration, and the decision
  belongs to whoever teaches.
