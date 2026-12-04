-- Material aimed at the child, kept apart from the adult's guide.
--
-- Until now the child was served the teaching guide with the adult parts filtered
-- out. That is a patch: filtering a document written for an adult is not the same
-- as writing one for a child. Document 02 already foresaw artefacts of its own —
-- an educational story and a levelled quiz — and these fields hold them.
--
-- The guide still exists and is what the adult uses to prepare the session.

DEFINE FIELD IF NOT EXISTS story_note ON curriculum_week TYPE option<record<note>>;
DEFINE FIELD IF NOT EXISTS quiz_note ON curriculum_week TYPE option<record<note>>;
