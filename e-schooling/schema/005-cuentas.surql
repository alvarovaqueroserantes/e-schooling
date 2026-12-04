-- Family accounts: the product's own identity.
--
-- The inherited API has a single shared password sent in the clear as a Bearer
-- token, with no users and no sessions — and right now, with no
-- OPEN_NOTEBOOK_PASSWORD set, not even that: authentication is disabled outright.
--
-- That password stays on the server and never reaches the browser. Whoever
-- identifies against the product does it here, against their own account.
--
-- This is NOT yet what document 05 asks for before opening to third parties:
-- email verification, password recovery and real isolation between families are
-- all missing. It is the base to build those on.

DEFINE TABLE IF NOT EXISTS family_account SCHEMAFULL;
DEFINE FIELD IF NOT EXISTS email ON family_account TYPE string
    ASSERT string::is::email($value);
-- Format: pbkdf2_sha256$iterations$salt$hash. Never the password in the clear.
DEFINE FIELD IF NOT EXISTS password_hash ON family_account TYPE string;
DEFINE FIELD IF NOT EXISTS guardian ON family_account TYPE option<record<guardian>>;
DEFINE FIELD IF NOT EXISTS created ON family_account DEFAULT time::now() VALUE $before OR time::now();
DEFINE FIELD IF NOT EXISTS last_seen ON family_account TYPE option<datetime>;

DEFINE INDEX IF NOT EXISTS idx_account_email ON family_account FIELDS email UNIQUE;

-- Server-side sessions, not signed tokens: a signed token cannot be revoked
-- without building a revocation list, and revocation genuinely matters here (the
-- shared iPad). The hash of the token is stored, never the token.
DEFINE TABLE IF NOT EXISTS eschooling_session SCHEMAFULL;
DEFINE FIELD IF NOT EXISTS account ON eschooling_session TYPE record<family_account>;
DEFINE FIELD IF NOT EXISTS token_hash ON eschooling_session TYPE string;
DEFINE FIELD IF NOT EXISTS expires ON eschooling_session TYPE datetime;
DEFINE FIELD IF NOT EXISTS user_agent ON eschooling_session TYPE option<string>;
DEFINE FIELD IF NOT EXISTS created ON eschooling_session DEFAULT time::now();

DEFINE INDEX IF NOT EXISTS idx_session_token ON eschooling_session FIELDS token_hash UNIQUE;
DEFINE INDEX IF NOT EXISTS idx_session_account ON eschooling_session FIELDS account;
