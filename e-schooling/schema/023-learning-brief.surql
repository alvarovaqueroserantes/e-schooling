-- Migration 023 — the learning brief of a curriculum unit.
--
-- Until now a unit said who it was for and how long it ran, and the sequencer
-- covered "everything" in the sources. The project lead tested it and asked for
-- two things a plan cannot guess: what the parent wants the child to learn from
-- this material, and why it matters to them. So before a plan is made, the
-- parent states a goal and a reason, the consultant prompt asks a few follow-up
-- questions, the parent answers, and the answers are consolidated into a brief
-- the parent can edit. The sequencer and the week generators then read it.
--
-- One brief per unit (unique index). A unit without one plans as before.

DEFINE TABLE IF NOT EXISTS learning_brief SCHEMAFULL;

DEFINE FIELD IF NOT EXISTS unit ON learning_brief TYPE record<curriculum_unit>;
-- What the parent wants the child to learn, in their own words.
DEFINE FIELD IF NOT EXISTS goal ON learning_brief TYPE string;
-- Why it matters to them.
DEFINE FIELD IF NOT EXISTS reason ON learning_brief TYPE option<string>;
-- The consultant's follow-up questions and the parent's answers, by position.
DEFINE FIELD IF NOT EXISTS questions ON learning_brief TYPE array<string> DEFAULT [];
DEFINE FIELD IF NOT EXISTS answers ON learning_brief TYPE array<string> DEFAULT [];
-- The consolidated brief: goal, prior knowledge, expected outcome and how the
-- parent will know it was learned. The parent may edit it before planning.
DEFINE FIELD IF NOT EXISTS brief ON learning_brief TYPE option<string>;
DEFINE FIELD IF NOT EXISTS created ON learning_brief DEFAULT time::now() VALUE $before OR time::now();
DEFINE FIELD IF NOT EXISTS updated ON learning_brief DEFAULT time::now() VALUE time::now();

DEFINE INDEX IF NOT EXISTS idx_learning_brief_unit ON learning_brief FIELDS unit UNIQUE;
