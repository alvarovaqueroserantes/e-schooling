-- Where a document source's original file is, so a citation can open it.
--
-- A guide that cites page 47 is only worth more than a guide that cites nothing
-- if the adult can open page 47. That needs the file to still be on disk and
-- something to say which file belongs to which source.
--
-- The inherited `Source` has an `asset` field that could hold it, and writing
-- there would work. It is not done, for the same reason the rest of this layer
-- keeps to its own tables: `asset` is upstream's, its meaning is upstream's to
-- change, and a merge that redefines it would take this feature with it. Our own
-- table costs one join and cannot be broken from outside.

DEFINE TABLE IF NOT EXISTS source_file SCHEMAFULL;

DEFINE FIELD IF NOT EXISTS source ON source_file TYPE record<source>;
-- Relative to the uploads folder, never absolute: the path is written on one
-- machine and read on another the day this stops running on a laptop.
DEFINE FIELD IF NOT EXISTS path ON source_file TYPE string;
-- What the family called it. The stored name is uniquified and unreadable.
DEFINE FIELD IF NOT EXISTS filename ON source_file TYPE string;
DEFINE FIELD IF NOT EXISTS media_type ON source_file TYPE string;
DEFINE FIELD IF NOT EXISTS pages ON source_file TYPE option<int>;
DEFINE FIELD IF NOT EXISTS created ON source_file DEFAULT time::now() VALUE $before OR time::now();

DEFINE INDEX IF NOT EXISTS idx_source_file ON source_file FIELDS source UNIQUE;
