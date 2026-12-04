"""Where this installation reads its environment. The only place.

Until now every default lived inline at the place that used it, which was fine
while everything ran on one laptop and every answer was `localhost`. It stopped
being fine for three reasons, all of them found by reading the code rather than
by anything breaking:

  * **Three of those defaults were written down more than once.** The uploads
    folder in two files, the audio folder in two, the Ollama address in three.
    Two copies of a constant is one constant and one future disagreement.
  * **One of them was already wrong.** `backup.py` had `127.0.0.1:8000` typed
    into it and ignored `SURREAL_URL` entirely, so the backup could only ever
    run on the same machine as the database — on any other it would have
    quietly backed up nothing, or refused.
  * And none of them could be a different answer on a different machine, which
    is the whole point of the move off the laptop.

**This module changes nothing today.** Every default here is the value that was
hardcoded before it existed. Run with no environment set and you get exactly
the installation that already works — that is the acceptance test for this
file, and `tests/eschooling/test_settings.py` is where it is written down.

What belongs here: anything that is a different answer on another machine.
Ports, hosts, filesystem roots, the two cookie flags that have to flip the day
this is served over HTTPS rather than over loopback, and the switches that
decide what the internet may reach once it is (stage 2B). Those switches are
validated as they are read: a typo in one of them stops the process instead of
quietly opening or closing something.

What does not: anything the database already knows. The model to use, the
window it takes, the transformation to run — those live in rows, and putting
them here as well would make two sources of truth for one answer.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Literal, cast
from urllib.parse import urlsplit

#: What counts as yes. Written out rather than `bool(value)` because the string
#: "false" is true and that is the classic way to ship a cookie with the wrong
#: flag and not notice for a week.
YES = {"1", "true", "yes", "on", "si", "sí"}  # english-guard: allow

#: What counts as no, for the switches that refuse anything else.
NO = {"0", "false", "no", "off"}


def truthy(value: str | None, default: bool = False) -> bool:
    if value is None or not value.strip():
        return default
    return value.strip().lower() in YES


def flag(name: str, default: bool, raw: str | None = None) -> bool:
    """A switch that has to say yes or no, or be left unset.

    `truthy` reads anything it does not recognise as no, which is the safe
    reading for a cookie flag nobody set. For the switches that decide what the
    internet can reach it is not: `ESCHOOLING_API_DOCS=flase` would quietly mean
    one thing and `ESCHOOLING_SIGNUP_OPEN=ture` another, and neither typo would
    ever be noticed. So an unknown value stops the process and names the switch.
    """
    value = os.environ.get(name) if raw is None else raw
    if value is None or not value.strip():
        return default
    folded = value.strip().lower()
    if folded in YES:
        return True
    if folded in NO:
        return False
    raise SystemExit(f"{name} is “{value.strip()}”; it has to be true or false.")


def whole(
    name: str, default: int | None, low: int, high: int, raw: str | None = None
) -> int | None:
    """A whole number inside a range, or the default when it is unset.

    The range is part of the setting's meaning, not decoration: a login window
    of 0 seconds is no limit at all, and an upload cap of 9500 MB is a typo for
    95. Both are refused at startup with the range said out loud.
    """
    value = os.environ.get(name) if raw is None else raw
    if value is None or not value.strip():
        return default
    try:
        number = int(value.strip())
    except ValueError:
        raise SystemExit(
            f"{name} is “{value.strip()}”; it has to be a whole number from "
            f"{low} to {high}."
        ) from None
    if not low <= number <= high:
        raise SystemExit(
            f"{name} is {number}; it has to be a whole number from {low} to {high}."
        )
    return number


def _path(name: str, fallback: Path) -> Path:
    raw = os.environ.get(name, "").strip()
    return Path(raw).expanduser() if raw else fallback


# --------------------------------------------------------------- filesystem

#: The checkout, which today is also the data root. Kept as its own name
#: because the two stop being the same thing the moment the code is in an image
#: and the data is on a volume.
CODE_ROOT = Path(__file__).resolve().parents[2]

DATA_ROOT = _path("ESCHOOLING_DATA_ROOT", CODE_ROOT / "data")

#: What the family uploaded. Served only through `/api/material/{id}/file`,
#: never mounted statically — see the containment check at its route.
UPLOADS = _path("ESCHOOLING_UPLOADS", DATA_ROOT / "uploads")

#: What the read-aloud produced. Beside the uploads for the same reason: it is
#: data the family made, not something that came with the code.
AUDIO = _path("ESCHOOLING_AUDIO", DATA_ROOT / "audio")

#: Where `backup.py` writes. Outside `data/` on purpose: a backup that lives
#: inside the thing it is backing up is not a backup.
BACKUPS = _path("ESCHOOLING_BACKUPS", CODE_ROOT / "backups")


# ------------------------------------------------------------------ models

#: The local model daemon. Three files had this typed into them; now they read
#: it from here. Still `localhost` by default, because that is where it is.
OLLAMA = (os.environ.get("ESCHOOLING_OLLAMA_URL") or "http://localhost:11434").rstrip("/")


# ------------------------------------------------------------------ serving

#: Loopback by default, which is what it was. In a container this has to be
#: `0.0.0.0` or nothing outside the container can reach it — and the failure
#: mode is a service that starts cleanly, reports healthy to itself, and
#: answers nobody.
HOST = os.environ.get("ESCHOOLING_HOST", "127.0.0.1")

PORT = int(os.environ.get("ESCHOOLING_PORT") or os.environ.get("PORT") or 5056)

#: The origins allowed to send the session cookie. A wildcard is not an option:
#: browsers refuse a credentialed request against `*`, so this list is the
#: mechanism, not a precaution.
DEV_ORIGINS = (
    "http://localhost:3000", "http://127.0.0.1:3000",   # technical panel
    "http://localhost:3001", "http://127.0.0.1:3001",   # our own product
)


def origins(raw: str | None = None) -> list[str]:
    """The allowed origins, comma-separated, or the two dev pairs if unset.

    Trailing slashes are stripped because `Origin` headers never carry one and
    an entry that does will silently never match — a CORS failure that looks
    exactly like a missing entry and takes an afternoon to find.

    **Set-but-empty is refused rather than defaulted**, and that distinction is
    the whole reason this is a function. `ESCHOOLING_CORS_ORIGINS=","` is a
    typo, and parsing it to an empty list means *no origin is allowed* — the
    browser blocks every request and the server logs nothing, because as far as
    it is concerned it answered correctly. Unset means "nobody configured
    this", which is the laptop and is fine. Set to nothing usable means
    somebody tried and got it wrong, which is worth stopping for.
    """
    configured = raw is not None or "ESCHOOLING_CORS_ORIGINS" in os.environ
    raw = os.environ.get("ESCHOOLING_CORS_ORIGINS") if raw is None else raw
    if not raw or not raw.strip():
        if configured and raw is not None:
            raise SystemExit(
                "ESCHOOLING_CORS_ORIGINS is set but empty. Unset it to allow "
                "the local pairs, or list the origins that may sign in — an "
                "empty list allows nobody and fails silently in the browser."
            )
        return list(DEV_ORIGINS)
    found = [o.strip().rstrip("/") for o in raw.split(",") if o.strip()]
    if not found:
        raise SystemExit(
            f"ESCHOOLING_CORS_ORIGINS is “{raw}”, which lists no origin. An "
            "empty list allows nobody: the browser blocks every request and "
            "the server never sees an error."
        )
    return found


CORS_ORIGINS = origins()


def origin_of(url: str) -> str:
    """The origin of an address, written the way a browser's `Origin` header is.

    Lowercase scheme and host, no path, no trailing slash, and the port only
    when it is not the scheme's own: a browser sends `https://host`, never
    `https://host:443/`, and an allow-list entry written the second way would
    never match.
    """
    try:
        parts = urlsplit(url.strip())
        port = parts.port
    except ValueError:
        # A malformed header, such as `http://[::1`. It matches nothing.
        return ""
    scheme = parts.scheme.lower()
    host = parts.hostname or ""
    if not scheme or not host:
        return ""
    if ":" in host:
        host = f"[{host}]"
    if port is None or (scheme, port) in (("http", 80), ("https", 443)):
        return f"{scheme}://{host}"
    return f"{scheme}://{host}:{port}"


def public_url(raw: str | None = None) -> str:
    """The address the child's links and the reset links are built from.

    Set but empty reads as unset. A value that is not an http or https address
    is refused: every link built from it would be broken, and the family would
    be the one to find out, from a link that goes nowhere.
    """
    value = os.environ.get("ESCHOOLING_PUBLIC_URL") if raw is None else raw
    if value is None or not value.strip():
        return "http://localhost:5056"
    value = value.strip().rstrip("/")
    parts = urlsplit(value)
    if parts.scheme not in ("http", "https") or not parts.hostname:
        raise SystemExit(
            f"ESCHOOLING_PUBLIC_URL is “{value}”; it has to be an http or https "
            "address, such as https://eschooling.example.org."
        )
    return value


#: The public address the child's link is built from, and since stage 2B the
#: password-reset link too. `product.py` used to read it on its own; it reads it
#: from here now.
PUBLIC_URL = public_url()

#: What the browser sends as `Origin` for a page served from that address.
PUBLIC_ORIGIN = origin_of(PUBLIC_URL)

#: The loopback names the laptop's default is written with.
LOOPBACK = ("localhost", "127.0.0.1")


def web_url(public: str) -> str:
    """Where the product's own pages are, for a link a terminal prints.

    Behind the edge it is the public address itself: one origin serves both the
    pages and the BFF, so `/reset` is on it. On the laptop the public address is
    the BFF's own port, 5056, which serves no pages at all; the product is on
    3001, which is where the reset link has always pointed. That one case is
    translated, and nothing else is guessed.
    """
    parts = urlsplit(public)
    if parts.hostname in LOOPBACK and parts.port == 5056:
        return f"{parts.scheme}://{parts.hostname}:3001"
    return public


WEB_URL = web_url(PUBLIC_URL)


# ------------------------------------------------------- facing the internet
#
# Stage 2B. Every default below is what the laptop did before these existed:
# open sign-up, the API docs served, no edge in front, no upload cap beyond the
# per-kind ones in `app.py`. The LIVE stack sets them in `.env.live`; see
# `e-schooling/decisions/034-serving-the-app-to-the-internet.md`.

#: Whether `POST /api/auth/register` creates accounts. Closed on the internet,
#: where the owner creates the evaluator's account from a terminal.
SIGNUP_OPEN = flag("ESCHOOLING_SIGNUP_OPEN", default=True)

#: Whether `/docs`, `/redoc` and `/openapi.json` are served. A map of every
#: route is a convenience on the laptop and a head start for anyone else.
API_DOCS = flag("ESCHOOLING_API_DOCS", default=True)

#: Failed sign-ins one client address gets per window before a 429.
LOGIN_ATTEMPTS = cast(int, whole("ESCHOOLING_LOGIN_ATTEMPTS", 10, low=1, high=1000))

#: The window those attempts are counted over. Under a minute it slows nobody.
LOGIN_WINDOW_SECONDS = cast(
    int, whole("ESCHOOLING_LOGIN_WINDOW_SECONDS", 900, low=60, high=86400)
)

#: A hard cap on any single uploaded file, in MB, or None to keep the per-kind
#: caps alone. At most 500, the largest of those: a bigger cap would change
#: nothing, so it is a typo.
MAX_UPLOAD_MB = whole("ESCHOOLING_MAX_UPLOAD_MB", None, low=1, high=500)

#: The shortest edge secret accepted. A real one is long and random; this only
#: stops a placeholder such as `x` from passing for protection.
EDGE_SECRET_MINIMUM = 8


def edge_secret(raw: str | None = None) -> str | None:
    """The secret the Worker sends, or None when there is no edge in front.

    Never echoed, not even in the refusal: a startup error lands in a log, and
    a secret in a log is a secret that has to be rotated. Set but empty reads
    as unset, the same as every other setting here.
    """
    value = os.environ.get("ESCHOOLING_EDGE_SECRET") if raw is None else raw
    if value is None or not value.strip():
        return None
    value = value.strip()
    if any(not ("!" <= c <= "~") for c in value):
        raise SystemExit(
            "ESCHOOLING_EDGE_SECRET has a space or a character that cannot travel "
            "in an HTTP header. Use letters, digits and punctuation only."
        )
    if len(value) < EDGE_SECRET_MINIMUM:
        raise SystemExit(
            f"ESCHOOLING_EDGE_SECRET is shorter than {EDGE_SECRET_MINIMUM} "
            "characters. Use a long random value, the same one the Worker has as "
            "EDGE_SHARED_SECRET."
        )
    return value


#: When set, only requests carrying it (and `/health`) are answered.
EDGE_SECRET = edge_secret()


# ------------------------------------------------------------------ cookies

#: The three values a browser understands. `Literal` rather than `str` because
#: Starlette's `set_cookie` takes exactly these, and a typo should be a type
#: error here rather than a cookie the browser discards at the other end.
SameSite = Literal["lax", "strict", "none"]
SAMESITE_VALUES = ("lax", "strict", "none")

COOKIE_SECURE = truthy(os.environ.get("ESCHOOLING_COOKIE_SECURE"), default=False)


def check_cookie(samesite: str, secure: bool) -> None:
    """Refuses a cookie configuration a browser would silently drop.

    `SameSite=None` without `Secure` is not a warning: Chrome and Safari reject
    the cookie outright and say nothing the server can see. The symptom is that
    signing in appears to work and every subsequent request is a 401 — which
    reads as broken auth, and is not.

    It is the same rule as everywhere else here: fail where the cause is,
    rather than let a silent failure be discovered three layers away.
    """
    if samesite not in SAMESITE_VALUES:
        raise SystemExit(
            f"ESCHOOLING_COOKIE_SAMESITE is “{samesite}”; it has to be "
            "lax, strict or none."
        )
    if samesite == "none" and not secure:
        raise SystemExit(
            "ESCHOOLING_COOKIE_SAMESITE=none needs ESCHOOLING_COOKIE_SECURE=1. "
            "Browsers drop a SameSite=None cookie that is not Secure, without "
            "telling the server, and every request after signing in comes back "
            "401."
        )


#: Checked at import, not at first use. A bad value here is a configuration
#: mistake, and the moment to say so is when the process starts — not when the
#: first family tries to sign in and the browser throws the cookie away.
COOKIE_SAMESITE: SameSite = cast(
    SameSite,
    (os.environ.get("ESCHOOLING_COOKIE_SAMESITE") or "lax").strip().lower(),
)
check_cookie(COOKIE_SAMESITE, COOKIE_SECURE)


def check_public_cookie(public: str, secure: bool) -> None:
    """Refuses an https address with a session cookie that is not `Secure`.

    A refusal and not a warning. Nothing would visibly break: the browser keeps
    a cookie without `Secure` over https just fine. What changes is that the
    session could also travel over plain http, and a warning printed at startup
    is a line nobody reads in a container log. The LIVE stack is the one place
    this matters, and failing to start is the one signal it cannot miss.
    """
    if urlsplit(public).scheme == "https" and not secure:
        raise SystemExit(
            "ESCHOOLING_PUBLIC_URL is https but ESCHOOLING_COOKIE_SECURE is not "
            "on. Set ESCHOOLING_COOKIE_SECURE=true, or the session cookie could "
            "travel without TLS."
        )


check_public_cookie(PUBLIC_URL, COOKIE_SECURE)
