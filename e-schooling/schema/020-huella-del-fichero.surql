-- Migration 020 — a file's fingerprint, so it is not read twice.
--
-- `ingest_folder.py` scans the same folder again every time the family adds
-- something, so it needs to know what was already there. The name will not do:
-- a family renames “scan.pdf” to “Egypt, chapter 3” and moves it to another
-- folder, and that is the same material — loading it again would put the book
-- in the subject twice, and the sequencer would see two.
--
-- It is `option<>` because nothing loaded before this has one, and none is
-- going to be invented: a file with no fingerprint simply takes no part in the
-- check, which is what happened yesterday too.

DEFINE FIELD IF NOT EXISTS digest ON source_file TYPE option<string>;
