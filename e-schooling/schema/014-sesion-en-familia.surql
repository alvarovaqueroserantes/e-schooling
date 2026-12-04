-- The family lesson: several children, one material, different outcomes.
--
-- ADR 006 already lets two siblings share material — the same channel, the same
-- books — but as two separate subjects, each with its own syllabus. What
-- families really do with content subjects is something else: they all sit down
-- together, watch the same thing, and **adjust what they expect from each
-- one**. The six-year-old recites two lines of verse; the twelve-year-old
-- analyzes the structure.

DEFINE TABLE IF NOT EXISTS family_lesson SCHEMAFULL;
DEFINE FIELD IF NOT EXISTS guardian ON family_lesson TYPE record<guardian>;
-- The material they sit around. One, not several: two videos are two
-- sessions, and pretending otherwise would make it impossible to say what was
-- watched.
DEFINE FIELD IF NOT EXISTS source ON family_lesson TYPE record<source>;
-- Who was there. Stored instead of deduced: a family of three may want to seat
-- two, and deducing it from who has that material in their syllabus would give
-- a different and wrong answer.
DEFINE FIELD IF NOT EXISTS students ON family_lesson TYPE array<record<student_profile>>
    ASSERT array::len($value) >= 1;
DEFINE FIELD IF NOT EXISTS guide_note ON family_lesson TYPE option<record<note>>;
DEFINE FIELD IF NOT EXISTS created ON family_lesson DEFAULT time::now() VALUE $before OR time::now();
DEFINE FIELD IF NOT EXISTS updated ON family_lesson DEFAULT time::now() VALUE time::now();

DEFINE INDEX IF NOT EXISTS idx_lesson_guardian ON family_lesson FIELDS guardian;

-- ---------------------------------------------------------------------------
-- And the session stops requiring a week.
--
-- It is not a concession to the family lesson: it is a contradiction that was
-- already there. Migration 008's comment says the adult logs “what happened
-- away from a screen — a museum, a walk, a book read on the sofa”, and none of
-- those three things is a syllabus week. The API forced them to be pinned to
-- one anyway, so the museum trip ended up counted as week 4 of History.
--
-- With several children it becomes unavoidable. Syllabi are sequenced
-- separately against each child's profile, so two siblings who watch the same
-- video rarely have it in the same week, and often one of the two has it in
-- none. That child has been taught all the same. Refusing to log it because it
-- does not fit in a box would be the record lying from the other side, which is
-- exactly what phase 1 came to fix.
--
-- **`OVERWRITE` and not `IF NOT EXISTS`, and this is the only place in the
-- schema where that changes.** Everything else uses `IF NOT EXISTS`, which is
-- what makes applying a migration twice break nothing (migration 001) — but that
-- same clause makes it impossible to *change* a field that already exists. The
-- first version of this line had it, and SurrealDB skipped it **silently**: the
-- field stayed required and the migration was marked as applied. A bare
-- `DEFINE FIELD` will not do either, because then it does fail (“the field
-- already exists”). `OVERWRITE` replaces the definition and applying it twice
-- gives the same result, so it is still idempotent. Any future migration that
-- **changes** something already defined needs this, not `IF NOT EXISTS`.
DEFINE FIELD OVERWRITE week ON learning_session TYPE option<record<curriculum_week>>;

-- What was worked on, when there is no week to say so.
--
-- Without this a session with no week is an hour with no content, and the
-- activity report — which several states require families to submit — would
-- say “45 minutes” and nothing more. With this it says “45 minutes with *The
-- Nile*”, which is what an evaluator asks.
DEFINE FIELD IF NOT EXISTS source ON learning_session TYPE option<record<source>>;

-- The family lesson it came from, if it came from one.
DEFINE FIELD IF NOT EXISTS together ON learning_session TYPE option<record<family_lesson>>;

DEFINE INDEX IF NOT EXISTS idx_session_together ON learning_session FIELDS together;
