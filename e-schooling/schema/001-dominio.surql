-- eSchooling's domain models (phase 3 of the roadmap).
--
-- It sits apart from Open Notebook's migration system on purpose. There the
-- migrations are listed by hand in async_migrate.py and the database version is
-- an integer counter: if we added ours and upstream added theirs with the same
-- number, the database would believe itself migrated without being so. With our
-- own system the merges stay clean and no collision is possible.
--
-- Everything is IF NOT EXISTS, so applying it twice breaks nothing.

-- The responsible adult. Who decides what is taught and approves what is made.
DEFINE TABLE IF NOT EXISTS guardian SCHEMAFULL;
DEFINE FIELD IF NOT EXISTS name ON guardian TYPE string;
DEFINE FIELD IF NOT EXISTS email ON guardian TYPE option<string>;
DEFINE FIELD IF NOT EXISTS created ON guardian DEFAULT time::now() VALUE $before OR time::now();
DEFINE FIELD IF NOT EXISTS updated ON guardian DEFAULT time::now() VALUE time::now();

-- The student.
--
-- Level is modelled as an age plus a free description, not as a school grade:
-- many families homeschool precisely to get out of that frame, and the nuance
-- that really changes a guide ("reads fluently but gets lost with the abstract")
-- does not fit in a closed label.
--
-- `language` lives here and not in the global settings because language is a
-- property of who you are teaching. The product is English-native and this
-- defaults to en-US; the column is the seam a second language would return
-- through, not an invitation to make the product bilingual again.
--
-- The name is NEVER sent to an AI model (document 05, minimising the child's
-- data). It is there so the adult can tell profiles apart in the interface.
DEFINE TABLE IF NOT EXISTS student_profile SCHEMAFULL;
DEFINE FIELD IF NOT EXISTS guardian ON student_profile TYPE record<guardian>;
DEFINE FIELD IF NOT EXISTS name ON student_profile TYPE string;
DEFINE FIELD IF NOT EXISTS age ON student_profile TYPE int
    ASSERT $value >= 2 AND $value <= 21;
DEFINE FIELD IF NOT EXISTS description ON student_profile TYPE option<string>;
DEFINE FIELD IF NOT EXISTS language ON student_profile TYPE string DEFAULT 'en-US';
DEFINE FIELD IF NOT EXISTS interests ON student_profile TYPE option<array<string>>;
DEFINE FIELD IF NOT EXISTS created ON student_profile DEFAULT time::now() VALUE $before OR time::now();
DEFINE FIELD IF NOT EXISTS updated ON student_profile DEFAULT time::now() VALUE time::now();

DEFINE INDEX IF NOT EXISTS idx_student_guardian ON student_profile FIELDS guardian;

-- The curriculum unit: a subject or block with its length.
--
-- It does not replace the Notebook, it rests on it (document 02): the Notebook
-- still holds the sources and only what the phase 4 sequencer will need and the
-- Notebook does not have is added here — who it is taught to, and how long it
-- runs.
DEFINE TABLE IF NOT EXISTS curriculum_unit SCHEMAFULL;
DEFINE FIELD IF NOT EXISTS notebook ON curriculum_unit TYPE record<notebook>;
DEFINE FIELD IF NOT EXISTS student_profile ON curriculum_unit TYPE record<student_profile>;
DEFINE FIELD IF NOT EXISTS subject ON curriculum_unit TYPE string;
DEFINE FIELD IF NOT EXISTS weeks ON curriculum_unit TYPE int
    ASSERT $value >= 1 AND $value <= 52;
DEFINE FIELD IF NOT EXISTS created ON curriculum_unit DEFAULT time::now() VALUE $before OR time::now();
DEFINE FIELD IF NOT EXISTS updated ON curriculum_unit DEFAULT time::now() VALUE time::now();

DEFINE INDEX IF NOT EXISTS idx_unit_notebook ON curriculum_unit FIELDS notebook;
DEFINE INDEX IF NOT EXISTS idx_unit_student ON curriculum_unit FIELDS student_profile;
