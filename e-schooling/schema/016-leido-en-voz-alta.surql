-- Where a note's audio is, so the child can press play.
--
-- Same pattern as `source_file` (migration 009) and for the same reason: a table
-- of our own costs one join and an upstream merge cannot break it.
--
-- A note has at most one audio. Generating it again replaces the file and the
-- row: two versions of the same story read aloud is a choice nobody has asked
-- for and a folder that grows without anybody noticing.

DEFINE TABLE IF NOT EXISTS spoken_note SCHEMAFULL;

DEFINE FIELD IF NOT EXISTS note ON spoken_note TYPE record<note>;
-- Relative to the audio folder, never absolute: the path is written on one
-- machine and read on another the day this stops running on a laptop.
DEFINE FIELD IF NOT EXISTS path ON spoken_note TYPE string;
-- How many seconds it lasts, read from the file and not estimated from the
-- text. The estimate serves to say how long it will take to generate; putting it
-- here next to a real number would make it look like another real number.
DEFINE FIELD IF NOT EXISTS seconds ON spoken_note TYPE int;
DEFINE FIELD IF NOT EXISTS voice ON spoken_note TYPE string;
DEFINE FIELD IF NOT EXISTS created ON spoken_note DEFAULT time::now() VALUE $before OR time::now();

DEFINE INDEX IF NOT EXISTS idx_spoken_note ON spoken_note FIELDS note UNIQUE;
