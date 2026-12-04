-- Fill in `assessment` on the profiles that existed before it did.
--
-- `DEFAULT` in SurrealDB applies when a row is created, not to rows already
-- there, so every profile written before migration 010 carries NONE in a field
-- declared `TYPE string`. Nothing breaks today because every reader writes
-- `or "quiz"`, and that is exactly the problem: a schema that says one thing and
-- data that says another, held together by a default repeated at each call site.
-- The next reader that forgets it is the bug.
--
-- Same shape as migration 007, which had to do this for `language`.

UPDATE student_profile SET assessment = 'quiz' WHERE assessment = NONE;
