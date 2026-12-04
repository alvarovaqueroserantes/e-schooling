"""Creating a family account, changing its password, and getting back in.

An account whose password has been forgotten locks whoever created it out of
their own material, and the product cannot send an email to fix that — that part
is still with the lawyer.

**`--reset` is the answer, and it is not a workaround for the missing email.**
This is self-hosted: whoever is locked out *owns the machine*. Running a command
on your own computer is a stronger proof of ownership than receiving a message in
an inbox that might be open in three other places. So this issues a one-time link
and the password gets set in the browser, where a password field belongs.

The password is asked for at the keyboard and not echoed, so it does not end up
in the shell history. It is never stored in the clear: what is saved is the
pbkdf2 hash the service uses.

Usage:
    uv run python e-schooling/tools/account.py --email you@example.com --create
    uv run python e-schooling/tools/account.py --email you@example.com --change
    uv run python e-schooling/tools/account.py --email you@example.com --reset [--web URL]
    uv run python e-schooling/tools/account.py --list

Without `--web`, the reset link is built on `ESCHOOLING_PUBLIC_URL`, so inside
the LIVE stack it already points at the public address. On the laptop that
variable is the BFF's own port, which serves no pages, and the link keeps
pointing at the product on :3001 (`settings.web_url`).
"""

from __future__ import annotations

import argparse
import getpass
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
sys.path.insert(0, str(Path(__file__).parent.parent / "server"))
import recover  # noqa: E402
import settings  # noqa: E402
from auth import hash_password  # noqa: E402
from migrate import rows  # noqa: E402


def escaped(value: str) -> str:
    return value.replace("\\", "\\\\").replace('"', '\\"')


def ask_password() -> str:
    first = getpass.getpass("Password (at least 8 characters): ")
    if len(first) < 8:
        raise SystemExit("too short")
    if first != getpass.getpass("Repeat it: "):
        raise SystemExit("they do not match")
    return first


def parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser()
    ap.add_argument("--email")
    ap.add_argument("--create", action="store_true")
    ap.add_argument("--change", action="store_true")
    ap.add_argument("--list", action="store_true")
    ap.add_argument("--reset", action="store_true",
                    help="issues a one-time link to set the password in the browser")
    ap.add_argument("--web", default=settings.WEB_URL,
                    help="where the product lives, to build the link "
                         f"(default: {settings.WEB_URL}, from ESCHOOLING_PUBLIC_URL)")
    return ap


def main() -> int:
    ap = parser()
    args = ap.parse_args()

    if args.list:
        for c in rows("SELECT email, created, last_seen, guardian FROM family_account;"):
            guardian = c.get("guardian") or "no adult linked"
            print(f"  {c['email']:32} adult: {guardian}")
        return 0

    if not args.email or not (args.create or args.change or args.reset):
        ap.error("give --email and one of --create, --change or --reset (or use --list)")

    email = args.email.strip().lower()
    existing = rows(f'SELECT id FROM family_account WHERE email = "{escaped(email)}";')

    if args.reset:
        # Whether the account exists is not said before issuing: the result says
        # it, and whoever runs this is in their own terminal.
        token = recover.issue(email)
        if not token:
            raise SystemExit(f"there is no account with {email}")
        print(f"\nOpen this in the browser; it expires in {recover.MINUTES} minutes:\n")
        print(f"  {recover.link(args.web, token)}\n")
        # Said here and not only on the screen: whoever runs this is who is going
        # to lose their session, and finding out afterwards is worse.
        print("Setting the password will close every open session of that account.")
        return 0

    if args.create:
        if existing:
            raise SystemExit(f"an account with {email} already exists; use --change")
        key = hash_password(ask_password())
        rows(f'CREATE family_account SET email = "{escaped(email)}", password_hash = "{key}";')
        print(f"account created: {email}")
        return 0

    if not existing:
        raise SystemExit(f"there is no account with {email}")
    key = hash_password(ask_password())
    rows(f'UPDATE {existing[0]["id"]} SET password_hash = "{key}";')
    # Changing the password closes open sessions: if it is being changed
    # because somebody else got in, leaving them alive would fix nothing.
    rows(f'DELETE eschooling_session WHERE account = {existing[0]["id"]};')
    print(f"password changed and sessions closed: {email}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
