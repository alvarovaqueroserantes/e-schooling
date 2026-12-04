# 013 — The shape of the course, drawn

**Date:** 2026-09-09 · **Status:** accepted · **Stage:** 5 of the improvement plan

## Context

The question a family asks, and that nothing here answered, is “what are we
covering, and how does it fit together?”. The syllabus screen answers it with a
list, and a list is precisely the shape that hides the structure: eight rows look
the same whether they are two units of four weeks or eight unrelated weeks.

It is point 2 of document 17 —the mind map— and that document described it well:
“it is generated from the syllabus, not from the sources: the structure already
exists, so it is more a drawing problem than a model problem”.

What has changed since it was written is that **now there is structure to draw.**
Before stage 4 the syllabus was loose weeks; now there are units with their
central idea and a declared progression.

## Decision

### 1. It calls nothing

Not the model, not the embeddings, not the network. Everything that gets drawn is
in the database: the units, their idea, which week builds on which, what is
approved.

That is not an optimization, it is a property: **it cannot invent anything
because it has nowhere to get it from.** In a project whose most expensive and
most repeated failure is “code that interprets a model's output and breaks
without saying so”, a new format that does not touch a model is a new format
without that entire class of risk.

### 2. SVG, not Mermaid

Document 17 offered both. Three reasons, by weight:

- **The frontend receives nothing it has to interpret** (ADR 002). A Mermaid
  string is exactly that: it would need a renderer in the browser, and a renderer
  is a parser.
- **It prints.** A good share of these families work on paper, and an SVG goes to
  the printer with nothing in between.
- **Zero new dependencies**, on a laptop that already splits its GPU between a
  16 GB model and the embeddings.

### 3. It is an image, not markup injected into the page

The drawing is ours, and every string is escaped where it is written. Even so, it
reaches the browser as an `<img>` and is not injected into the DOM: putting
markup that comes from the server into the page is the door ADR 002 keeps shut,
and an image gives the same drawing without opening it.

It is requested with `fetch` rather than by pointing `src` at it directly,
because the API is a different origin and the session cookie is `SameSite=Lax`:
an `<img src>` would arrive without it and come back 401, with nothing on screen
to explain why.

### 4. The only delicate thing about a file that draws is that text stays text

Every word in the drawing —objectives, unit titles, the name of the subject
itself— was written by a model into a database field, and ends up inside markup.
`safe()` is the only thing between the two.

It escapes all five characters and not just the three an element's content
requires, because the same strings are used inside attributes, and remembering
which is which in every place is something that ends up done wrong.

An objective with a surviving `<` would stop being an objective and become
markup. And the failure is silent: the page keeps rendering, just not the drawing
it was meant to be.

### 5. A drawing can hide a row; a list cannot

A week that no unit claims is drawn all the same, at the end, in its own section.
Leaving it out would be the map lying by omission, and that is worse than the list
it replaces precisely because a list cannot hide a row and an image can.

For the same reason, a dependency on a week that is not in this syllabus **is not
drawn**: a line that goes nowhere reads as a mistake in the course and not in the
data.

## Consequences

An eight-week syllabus in two units comes out on one page: the two blocks with
their idea, the weeks with their objective, the approved ones in green and the
others in white **with the word written out** —someone who cannot tell the tint
from the white has to be able to read it—, and five arcs that say what builds on
what.

And one thing the map brings into view that is worth saying separately: **no
syllabus in this installation has units yet.** Stage 4 put them in the schema and
in the sequencer, but an existing syllabus does not gain them until it is
sequenced again, and sequencing again replaces the weeks. The screen already warns
about it in those words. The map draws both shapes, so there is no need to choose.

## What was not done

- **A concept map**, with the terms and their relationships. That one does need a
  model, and it needs something to check what the model returns, which is the
  real work. The syllabus map did not need one, and that is why it goes first.
- **Dragging weeks to reorder them.** It is an image; editing is the screen next
  door.
