-- Course → unit → week, and what builds on what.
--
-- Until now a subject was a flat list of weeks. A real syllabus — what a school
-- calls *scope and sequence* — groups those weeks into blocks with a central
-- idea, and declares the progression instead of leaving it implicit in the
-- order.
--
-- The table is called `curriculum_block` and not `curriculum_unit` because that
-- name is already taken, and changing it now would touch the schema, the BFF,
-- the frontend and every tool over a matter of taste. In the product's
-- vocabulary (ADR 002) `curriculum_unit` is **the subject** and this is **the
-- unit**, which is what the family sees.

DEFINE TABLE IF NOT EXISTS curriculum_block SCHEMAFULL;
DEFINE FIELD IF NOT EXISTS unit ON curriculum_block TYPE record<curriculum_unit>;
-- The order within the subject, from 1 up. It is not the week: a block spans
-- several.
DEFINE FIELD IF NOT EXISTS position ON curriculum_block TYPE int
    ASSERT $value >= 1 AND $value <= 52;
DEFINE FIELD IF NOT EXISTS title ON curriculum_block TYPE string;
-- The central idea: the sentence that justifies these weeks going together.
DEFINE FIELD IF NOT EXISTS idea ON curriculum_block TYPE option<string>;
DEFINE FIELD IF NOT EXISTS created ON curriculum_block DEFAULT time::now() VALUE $before OR time::now();
DEFINE FIELD IF NOT EXISTS updated ON curriculum_block DEFAULT time::now() VALUE time::now();

DEFINE INDEX IF NOT EXISTS idx_block_unit ON curriculum_block FIELDS unit;
DEFINE INDEX IF NOT EXISTS idx_block_unique ON curriculum_block FIELDS unit, position UNIQUE;

-- Which block the week belongs to. Optional on purpose: the syllabi that already
-- exist have no blocks and keep working exactly the same. A syllabus without
-- blocks is a list of weeks, which is what it was yesterday.
DEFINE FIELD IF NOT EXISTS block ON curriculum_week TYPE option<record<curriculum_block>>;

-- The progression, declared instead of implicit in the order.
--
-- Week numbers, not RecordIDs: the sequencer writes the whole plan at once, and
-- the weeks do not exist yet when it decides that week 5 builds on week 2.
-- Storing the number avoids a second resolution pass whose only job would be
-- turning integers into identifiers.
--
-- It serves three concrete purposes: warning when week 7 is approved if week 3
-- is not ready, rescheduling when a family skips a week, and showing the
-- syllabus map instead of the list.
DEFINE FIELD IF NOT EXISTS builds_on ON curriculum_week TYPE option<array<int>>;
DEFINE FIELD IF NOT EXISTS builds_on.* ON curriculum_week TYPE int
    ASSERT $value >= 1 AND $value <= 52;
