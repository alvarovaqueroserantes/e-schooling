"""Measure what the Cloudflare edge does to real traffic, end to end.

Runs against the public workers.dev URL while the probe servers answer behind
the tunnel. Every check prints what it saw; nothing is inferred.

    python check_edge.py https://eschooling-spike.<subdomain>.workers.dev
    python check_edge.py <url> --only offline     # with the tunnel stopped
"""

from __future__ import annotations

import argparse
import hashlib
import http.cookiejar
import json
import time
import urllib.error
import urllib.request

MB = 1024 * 1024
FILE_SIZE = 20 * MB

#: Cloudflare answers the default `Python-urllib` signature with error 1010
#: (banned browser signature) before the Worker ever runs. Browsers are not
#: affected; this script just has to say who it is.
USER_AGENT = "eschooling-edge-check/1.0"


def deterministic_chunks(total: int, chunk: int = MB):
    """Yield `total` bytes where byte i is i % 251, one chunk at a time."""
    position = 0
    while position < total:
        size = min(chunk, total - position)
        yield bytes((i % 251) for i in range(position, position + size))
        position += size


def expected_sha256(total: int) -> str:
    digest = hashlib.sha256()
    for block in deterministic_chunks(total):
        digest.update(block)
    return digest.hexdigest()


class Edge:
    def __init__(self, base: str) -> None:
        self.base = base.rstrip("/")
        self.jar = http.cookiejar.CookieJar()
        self.opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(self.jar))

    def call(self, method: str, path: str, data=None, headers: dict | None = None, timeout: float = 180):
        headers = {"User-Agent": USER_AGENT, **(headers or {})}
        request = urllib.request.Request(self.base + path, data=data, method=method, headers=headers)
        started = time.monotonic()
        try:
            with self.opener.open(request, timeout=timeout) as response:
                body = response.read()
                return response.status, dict(response.headers.items()), body, time.monotonic() - started
        except urllib.error.HTTPError as error:
            return error.code, dict(error.headers.items()), error.read(), time.monotonic() - started
        except (urllib.error.URLError, OSError) as error:
            # A connection the edge closes mid-request (an oversized upload, a
            # timeout) is a result to report, not a reason to stop the run.
            reason = getattr(error, "reason", error)
            return 0, {}, f"connection error: {reason}".encode(), time.monotonic() - started


def report(name: str, ok: bool, detail: str) -> dict:
    print(f"[{'PASS' if ok else 'FAIL'}] {name}: {detail}", flush=True)
    return {"check": name, "ok": ok, "detail": detail}


def run(edge: Edge, only: set[str] | None) -> list[dict]:
    results: list[dict] = []

    def wanted(name: str) -> bool:
        return not only or name in only

    if wanted("routing"):
        for path, role in (("/", "web"), ("/sign-in", "web"), ("/api/health", "api"), ("/learn/token-123", "api")):
            status, _, body, seconds = edge.call("GET", path)
            # The probe answers unknown paths with a 404 that still names its
            # role, so the role is what proves where the request was routed.
            try:
                seen = json.loads(body).get("role")
            except ValueError:
                seen = None
            results.append(report("routing", seen == role, f"{path} -> {status} role={seen} in {seconds:.2f}s"))

    if wanted("headers"):
        status, _, body, _ = edge.call("GET", "/api/echo-headers")
        seen = {k.lower(): v for k, v in json.loads(body)["headers"].items()} if status == 200 else {}
        detail = {k: seen.get(k) for k in ("host", "x-forwarded-host", "x-forwarded-proto", "x-eschooling-client-ip", "cf-connecting-ip")}
        ok = bool(seen.get("x-forwarded-host")) and seen.get("x-forwarded-proto") == "https" and bool(seen.get("x-eschooling-client-ip"))
        results.append(report("headers", ok, json.dumps(detail)))

    if wanted("cookie"):
        status, headers, _, _ = edge.call("POST", "/api/login", data=b"{}", headers={"Content-Type": "application/json"})
        set_cookie = headers.get("Set-Cookie", "")
        status2, _, body2, _ = edge.call("GET", "/api/whoami")
        echoed = json.loads(body2).get("cookies", {}) if status2 == 200 else {}
        ok = status == 200 and "HttpOnly" in set_cookie and "Secure" in set_cookie and echoed.get("probe_session") == "spike-ok"
        results.append(report("cookie", ok, f"set-cookie={set_cookie!r} echoed={echoed}"))

    if wanted("upload"):
        for megabytes, expect_ok in ((90, True), (110, False)):
            total = megabytes * MB
            status, headers, body, seconds = edge.call(
                "POST", "/api/upload", data=deterministic_chunks(total),
                headers={"Content-Type": "application/octet-stream", "Content-Length": str(total)}, timeout=900,
            )
            if expect_ok:
                payload = json.loads(body) if status == 200 else {}
                ok = status == 200 and payload.get("bytes") == total and payload.get("sha256") == expected_sha256(total)
                results.append(report(f"upload_{megabytes}mb", ok, f"status={status} bytes={payload.get('bytes')} in {seconds:.1f}s"))
            else:
                # Refused is the expected outcome: a clean 413, or the edge closing
                # the connection before the body is read (status 0). A 200 means
                # the limit is not where we think it is.
                snippet = body[:120].decode("utf-8", "replace").replace("\n", " ")
                results.append(report(f"upload_{megabytes}mb", status in (0, 413), f"status={status} after {seconds:.1f}s type={headers.get('Content-Type')} body={snippet!r}"))

    if wanted("range"):
        start, end = 10 * MB, 10 * MB + 1023
        status, headers, body, _ = edge.call("GET", "/api/file", headers={"Range": f"bytes={start}-{end}"})
        ok = status == 206 and headers.get("Content-Range") == f"bytes {start}-{end}/{FILE_SIZE}" and body == bytes((i % 251) for i in range(start, end + 1))
        results.append(report("range", ok, f"status={status} content-range={headers.get('Content-Range')} len={len(body)}"))
        status, _, body, seconds = edge.call("GET", "/api/file")
        results.append(report("download_20mb", status == 200 and len(body) == FILE_SIZE, f"status={status} len={len(body)} in {seconds:.1f}s"))

    if wanted("slow"):
        for seconds in (30, 95, 130):
            status, headers, body, took = edge.call("GET", f"/api/slow?seconds={seconds}", timeout=seconds + 60)
            snippet = body[:80].decode("utf-8", "replace").replace("\n", " ")
            results.append(report(f"slow_{seconds}s", status == 200, f"status={status} after {took:.1f}s body={snippet!r}"))

    if wanted("stream"):
        request = urllib.request.Request(edge.base + "/api/stream?seconds=10", headers={"User-Agent": USER_AGENT})
        started = time.monotonic()
        with edge.opener.open(request, timeout=60) as response:
            response.readline()
            first_at = time.monotonic() - started
            rest = response.read()
        elapsed = time.monotonic() - started
        ticks = 1 + rest.count(b"tick")
        results.append(report("stream", first_at < 5 and ticks == 10, f"first line after {first_at:.1f}s, {ticks} ticks in {elapsed:.1f}s"))

    if wanted("offline"):
        status, headers, body, _ = edge.call("GET", "/")
        ok = status == 503 and b"offline" in body.lower()
        results.append(report("offline", ok, f"status={status} reason={headers.get('X-Edge-Offline-Reason')!r}"))

    return results


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("base_url")
    parser.add_argument("--only", nargs="*", help="routing headers cookie upload range slow stream offline")
    args = parser.parse_args()
    results = run(Edge(args.base_url), set(args.only) if args.only else None)
    passed = sum(r["ok"] for r in results)
    print(f"\n{passed}/{len(results)} checks passed")


if __name__ == "__main__":
    main()
