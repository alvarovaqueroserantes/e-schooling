"""What stands between the internet and the routes.

On the laptop the BFF listens on loopback and nothing here changes a thing:
every check below is off until its setting turns it on. Behind the Cloudflare
edge (ADR 032) the same process is reachable from the internet, and four
questions have to be answered before any route runs:

  * **Did this come through the edge?** The Worker adds a shared secret. Without
    it a request never went through Access, so it is refused, whatever it asks
    for, except `/health`, which the container's own health check calls from
    inside.
  * **Is a browser on another site asking to change something?** A state-changing
    request whose `Origin` is not ours is refused before it reaches a route.
  * **Is an upload bigger than one file may be?** Refused as the body arrives,
    not after it has been written to a temporary file.
  * **Did something fail that nobody planned for?** The client gets a short
    reference and the log gets the traceback.

Written as plain ASGI middleware rather than `BaseHTTPMiddleware`, which wraps
the response body and breaks streaming. `protect()` adds them in the one order
that works, and `e-schooling/decisions/034-serving-the-app-to-the-internet.md`
says what is enforced here and what at the edge.
"""

from __future__ import annotations

import hashlib
import hmac
import ipaddress
import re
import secrets
import sys
import traceback
from collections.abc import Iterable
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send

sys.path.insert(0, str(Path(__file__).parent.parent / "tools"))
from settings import origin_of  # noqa: E402

#: Set by the Worker, and only by it: it drops whatever a client sends under
#: these names before adding its own.
EDGE_SECRET_HEADER = "x-eschooling-edge-secret"
CLIENT_IP_HEADER = "x-eschooling-client-ip"

#: Answered with or without the secret. The container's health check runs
#: inside the stack, where there is no edge to add it.
OPEN_PATHS = frozenset({"/health"})

#: The methods a cross-site form or script could use to change something.
UNSAFE_METHODS = frozenset({"POST", "PUT", "PATCH", "DELETE"})

#: Room for the multipart framing around one file: the boundaries, the part's
#: headers and a long file name. A file at the cap plus this still passes.
FRAMING_BYTES = 64 * 1024

MB = 1024 * 1024


def _digest(value: bytes) -> bytes:
    return hashlib.sha256(value).digest()


def edge_verified(sent: Iterable[bytes], secret: str | None) -> bool:
    """Whether exactly one secret header came, and it is the right one.

    Compared as SHA-256 digests with `hmac.compare_digest`: constant time, and
    the digests are the same length whatever was sent, so not even the length
    of the secret leaks through timing.
    """
    if not secret:
        return False
    values = list(sent)
    if len(values) != 1:
        return False
    return hmac.compare_digest(_digest(values[0]), _digest(secret.encode()))


def _headers(scope: Scope, name: bytes) -> list[bytes]:
    return [value for key, value in scope.get("headers", []) if key == name]


def client_address(request: Request, secret: str | None) -> str:
    """The address a sign-in is counted against.

    The edge's `X-Eschooling-Client-IP` is believed only when the same request
    carries the right secret; otherwise anybody could send a new address with
    every guess. Without an edge it is the socket peer, which behind the edge is
    the tunnel connector and on the laptop is the browser.
    """
    if edge_verified(_headers(request.scope, EDGE_SECRET_HEADER.encode()), secret):
        forwarded = request.headers.get(CLIENT_IP_HEADER, "").strip()
        try:
            return str(ipaddress.ip_address(forwarded))
        except ValueError:
            pass
    return request.client.host if request.client else "unknown"


class EdgeGate:
    """When an edge is configured, only what came through it is answered."""

    def __init__(self, app: ASGIApp, secret: str | None) -> None:
        self.app = app
        self.secret = secret

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if (
            not self.secret
            or scope["type"] not in ("http", "websocket")
            or scope["path"] in OPEN_PATHS
            or edge_verified(_headers(scope, EDGE_SECRET_HEADER.encode()), self.secret)
        ):
            await self.app(scope, receive, send)
            return
        if scope["type"] == "websocket":
            await send({"type": "websocket.close", "code": 1008})
            return
        # Deliberately says nothing about the header or the secret: whoever is
        # knocking on the tunnel directly learns only that this is not the door.
        response = JSONResponse(
            {"detail": "this service only answers through its public address"},
            status_code=403,
        )
        await response(scope, receive, send)


class SameOrigin:
    """A browser on another site cannot make this change anything.

    The session cookie is `SameSite=Lax`, which already keeps it off most
    cross-site requests; this is the second lock, and the one that does not
    depend on a browser's cookie rules. It looks only at requests that carry an
    `Origin`: a script or `curl` sends none and is not a browser another site
    can borrow, and same-origin pages send ours.
    """

    def __init__(self, app: ASGIApp, allowed: Iterable[str]) -> None:
        self.app = app
        # An entry that is not an origin at all normalises to "", and must not
        # become the thing a malformed header matches.
        self.allowed = frozenset(filter(None, (origin_of(o) for o in allowed)))

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "http" and scope["method"] in UNSAFE_METHODS:
            sent = _headers(scope, b"origin")
            if any(origin_of(value.decode("latin-1")) not in self.allowed for value in sent):
                response = JSONResponse(
                    {"detail": "changes are only accepted from this site's own pages"},
                    status_code=403,
                )
                await response(scope, receive, send)
                return
        await self.app(scope, receive, send)


class UploadLimit:
    """An upload bigger than one file may be is refused as it arrives.

    FastAPI reads the whole multipart body into temporary files before the
    route runs, so a check inside the route comes after the disk has been
    filled. This one comes before: a declared `Content-Length` over the cap is
    answered at once, and a body without one is counted as it streams in.

    The cap is per request, and the product sends one file per request, so it
    is the per-file cap plus the framing around one file. Behind the Cloudflare
    Free plan nothing over 100 MB gets through anyway, and when it is cut there
    it is cut without a response the product could explain.
    """

    def __init__(self, app: ASGIApp, limit_mb: int | None, paths: re.Pattern[str]) -> None:
        self.app = app
        self.limit_mb = limit_mb
        self.limit = limit_mb * MB + FRAMING_BYTES if limit_mb else None
        self.paths = paths

    def refusal(self) -> str:
        return (
            f"that upload is larger than {self.limit_mb} MB; send one file at a "
            f"time, each at most {self.limit_mb} MB"
        )

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        limit = self.limit
        if (
            limit is None
            or scope["type"] != "http"
            or scope["method"] != "POST"
            or not self.paths.fullmatch(scope["path"])
        ):
            await self.app(scope, receive, send)
            return

        declared = _headers(scope, b"content-length")
        try:
            size = int(declared[0]) if declared else None
        except ValueError:
            size = None
        if size is not None and size > limit:
            response = JSONResponse({"detail": self.refusal()}, status_code=413)
            await response(scope, receive, send)
            return

        seen = 0

        async def counted() -> Message:
            nonlocal seen
            message = await receive()
            if message["type"] == "http.request":
                seen += len(message.get("body", b""))
                if seen > limit:
                    # Raised inside the form parser, which FastAPI lets through
                    # as the 413 it is.
                    raise HTTPException(413, self.refusal())
            return message

        await self.app(scope, counted, send)


class Sanitized:
    """An unexpected failure: a reference for the client, the detail for the log.

    Before this, a rejected database statement went back over HTTP trimmed to
    300 characters, which is useful while debugging and is also the database
    describing itself to whoever asked. Now the client reads a line with an
    eight-character reference, and the same reference opens the traceback in
    the service log.

    Only for failures nobody planned for. An `HTTPException` is an answer the
    product meant to give, like "wrong email or password", and FastAPI turns it
    into a response before it gets here.
    """

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        started = False

        async def watched(message: Message) -> None:
            nonlocal started
            if message["type"] == "http.response.start":
                started = True
            await send(message)

        try:
            await self.app(scope, receive, watched)
        except Exception as error:
            reference = secrets.token_hex(4)
            # The route's template and not the path: a path can carry a child's
            # token or a reset token, and those do not belong in a log.
            route = getattr(scope.get("route"), "path", None) or "an unmatched path"
            print(
                f"  error {reference} on {scope.get('method')} {route}",
                file=sys.stderr,
                flush=True,
            )
            traceback.print_exception(error, file=sys.stderr)
            if started:
                # Half a response has gone out; the only honest thing left is to
                # let the server close the connection.
                raise
            response = JSONResponse(
                {
                    "detail": f"something went wrong on the server (reference {reference})",
                    "reference": reference,
                },
                status_code=500,
            )
            await response(scope, receive, send)


def protect(
    app: FastAPI,
    *,
    edge_secret: str | None,
    public_origin: str,
    cors_origins: Iterable[str],
    upload_limit_mb: int | None,
    upload_paths: re.Pattern[str],
) -> None:
    """Wraps the app in all of the above, in the one order that works.

    Starlette runs the middleware added last first, so they are added from the
    inside out:

    1. `Sanitized`, innermost, so its 500 still passes through CORS and a
       cross-origin page on the laptop can read the reference.
    2. `UploadLimit`, inside CORS for the same reason: a 413 nobody can read
       is a failure that looks like a network error.
    3. CORS, which answers preflights.
    4. `SameOrigin`, before any route can change anything.
    5. `EdgeGate`, outermost: without the secret nothing else runs at all.
    """
    cors = list(cors_origins)
    app.add_middleware(Sanitized)
    app.add_middleware(UploadLimit, limit_mb=upload_limit_mb, paths=upload_paths)
    app.add_middleware(
        CORSMiddleware,
        # Explicit origins, not a wildcard: with `*` browsers reject credentialed
        # requests, and the session travels in a cookie.
        allow_origins=cors,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.add_middleware(SameOrigin, allowed=[public_origin, *cors])
    app.add_middleware(EdgeGate, secret=edge_secret)
