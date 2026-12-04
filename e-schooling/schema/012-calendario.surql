-- The calendar, and the little that has to be stored for it to reschedule.
--
-- The number one reason a family abandons a planner is that it is built on a
-- rigid calendar: it assigns week 7 to 20 October, the child is sick for nine
-- days, and from then on the screen is a red wall. What the software calls
-- “behind schedule” the family calls “the week my child had a fever”.
--
-- So no date is stored per week here. A week is due when the previous one has
-- been taught, and `learning_session` has known that since phase 1. All that is
-- missing is what the calendar really can answer: which days each subject is
-- worked on, and which days nobody works.

-- When they started. Informational only, and for the report: it is not used to
-- decide what is due, precisely so that there is nothing to fall behind on.
DEFINE FIELD IF NOT EXISTS starts_on ON curriculum_unit TYPE option<datetime>;

-- The days of the week this subject is worked on, 1 for Monday to 7 for Sunday,
-- which is `isoweekday()`.
--
-- Numbers and not names, for two reasons: the interface labels them in whatever
-- language it is showing, and sorting them is not a lookup. No value means
-- “whenever the family opens it”, which is what it did until today: telling
-- someone who never told us their days “not today” would be inventing a rule
-- for them.
DEFINE FIELD IF NOT EXISTS days ON curriculum_unit TYPE option<array<int>>;
DEFINE FIELD IF NOT EXISTS days.* ON curriculum_unit TYPE int
    ASSERT $value >= 1 AND $value <= 7;

-- The breaks: Christmas, a week of vacation, somebody's operation.
--
-- They hang from the adult and not from the subject because a family does not
-- take a vacation from math: when it stops, it stops everything. Sharing them
-- between siblings is also what makes the three projections line up.
DEFINE TABLE IF NOT EXISTS teaching_break SCHEMAFULL;
DEFINE FIELD IF NOT EXISTS guardian ON teaching_break TYPE record<guardian>;
DEFINE FIELD IF NOT EXISTS name ON teaching_break TYPE string;
DEFINE FIELD IF NOT EXISTS starts_on ON teaching_break TYPE datetime;
-- Both ends are included. A one-day break has the same date twice, which is
-- easier to write than an exclusive end and does not get misread.
DEFINE FIELD IF NOT EXISTS ends_on ON teaching_break TYPE datetime
    ASSERT $value >= $this.starts_on;
DEFINE FIELD IF NOT EXISTS created ON teaching_break DEFAULT time::now() VALUE $before OR time::now();
DEFINE FIELD IF NOT EXISTS updated ON teaching_break DEFAULT time::now() VALUE time::now();

DEFINE INDEX IF NOT EXISTS idx_break_guardian ON teaching_break FIELDS guardian;
