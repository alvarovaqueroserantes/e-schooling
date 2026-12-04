# 14. The business case in 2026

Document 01 drew the competitive map in September 2026 and was honest: we are
not the first to use AI for homeschooling. This one updates it with what has
changed since then, which is quite a lot — and with a nuance that went unnoticed
at the time and turns out to be the most important one.

---

## The market, with the figures there are

In the US there are on the order of **3.4 million** homeschooled students in the
2025-26 school year. It is worth saying that the sources disagree: the federal
government puts it at **3.4%** of K-12 students and the largest independent body
(NHERI) closer to **6.3%**. Either figure describes a large and growing market.

The price gap that drives it, as recorded in document 01:

| | Annual cost |
|---|---|
| Traditional packaged curriculum | 2,400 – 7,500 USD |
| Families already combining AI tools | 250 – 300 USD |

**Sources:** [NHERI](https://nheri.org/how-many-homeschool-students-are-there-in-the-united-states/),
[Homeschool Statistics 2026](https://everyhomeschool.com/guides/homeschool-statistics-2026).

---

## What has changed: NotebookLM is a serious rival

In September 2026 document 01 described it as "a tool you use like this, by
hand". Not anymore. Today it has:

- **One-click Studio**: Audio Overview, Video Overview, mind map, study guide,
  briefing document, FAQ and reports.
- **Interactive Audio Overviews** — the student pauses, asks, and the hosts
  answer from the sources.
- **Inside Google Classroom**, with flashcards, quizzes, infographics and
  presentations for Education Plus accounts.
- Audio formats with a style (*Deep Dive*, *The Brief*, *The Critique*, *The
  Debate*), language, length and a prompt to steer them.

And it has to be said plainly: **at generating standalone material, NotebookLM
is better than we are today.** Pretending otherwise in a business document shows
at the first question.

**Sources:** [Google Workspace Updates, April 2026](https://workspaceupdates.googleblog.com/2026/04/expanded-notebooklm-capabilities-for-Education-Plus-and-Teaching-and-Learning-add-on-customers.html),
[NotebookLM 2026 update](https://bibigpt.co/en/features/notebooklm-2026-update-explained).

## What NotebookLM still does not have

**Sequencing over time.** It generates material *about* some sources. It does
not build a thirty-week course with a progression that goes from the concrete to
the abstract, where week 7 builds on what was covered in week 3.

That is not a product detail: it is the difference between *a study tool* and *a
curriculum*. A homeschooling family does not need to understand a document; it
needs to **know what gets taught next Tuesday and why that is what is on that
day**.

## The nuance document 01 missed: age

NotebookLM lowered its minimum age to **13+** for consumer accounts in August
2025 — before, it was 18+. Children under 13 can only use it **through a school
account** on Google Workspace for Education.

A homeschooling family with a nine-year-old:

- Cannot give the child a NotebookLM account: the child is too young.
- Does not have a Workspace for Education *tenant*: it is not a school.

**In eSchooling the child does not need an account.** The adult curates the
material, approves it, and the child opens a link. That architecture was not
chosen for this reason — it came from the teaching rule in document 03, "the AI
proposes and the adult decides" — but it fits exactly what a product for minors
needs.

**Sources:** [Google, August 2025](https://blog.google/feed/notebooklm-is-now-available-to-younger-users/),
[TechCrunch](https://techcrunch.com/2025/08/05/googles-notebooklm-is-now-available-to-younger-users-as-competition-in-the-ai-education-space-intensifies/).

## The other competitors

Monsha, LittleLit, EduGenius, Kuraplan, AdaptiPath, Llamaroo — they all generate
homeschool content with AI, and some already align to standards. What nearly all
of them do is **a single lesson or unit**, and from their own content library.
And they are all closed SaaS.

---

## The gap, in one table

|  | NotebookLM | Homeschool competitors | eSchooling |
|---|---|---|---|
| Freely chosen sources | yes | rarely | **yes** |
| An entire YouTube channel | limited | no | **yes** |
| A course sequenced in weeks | **no** | rarely | **yes** |
| Adapted to each sibling from the same material | no | some | **yes** |
| A surface for under-13s with no account | no | varies | **yes** |
| Self-hosted, the data stays at home | no | no | **yes** |
| Material studio (audio, maps, flashcards) | **yes** | some | not yet |

The four rows in bold are the proposition. The last row is the debt, and it is
planned in document 17.

---

## Who it serves, in order

1. **Families with children under 13** who homeschool and already use a mix of
   YouTube and their own books. They are the ones NotebookLM cannot serve
   directly, and the ones that most need structure.
2. **Families with several children of different ages**, who want the same
   channel and the same books with material adapted to each child. It already
   works ([decision 006](decisions/006-same-material-for-several-children.md)).
3. **Families in states with reporting requirements** — New York requires an
   annual plan, four quarterly reports and an assessment; Pennsylvania and Ohio,
   a portfolio review — for whom the activity record stops being a separate
   chore.

## The argument in one sentence

> NotebookLM helps you **understand** some sources. eSchooling turns your
> sources into **a course**, adapted to each child, without the child needing an
> account and without their data leaving your home.

---

## What has to be said out loud

A business case that only tells the favorable part does not survive the second
meeting.

- **Google can add sequencing over time whenever it wants.** The defense is not
  technical: it is the focus (homeschool, not the classroom), the age (minors
  without an account), and control of the data — three things that cost Google
  more than writing the code.
- **Today it runs on a laptop.** Opening it to other families needs deployment,
  support and a legal review that is not code.
- **Quality depends on local models.** With cloud models the result would be
  better; that is planned as a per-service option in document 18, not as a
  change of premise.
- **The maintenance is on us.** Open Notebook's upstream moves almost daily.

---

## What blocks opening this to third parties

None of these is an open hole; they are missing pieces. It is all in
[`data-retention-policy.md`](data-retention-policy.md).

1. **Legal review** of children's privacy. It needs a lawyer.
2. **Verifiable parental consent** (COPPA, GDPR). The method that counts as
   "verifiable" is set by the FTC and depends on that review.
3. **Email verification and password reset.**
4. **Encryption at rest**, if the database leaves the laptop.

---

Next: [15. Universal ingestion](15-universal-ingestion.md), the first milestone.
