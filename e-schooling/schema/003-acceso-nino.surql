-- The child's access to their own material (phase 5).
--
-- Every student has a long random token. The child opens /learn/<token> and sees
-- only what was approved for them. There is no account, no password and no form:
-- at that age a password is a barrier to the child and to nobody else.
--
-- Be clear about what this IS and what it is NOT. It is a secret in the URL, not
-- authentication: anyone with the link gets in. It serves to separate surfaces —
-- keeping the child away from the settings and the API keys — and to let one
-- student's access be revoked without touching the others.
--
-- It does not replace the real per-family login document 05 asks for. That is
-- still pending and it is the part that forces replacing a piece of the core.

DEFINE FIELD IF NOT EXISTS access_token ON student_profile TYPE option<string>;
DEFINE INDEX IF NOT EXISTS idx_student_token ON student_profile FIELDS access_token UNIQUE;
