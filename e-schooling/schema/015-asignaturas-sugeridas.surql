-- Which subjects the material that is already loaded can yield.
--
-- Today the family types a subject's name into a box, and whether there is any
-- material behind that name they find out three minutes later, when the
-- sequencer comes back with a syllabus made of whatever was closest to hand. On
-- this installation there are 96 videos and thirteen planned weeks: almost
-- nothing that was loaded is used by anything, and nothing says so.
--
-- The suggestion is stored instead of computed on the fly because computing it
-- costs embedding 96 descriptors and one call to the model — close to a
-- minute — and a screen that takes a minute to load does not get opened twice.

DEFINE TABLE IF NOT EXISTS subject_suggestion SCHEMAFULL;
DEFINE FIELD IF NOT EXISTS guardian ON subject_suggestion TYPE record<guardian>;
DEFINE FIELD IF NOT EXISTS notebook ON subject_suggestion TYPE record<notebook>;

-- The name may be missing, and that is an answer.
--
-- Naming a group is the only thing a model does here, and it is the part that
-- is allowed to fail: the family types the subject's name today and can keep
-- doing so. A group with no name is still a group; a name invented to cover up
-- a heap is a subject somebody builds a term around and then discovers there
-- was nothing behind it.
DEFINE FIELD IF NOT EXISTS name ON subject_suggestion TYPE option<string>;

DEFINE FIELD IF NOT EXISTS size ON subject_suggestion TYPE int;
-- How tight the group is: the mean similarity of its members to their own
-- center. Stored and shown because it is the number that says whether this is a
-- subject or a heap, and hiding it would be asking the family to take it on
-- trust.
DEFINE FIELD IF NOT EXISTS tightness ON subject_suggestion TYPE float;
DEFINE FIELD IF NOT EXISTS examples ON subject_suggestion TYPE option<array<string>>;
DEFINE FIELD IF NOT EXISTS position ON subject_suggestion TYPE int;
DEFINE FIELD IF NOT EXISTS created ON subject_suggestion DEFAULT time::now() VALUE $before OR time::now();

DEFINE INDEX IF NOT EXISTS idx_suggestion_notebook ON subject_suggestion FIELDS notebook;
DEFINE INDEX IF NOT EXISTS idx_suggestion_guardian ON subject_suggestion FIELDS guardian;
