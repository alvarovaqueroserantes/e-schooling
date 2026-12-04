# 3. Pedagogical model

## From a single source to a complete course

There are two levels of generation, and it is important not to confuse them:

1. **Source level**: a Transformation takes *one* source and generates *one*
   output (a teaching guide from a video, a quiz from a chapter). The Open
   Notebook engine already handles this without changes.
2. **Course level**: the **curriculum sequencer** takes *all* the
   sources of a `CurriculumUnit`, plus the desired duration and the
   `StudentProfile`, and decides *what gets taught each week* — the complete
   "scope and sequence". Each week of that plan then
   triggers, session by session, the "Teaching guide" Transformation
   on the corresponding source.

```
Unit sources + duration + child's profile
        ↓ (sequencer — a new LangGraph workflow)
Scope and sequence (which week, which source, which objective)
        ↓ (for each week, the existing Transformation)
Teaching guide for that session + story/quiz if requested
```

## What this rests on (so the structure is not invented blindly)

- **Backward design / "Understanding by Design"** (Wiggins & McTighe):
  the standard framework in curriculum design — first the learning
  objective is defined, then how to assess that it was met, and
  only at the end are the activities designed. The "Teaching guide" prompt
  should follow that same order, not the other way around.
- **Scope and sequence**: this is, literally, the technical name for what
  the sequencer generates — which content corresponds to each stretch of
  time within a course. There is no need to invent this structure; it already
  exists in the curriculum design literature.
- **Bloom (1984), "The 2 Sigma Problem"**: the classic finding that
  personalized 1:1 tutoring outperforms classroom teaching by two
  standard deviations — it is the theoretical basis for why personalizing
  is worth it. With one honest caveat: the original study measures
  *human* tutoring; there is no guarantee that an LLM replicates the same
  effect just by generating personalized content.
- **Mastery learning**: the idea (already used by platforms such as Khan
  Academy) of not moving on to a new topic until the previous one is
  mastered — applicable to the design of the sequencer if tracking of the
  child's real progress is added later, not just content generation.

## More recent, more concrete research

- An arXiv survey of "Deep Research" systems
  (arXiv:2506.12594) documents how tools such as OpenAI Deep
  Research or OpenManus already generate personalized learning paths
  by mapping prerequisites and knowledge gaps — the same logic
  the curriculum sequencer needs.
- A case study (arXiv:2411.01369) documents generating complete
  courses with AI for differentiated instruction, with concrete
  examples of generated activities.

## The usage pattern worth replicating in the interface design

A case documented by OpenEd: a homeschooling mother uses Perplexity
as a "curriculum design partner" — she asks for a four-day unit
on a topic her daughter is interested in (pet adoption), the AI
proposes a reading list, vocabulary and activities, and the mother curates and
decides what to use. That division of roles — **the AI proposes, the adult
decides** — should be explicit in the interface: every step of the
sequencer is shown for review before the next one is generated, and
curriculum is never published straight to the child without the adult having
seen it first.

## What is not settled and has to be decided

- Whether the "level" of a `StudentProfile` is based on age, on school
  grade, or on something more flexible such as "reading level" — each
  approach changes how the prompt is written.
- Whether the sequencer should align the content to existing curriculum
  standards (Common Core, the LOMLOE curriculum in Spain, etc.) or
  leave it completely free, at the adult's discretion — this
  greatly affects the complexity of the prompt and whether a base of
  standards is needed as an additional source.
