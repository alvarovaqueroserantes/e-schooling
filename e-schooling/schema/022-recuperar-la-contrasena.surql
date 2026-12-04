-- Migration 022 — resetting a password without email.
--
-- `account.py` has been saying since phase E that the product “cannot reset a
-- password yet”, and that a forgotten one locks whoever created the account out
-- of their own material. Email is still blocked by the lawyer, so password
-- reset cannot go that way — and it turns out it does not need to.
--
-- This is self-hosted: whoever is locked out **owns the machine**. They can open
-- a terminal and issue themselves a one-time link. That is not a way around
-- email; email is simply unnecessary: proving you are the owner by running
-- something on your own computer is a stronger proof than receiving a message in
-- an inbox that could be open somewhere else.
--
-- The token is stored as sha256 and never in the clear, same as sessions: a
-- stolen database must not carry the keys to get in.

DEFINE TABLE IF NOT EXISTS password_reset SCHEMAFULL;

DEFINE FIELD IF NOT EXISTS account ON password_reset TYPE record<family_account>;
DEFINE FIELD IF NOT EXISTS token_hash ON password_reset TYPE string;
DEFINE FIELD IF NOT EXISTS expires ON password_reset TYPE datetime;
-- When it was used. `option<>` because normally it has not been, and what
-- matters is that a used token does not work again.
DEFINE FIELD IF NOT EXISTS used ON password_reset TYPE option<datetime>;
DEFINE FIELD IF NOT EXISTS created ON password_reset DEFAULT time::now() VALUE $before OR time::now();

DEFINE INDEX IF NOT EXISTS idx_password_reset ON password_reset FIELDS token_hash UNIQUE;
