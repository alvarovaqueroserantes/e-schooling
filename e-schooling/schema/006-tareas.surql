-- Tracking the long-running work (phase C).
--
-- Open Notebook's job system is no use for this, and it is not a matter of taste:
-- `GET /api/commands/jobs` always returns `[]` — it is an unimplemented stub —
-- and the `DELETE` cancels nothing, it only writes to the log. An interface
-- resting on them would show an empty list and a fake cancellation.
--
-- So the tracking is our own. The processes that already exist write it through
-- the `progress.py` channel, and `GET /api/tasks/{id}` reads it.
--
-- For sources it does delegate to the specialised endpoint
-- `GET /api/sources/{id}/status`, which does work.

DEFINE TABLE IF NOT EXISTS eschooling_task SCHEMAFULL;

-- What is being done: material | syllabus | week.
DEFINE FIELD IF NOT EXISTS kind ON eschooling_task TYPE string;
DEFINE FIELD IF NOT EXISTS account ON eschooling_task TYPE record<family_account>;
-- The unit or the week it works on. A string and not a `record<...>` because it
-- points at different tables depending on the kind, and it is only used for
-- display and filtering.
DEFINE FIELD IF NOT EXISTS target ON eschooling_task TYPE option<string>;
DEFINE FIELD IF NOT EXISTS title ON eschooling_task TYPE string;

-- queued | running | finished | failed.
--
-- `queued` is not decorative: the local models share the GPU and in parallel they
-- knock each other over, so only one task runs at a time. Whoever starts the
-- second has the right to know it is waiting and not hung.
DEFINE FIELD IF NOT EXISTS state ON eschooling_task TYPE string DEFAULT 'queued';

DEFINE FIELD IF NOT EXISTS done ON eschooling_task TYPE int DEFAULT 0;
DEFINE FIELD IF NOT EXISTS total ON eschooling_task TYPE int DEFAULT 0;
-- The last progress line, to be shown as it is.
DEFINE FIELD IF NOT EXISTS message ON eschooling_task TYPE option<string>;
DEFINE FIELD IF NOT EXISTS error ON eschooling_task TYPE option<string>;

DEFINE FIELD IF NOT EXISTS created ON eschooling_task DEFAULT time::now() VALUE $before OR time::now();
DEFINE FIELD IF NOT EXISTS updated ON eschooling_task DEFAULT time::now() VALUE time::now();

DEFINE INDEX IF NOT EXISTS idx_task_account ON eschooling_task FIELDS account;
DEFINE INDEX IF NOT EXISTS idx_task_target ON eschooling_task FIELDS target;
