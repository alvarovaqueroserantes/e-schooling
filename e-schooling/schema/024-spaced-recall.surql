-- A parent's retrieval check for one completed week and one student.
--
-- Rows are created only when a family completes a week after this migration;
-- existing sessions are deliberately not backfilled. Missing a due date never
-- blocks the next week or creates a streak.

DEFINE TABLE IF NOT EXISTS spaced_review SCHEMAFULL;
DEFINE FIELD IF NOT EXISTS week ON spaced_review TYPE record<curriculum_week>;
DEFINE FIELD IF NOT EXISTS student_profile ON spaced_review TYPE record<student_profile>;
DEFINE FIELD IF NOT EXISTS interval_days ON spaced_review TYPE int
    ASSERT $value IN [7, 14, 28];
DEFINE FIELD IF NOT EXISTS next_due_at ON spaced_review TYPE datetime;
DEFINE FIELD IF NOT EXISTS last_reviewed_at ON spaced_review TYPE option<datetime>;
DEFINE FIELD IF NOT EXISTS last_outcome ON spaced_review TYPE option<string>
    ASSERT $value = NONE OR $value IN ['independent', 'prompted', 'not_yet'];
DEFINE FIELD IF NOT EXISTS created ON spaced_review DEFAULT time::now() VALUE $before OR time::now();
DEFINE FIELD IF NOT EXISTS updated ON spaced_review DEFAULT time::now() VALUE time::now();

DEFINE INDEX IF NOT EXISTS idx_spaced_review_week_student
    ON spaced_review FIELDS week, student_profile UNIQUE;
