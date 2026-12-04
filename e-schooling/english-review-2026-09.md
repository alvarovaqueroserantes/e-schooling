# English review, September 2026

The LIVE site read as if it had been translated. This pass rewrote the English
that parents and children read so that it sounds natural. The meaning did not
change. No keys, identifiers, prompt `name:` headers or parsed output headings
were renamed.

## Scope and counts

| Area | Strings changed |
|---|---|
| `plataforma/src/i18n/en.ts` (all product UI copy) | 125 |
| Child page (`server/app.py`, `CHILD_COPY`) | 5 |
| Task labels and errors (`server/product.py`) | 5 |
| Printed lesson sheet headings (`tools/session_sheet.py`) | 4 |
| Error explanations (`tools/what_went_wrong.py`) | 5 |
| Prompts (`e-schooling/prompts/*.md`, bodies only) | 18 edits in 7 files |

No hard-coded copy was found in `plataforma/src/**` outside `en.ts`; the only
English sentences in the components are code comments. No demo or seed data
exists on this branch.

## Most significant changes

| File | Before | After |
|---|---|---|
| en.ts `landing.diff3Title` | In your house | In your own home |
| en.ts `landing.citesCaption` | A real excerpt from a guide generated over a video from the reference channel. | A real excerpt from a guide made from one of the videos on our test channel. |
| en.ts `landing.honestText` | We are not going to tell you we are the first, because that is not true. | We will not claim to be the first, because we are not. |
| en.ts `today.onTitle` / `today.nextOn` | On today / Next worked {date}. | Today's lessons / Next lesson: {date}. |
| en.ts `calendar.daysLabel` | Days this subject is worked | Days you teach this subject |
| en.ts `calendar.breaksText` | Days nobody is teaching. Shared by every child, and skipped when working out where your pace lands. | Days off from teaching. They apply to every child and are left out when estimating your finish date. |
| en.ts `week.sheet` | Sheet for the table | Printable lesson sheet |
| en.ts `week.activityHint` | …anything outside it is refused whole rather than trimmed. Not every week has one, and it says so instead of saving something nobody checked. | …any activity that needs something else is rejected outright rather than edited. Not every week has a suitable activity; when there is none, it tells you so… |
| en.ts `together.*` | sitting / Who is in this sitting / Prepare the sitting | lesson / Who is taking part / Prepare the lesson |
| en.ts `together.emptyText` | …choosing "use the material of" the first one… | …choose to use the first child's material… |
| en.ts `subjects.emptyText` | A subject is born from two decisions of yours… | A subject comes from two decisions you make… |
| en.ts `subject.sequence` | Propose the syllabus / Propose the syllabus again | Draft the syllabus / Redraft the syllabus |
| en.ts `subject.approveText` | Approving opens the gate: from here its material can be prepared… You can unapprove later… | Once approved, its material can be prepared… You can withdraw approval later… |
| en.ts `children.emptyText`, `childNew.*` | A profile is not an administrative form: it is what your child is like as a student. What hooks them… | A profile is not a form to fill in: it describes your child as a learner. What grabs their attention… |
| en.ts `children.linkExplain` | Anyone with this address sees their material: it is a secret, not a password. | Anyone with this link can see their material, so keep it private. |
| en.ts `subject.watchAsk` | Keep looking at it. Anything you drop in later gets read on its own, every quarter of an hour. | Keep watching it. Anything you add later is read automatically every 15 minutes. |
| en.ts `subject.filesScanWarning` | A scanned PDF has no text to read, only pictures of it. Those come back as unreadable rather than half-loaded. | A scanned PDF contains only images of the text, not the text itself. Such files are marked as unreadable rather than partly loaded. |
| en.ts `child.assessmentHint` | …which suits a younger child and anyone who writes less than they know. Neither is marked. | …It suits younger children and anyone who knows more than they can write down. Neither is graded. |
| en.ts `quality.title` / `quality.clean` | How the material is holding up / Nothing worth looking at. | Quality check / No problems found. |
| en.ts `suggest.look` | Look at it / Look again | Group my material / Group it again |
| en.ts `reset.submit` / `reset.mismatch` | Set it / The two do not match. | Save password / The passwords do not match. |
| app.py child page | Done — well done / I have done this | Finished. Well done! / I have finished this |
| product.py task labels | Proposing the syllabus… / Preparing one sitting for… / Looking at what your material could become / Reading "x" into "y" | Drafting the syllabus… / Preparing a shared lesson for… / Grouping your material into possible subjects / Adding "x" to "y" |
| session_sheet.py headings | The session / Words / To talk about / Watch out | Lesson plan / Key words / Questions to discuss / Things to watch for |
| what_went_wrong.py | something stopped answering for a moment… / the model did not answer properly | a service stopped responding for a moment… / the model did not respond properly |
| prompts (teaching guide, story, quiz, narration) | a child who gets lost with the abstract | a child who struggles with abstract ideas |
| teaching-guide.md | Mind your grammar and agreement. | Check your spelling and grammar. |
| teaching-guide.md, curriculum-sequencer.md | A student of 9 is not a student of 14 | A nine-year-old is not a fourteen-year-old |
| grounded-answer.md | You are the assistant of a homeschool platform… to teach a class. | You are the assistant on a homeschooling platform… to teach a lesson. |

## Regression test

`tests/eschooling/test_english_quality.py` fails if `en.ts` or any prompt
contains Spanish angle quotation marks, inverted question or exclamation
marks, or one of the
calques found in this review. It is registered in the `infra` lane and enabled
in `english_guard.toml`.

## Open questions

1. **US or British spelling.** The UI mixes both: "catalogue", "centre",
   "recognised" and "labour" next to US forms. The debate prompt forces US
   spelling from the profile's language line. Pick one variety and apply it
   everywhere. This review did not change spelling variety.
2. **"Sitting".** The family-lesson feature used "sitting" throughout the UI.
   The UI now says "lesson", but the prompt still says "one sitting", which is
   idiomatic there. Check that "lesson" does not blur this feature with the
   weekly lessons.
3. **Parsed headings were kept.** "How we will know they got there", "Questions
   to talk about", "Tell it back", "What to listen for" and "## Answers" are
   matched by `for_the_child.py`, `session_sheet.py` and the generators, so they
   were left alone. "How we will know they got there" is the most awkward of
   these. Changing it means updating the regex in `for_the_child.py`, and old
   notes would still use the old heading.
4. `NO_ANSWER` in `server/ask.py` ("The material you have loaded does not answer
   this.") must match the grounded-answer prompt and `test_eval_metrics.py`
   exactly, so it was kept. "Added" would read better than "loaded".
5. The printed sheet headings changed. Sheets printed earlier will look
   different from new ones.
6. API error details (for example "weeks run from 1 to 52") are short,
   lower-case and technical. They were left alone. Check whether the UI shows
   them to parents verbatim.
