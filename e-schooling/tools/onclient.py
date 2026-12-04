"""The single client towards the Open Notebook API.

There used to be three copies of `API = "http://localhost:5055"` and none of them
sent an authentication header. They worked only because `OPEN_NOTEBOOK_PASSWORD`
was not set, and then the inherited middleware disables auth entirely. The day it
was turned on — part of closing the security — all five tools would have stopped
working at once, and the failure would have been a 401 halfway through a
nine-minute job.

So the address and the credential live in one place, are read from the
environment, and every request goes through here.

The inherited API's password is a machine credential: it identifies the process,
not a person. What identifies people is the eSchooling session, which lives in
the BFF and never shares this secret with the browser.
"""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
import uuid

BASE = os.environ.get("OPEN_NOTEBOOK_URL", "http://localhost:5055").rstrip("/")


def _headers(extra: dict[str, str] | None = None) -> dict[str, str]:
    headers = dict(extra or {})
    # Read on every call, not at import time: that way turning the password on
    # does not force a restart of long-running processes like the worker.
    password = os.environ.get("OPEN_NOTEBOOK_PASSWORD")
    if password:
        headers["Authorization"] = f"Bearer {password}"
    return headers


def _open(req: urllib.request.Request, timeout: int):
    try:
        return urllib.request.urlopen(req, timeout=timeout)
    except urllib.error.HTTPError as e:
        if e.code == 401:
            raise RuntimeError(
                "The Open Notebook API rejected the credential (401). "
                "Check OPEN_NOTEBOOK_PASSWORD in this process's environment."
            ) from e
        raise


def get(path: str, timeout: int = 120):
    req = urllib.request.Request(f"{BASE}{path}", headers=_headers())
    with _open(req, timeout) as answer:
        return json.load(answer)


def post(path: str, payload: dict, timeout: int = 3600):
    req = urllib.request.Request(
        f"{BASE}{path}",
        data=json.dumps(payload).encode(),
        headers=_headers({"Content-Type": "application/json"}),
        method="POST",
    )
    with _open(req, timeout) as answer:
        return json.load(answer)


def put(path: str, payload: dict, timeout: int = 120):
    req = urllib.request.Request(
        f"{BASE}{path}",
        data=json.dumps(payload).encode(),
        headers=_headers({"Content-Type": "application/json"}),
        method="PUT",
    )
    with _open(req, timeout) as answer:
        return json.load(answer)


def delete(path: str, timeout: int = 120) -> None:
    req = urllib.request.Request(
        f"{BASE}{path}", headers=_headers(), method="DELETE"
    )
    with _open(req, timeout):
        return None


def post_multipart(path: str, fields: dict[str, str], timeout: int = 900):
    """Multipart by hand: the sources endpoint does not take JSON for files.

    Mind two quirks of the inherited endpoint: lists travel as JSON strings and
    booleans as "true"/"false", not as real booleans.
    """
    boundary = "----eschooling" + uuid.uuid4().hex
    body = b""
    for key, value in fields.items():
        body += (
            f"--{boundary}\r\n"
            f'Content-Disposition: form-data; name="{key}"\r\n\r\n{value}\r\n'
        ).encode()
    body += f"--{boundary}--\r\n".encode()
    req = urllib.request.Request(
        f"{BASE}{path}",
        data=body,
        headers=_headers({"Content-Type": f"multipart/form-data; boundary={boundary}"}),
        method="POST",
    )
    with _open(req, timeout) as answer:
        return json.load(answer)
