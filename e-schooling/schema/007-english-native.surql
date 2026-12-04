-- The product is English-native.
--
-- `student_profile.language` was born in Phase 3 with a Spanish default, back
-- when the panel was Spanish too. It stopped being harmless once the interface
-- turned English: the column is what the prompts read to decide what language to
-- write the guide, the story and the quiz in, and the sign-up form never asked
-- for it — so every child created since then silently got Spanish material
-- behind an English interface.
--
-- The column stays. It is the seam a second language would come back through,
-- and dropping it would mean regenerating the material of anyone already using
-- it. What changes is the default, and the rows that only carry that default
-- because nobody was ever asked.
--
-- This does NOT translate material already generated: text sitting in a note is
-- text, and only regenerating it changes its language.

DEFINE FIELD OVERWRITE language ON student_profile TYPE string DEFAULT 'en-US';

UPDATE student_profile SET language = 'en-US' WHERE language != 'en-US';

-- Task states were Spanish too, and they travel from here to the frontend's own
-- type. Rows already in the table are in-flight jobs, so this is mostly
-- cosmetic — but leaving them behind would make a restart fail to rescue them,
-- and they would sit at "running" forever, which is the exact failure the task
-- table exists to avoid.

DEFINE FIELD OVERWRITE state ON eschooling_task TYPE string DEFAULT 'queued';

UPDATE eschooling_task SET state = 'queued'   WHERE state = 'en_cola';
UPDATE eschooling_task SET state = 'running'  WHERE state = 'corriendo';
UPDATE eschooling_task SET state = 'finished' WHERE state = 'hecha';
UPDATE eschooling_task SET state = 'failed'   WHERE state = 'fallida';
