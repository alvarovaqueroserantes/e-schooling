-- The scope and sequence: what gets taught each week (phase 4 of the roadmap).
--
-- The plan is stored structured, not as free text. The lesson of phase 2 is that
-- parsing a model's prose is fragile: here the plan is validated as it is created
-- and read by field afterwards.
--
-- A readable note is written alongside it for the adult to review. They are two
-- views of the same thing: the table for the machine, the note for the person.

DEFINE TABLE IF NOT EXISTS curriculum_week SCHEMAFULL;
DEFINE FIELD IF NOT EXISTS unit ON curriculum_week TYPE record<curriculum_unit>;
DEFINE FIELD IF NOT EXISTS week ON curriculum_week TYPE int
    ASSERT $value >= 1 AND $value <= 52;
DEFINE FIELD IF NOT EXISTS source ON curriculum_week TYPE record<source>;
DEFINE FIELD IF NOT EXISTS objective ON curriculum_week TYPE string;
DEFINE FIELD IF NOT EXISTS rationale ON curriculum_week TYPE option<string>;

-- Document 03's review gate: nothing reaches the child without the adult having
-- seen it. An unapproved week generates no guide.
DEFINE FIELD IF NOT EXISTS approved ON curriculum_week TYPE bool DEFAULT false;
DEFINE FIELD IF NOT EXISTS guide_note ON curriculum_week TYPE option<record<note>>;

DEFINE FIELD IF NOT EXISTS created ON curriculum_week DEFAULT time::now() VALUE $before OR time::now();
DEFINE FIELD IF NOT EXISTS updated ON curriculum_week DEFAULT time::now() VALUE time::now();

DEFINE INDEX IF NOT EXISTS idx_week_unit ON curriculum_week FIELDS unit;
-- A unit cannot hold the same week twice.
DEFINE INDEX IF NOT EXISTS idx_week_unique ON curriculum_week FIELDS unit, week UNIQUE;
