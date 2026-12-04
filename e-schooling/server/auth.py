"""The product's own identity: family accounts and server-side sessions.

The inherited API is no use for this. It has one shared password sent in the
clear on every request, with no users and no sessions, and right now it is
disabled outright because `OPEN_NOTEBOOK_PASSWORD` is not set. None of that can
reach a family's browser.

**Server-side sessions, not signed tokens.** A signed token cannot be revoked
without building a revocation list, and revocation genuinely matters here: the
real scenario is a shared iPad where an adult signs out. With a row in the
database, signing out is deleting it.

Only the hash of the cookie is stored, the same as with a password: if somebody
reads the database, they do not get usable sessions.

No new dependencies: `hashlib` and `secrets` from the standard library are the
right primitives.

What it does NOT do, and what is needed before opening this to other families
(document 05): email verification, password recovery, and real isolation of data
between accounts.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import secrets
from datetime import datetime, timedelta, timezone
from functools import cache

ITERATIONS = 240_000
SESSION_DAYS = 30
#: The session cookie's name, written here and nowhere else. Every FastAPI
#: parameter that reads it says `alias=COOKIE`, so renaming a Python argument
#: cannot rename the cookie by accident.
COOKIE = "es_session"


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, ITERATIONS)
    return (
        f"pbkdf2_sha256${ITERATIONS}${base64.b64encode(salt).decode()}"
        f"${base64.b64encode(dk).decode()}"
    )


def verify_password(password: str, saved: str) -> bool:
    try:
        algorithm, iterations, salt_b64, hash_b64 = saved.split("$")
        if algorithm != "pbkdf2_sha256":
            return False
        dk = hashlib.pbkdf2_hmac(
            "sha256", password.encode(), base64.b64decode(salt_b64), int(iterations)
        )
    except (ValueError, TypeError):
        return False
    # compare_digest: a constant-time comparison, never `==`.
    return hmac.compare_digest(dk, base64.b64decode(hash_b64))


@cache
def decoy_hash() -> str:
    """A hash no password matches, to check against when the email is unknown.

    Without it, "no such account" answered in a millisecond and "wrong password"
    in a fifth of a second, and the difference said who is registered as clearly
    as a different message would. Made once, on first use, from a random
    password that is thrown away.
    """
    return hash_password(secrets.token_urlsafe(32))


def new_token() -> tuple[str, str, str]:
    """Returns (token for the cookie, its hash, when it expires).

    The token only exists in the clear in this return value: the database gets
    the hash.
    """
    token = secrets.token_urlsafe(32)
    expires = (datetime.now(timezone.utc) + timedelta(days=SESSION_DAYS)).isoformat()
    return token, hash_token(token), expires


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()
