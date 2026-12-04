"""Resetting a password without email, because email is not needed here.

Since phase E, `account.py` had been saying that the product “cannot reset a
password yet”, and that a forgotten one locks whoever created the account out of
their own material. Email is still held up with the lawyer.

And it turns out it is not needed. **This is self-hosted: whoever is locked out
owns the machine.** They can open a terminal and issue themselves a single-use
link. That is not a way around email: proving you are the owner by running
something on your own computer is stronger proof than receiving a message in an
inbox that could be open in three other places.

What is needed is for the link to behave like a password reset link:

  * it is stored as **sha256 and never in the clear**, like the sessions. A
    stolen database must not carry the keys to get in.
  * it is **single-use**, and issuing a new one kills the earlier ones —
    otherwise the link left in the terminal history three weeks ago still works.
  * it **expires in half an hour**, which is plenty of time to get from the
    terminal to the browser and too little for it to be left lying around.
  * and changing the password **closes every session of that account**. That is
    the one that matters: if somebody had a session open, changing the password
    has to throw them out. A reset that leaves whoever was already in still
    inside has not recovered anything.
"""

from __future__ import annotations

import secrets
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
sys.path.insert(0, str(Path(__file__).parent.parent / "tools"))
from auth import hash_password, hash_token  # noqa: E402
from migrate import rows  # noqa: E402

#: Half an hour. Enough to get from the terminal to the browser, too little for a
#: link forgotten in a tab to still work tomorrow.
MINUTES = 30

#: The same as the sign-up screen asks for. Repeated here rather than imported
#: because these are two rules that happen to agree, not one: loosening sign-up
#: should not loosen password resets without somebody deciding to.
MINIMUM = 8


def escaped(value: str) -> str:
    return str(value).replace("\\", "\\\\").replace('"', '\\"')


def link(web: str, token: str) -> str:
    """The address that opens the reset screen with this token.

    `web` is where the product's pages are: `settings.WEB_URL` unless whoever
    issues the link says otherwise. Built here, once, so the terminal and
    anything else that ever prints one agree on its shape.
    """
    return f"{web.rstrip('/')}/reset?t={token}"


def issue(email: str) -> str | None:
    """A single-use token for that account, or `None` if it does not exist.

    It returns the token in the clear **once**: the database keeps only its
    sha256. If it is lost, another one is issued; there is no way to recover it,
    and that is exactly the property wanted.
    """
    accounts = rows(f'SELECT id FROM family_account WHERE email = "{escaped(email)}";')
    if not accounts:
        return None
    account = str(accounts[0]["id"])

    # The earlier ones stop working. The link left in the terminal history three
    # weeks ago is exactly the one that must not keep working once somebody asks
    # for a new one.
    rows(f"DELETE password_reset WHERE account = {account};")

    token = secrets.token_urlsafe(32)
    expires = (datetime.now(timezone.utc) + timedelta(minutes=MINUTES)).isoformat()
    rows(
        f"CREATE password_reset SET account = {account}, "
        f'token_hash = "{hash_token(token)}", expires = <datetime>"{expires}";'
    )
    return token


def valid_row(token: str) -> dict | None:
    """The row for that token if it works right now, or `None`.

    It is looked up by the hash and not by the token, which is what the session
    does too: what travels is not what is stored.
    """
    if not token:
        return None
    found = rows(
        f'SELECT * FROM password_reset WHERE token_hash = "{hash_token(token)}";'
    )
    if not found:
        return None
    row = found[0]
    if row.get("used"):
        return None
    expires = str(row.get("expires") or "")
    try:
        when = datetime.fromisoformat(expires.replace("Z", "+00:00"))
    except ValueError:
        return None
    if when <= datetime.now(timezone.utc):
        return None
    return row


def is_valid(token: str) -> bool:
    """Whether that link still works. The screen asks this before asking for anything.

    So as not to show a password form that is going to be rejected: someone who
    arrives with an expired link has to find out before thinking up a new
    password, not after.
    """
    return valid_row(token) is not None


def change(token: str, password: str) -> dict:
    """Uses up the token and changes the password. Returns what happened.

    The order matters: first the token is checked, then the password, and only
    then is anything written. And closing the sessions comes last, because until
    the new password is in place there is nothing to protect.
    """
    row = valid_row(token)
    if not row:
        return {"ok": False, "why": "expired"}
    if len(password or "") < MINIMUM:
        return {"ok": False, "why": "short"}

    account = str(row["account"])
    rows(
        f'UPDATE {account} SET password_hash = "{escaped(hash_password(password))}";'
    )
    # Used up. Before the sessions are closed, so that a failure halfway through
    # does not leave a live token behind with the password already changed.
    rows(f'UPDATE {row["id"]} SET used = time::now();')
    # And everybody out. If somebody had a session open, changing the password has
    # to throw them out: a reset that leaves whoever was already in still inside
    # has not recovered anything.
    closed = rows(f"DELETE eschooling_session WHERE account = {account} RETURN BEFORE;")
    return {"ok": True, "sessions_closed": len(closed)}
