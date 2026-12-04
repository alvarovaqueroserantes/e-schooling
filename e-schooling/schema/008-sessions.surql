-- What actually happened, as opposed to what was prepared.
--
-- Until now the platform knew when material was *generated* and nothing else.
-- The activity record read `curriculum_week.updated` and printed it under a
-- column headed "Date", which is the date the guide was written — not the date
-- anybody taught it. For a document whose whole purpose is to say what was
-- taught, that is the wrong field, and it says so with confidence.
--
-- A session is one row per "this got done". It is written from two places, and
-- both matter:
--
--   * the child, from their own link, when they mark a week done. That is the
--     first thing the child surface ever writes, and it is deliberately the
--     smallest possible thing to write.
--   * the adult, for what happened away from a screen — a museum, a walk, a
--     book read on the sofa. A record that only counts what passed through the
--     software lies in the other direction.
--
-- `minutes` is optional and stays empty unless somebody fills it in. The
-- teaching guide does carry its own per-step estimates, and it is tempting to
-- parse them out and call it hours — but the most expensive failures in this
-- project all have the same shape: code that interprets a model's output and
-- breaks without saying so. An hour count nobody entered is a guess wearing the
-- clothes of a measurement.

DEFINE TABLE IF NOT EXISTS learning_session SCHEMAFULL;

DEFINE FIELD IF NOT EXISTS week ON learning_session TYPE record<curriculum_week>;
-- Denormalised from the week's unit. A record is read per child far more often
-- than per week, and without this every read walks unit -> student_profile.
DEFINE FIELD IF NOT EXISTS student_profile ON learning_session TYPE record<student_profile>;

-- When it was taught, which is not when the row was created: the adult logging
-- last Tuesday's museum trip on Thursday must be able to say Tuesday.
DEFINE FIELD IF NOT EXISTS happened_on ON learning_session TYPE datetime DEFAULT time::now();
DEFINE FIELD IF NOT EXISTS minutes ON learning_session TYPE option<int>
    ASSERT $value = NONE OR ($value > 0 AND $value <= 600);

-- Which pieces were done: guide | story | quiz. A week is not always one
-- sitting, so the child can come back and mark the quiz the day after the story.
DEFINE FIELD IF NOT EXISTS parts ON learning_session TYPE option<array<string>>;

-- child | adult. Kept because the two are not equally reliable and a record
-- that hides which is which cannot be judged by whoever reads it.
DEFINE FIELD IF NOT EXISTS logged_by ON learning_session TYPE string DEFAULT 'child'
    ASSERT $value IN ['child', 'adult'];
DEFINE FIELD IF NOT EXISTS note ON learning_session TYPE option<string>;

DEFINE FIELD IF NOT EXISTS created ON learning_session DEFAULT time::now() VALUE $before OR time::now();
DEFINE FIELD IF NOT EXISTS updated ON learning_session DEFAULT time::now() VALUE time::now();

DEFINE INDEX IF NOT EXISTS idx_session_week ON learning_session FIELDS week;
DEFINE INDEX IF NOT EXISTS idx_session_student ON learning_session FIELDS student_profile;
