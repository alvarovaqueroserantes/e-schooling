"""A throwaway HTTP probe for the Cloudflare Workers VPC spike.

It stands in for the real stack so the edge can be tested without exposing any
eSchooling data: it stores nothing, and every endpoint only reports what it saw.

    python probe_server.py --role web --port 18001
    python probe_server.py --role api --port 18056

Endpoints:
    GET  /health                  role and the Host header that arrived
    GET  /echo-headers            every request header, as JSON
    POST /login                   sets a session cookie like the BFF does
    GET  /whoami                  the cookies the browser sent back
    POST /upload                  counts and hashes the streamed body, keeps nothing
    GET  /file                    20 MB of deterministic bytes, with Range support
    GET  /slow?seconds=N          answers after N seconds
    GET  /stream?seconds=N        one chunk per second for N seconds
"""

from __future__ import annotations

import argparse
import hashlib
import json
import time
from http import cookies
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit

FILE_SIZE = 20 * 1024 * 1024
CHUNK = 1024 * 1024


def file_bytes(start: int, end: int) -> bytes:
    """Bytes `start..end` (inclusive) of a file whose byte i is i % 251."""
    return bytes((i % 251) for i in range(start, end + 1))


class Probe(BaseHTTPRequestHandler):
    role = "unknown"
    protocol_version = "HTTP/1.1"

    def _json(self, status: int, payload: dict, extra_headers: dict | None = None) -> None:
        body = json.dumps(payload, indent=2).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        for key, value in (extra_headers or {}).items():
            self.send_header(key, value)
        self.end_headers()
        self.wfile.write(body)

    @staticmethod
    def endpoint(path: str) -> str:
        """The last path segment, so `/api/health` and `/learn/<token>/health` both mean `health`.

        The edge router keeps the original path, and the probe has to answer
        for whichever prefix routed the request to it.
        """
        return "/" + (path.rstrip("/").rsplit("/", 1)[-1] or "health")

    def do_GET(self) -> None:  # noqa: N802 (stdlib naming)
        url = urlsplit(self.path)
        url = url._replace(path=self.endpoint(url.path))
        query = parse_qs(url.query)
        if url.path == "/health":
            self._json(200, {"ok": True, "role": self.role, "host": self.headers.get("Host")})
        elif url.path == "/echo-headers":
            self._json(200, {"role": self.role, "path": self.path, "headers": dict(self.headers.items())})
        elif url.path == "/whoami":
            jar = cookies.SimpleCookie(self.headers.get("Cookie", ""))
            self._json(200, {"role": self.role, "cookies": {k: v.value for k, v in jar.items()}})
        elif url.path == "/file":
            self._serve_file()
        elif url.path == "/slow":
            seconds = float(query.get("seconds", ["5"])[0])
            time.sleep(seconds)
            self._json(200, {"role": self.role, "slept": seconds})
        elif url.path == "/stream":
            self._stream(int(query.get("seconds", ["5"])[0]))
        else:
            self._json(404, {"role": self.role, "error": "not found", "path": url.path})

    def do_POST(self) -> None:  # noqa: N802
        url = urlsplit(self.path)
        url = url._replace(path=self.endpoint(url.path))
        if url.path == "/login":
            self._json(
                200,
                {"role": self.role, "logged_in": True},
                {"Set-Cookie": "probe_session=spike-ok; Path=/; HttpOnly; Secure; SameSite=Lax"},
            )
        elif url.path == "/upload":
            self._upload()
        else:
            self._json(404, {"role": self.role, "error": "not found", "path": url.path})

    def _upload(self) -> None:
        digest = hashlib.sha256()
        received = 0
        started = time.monotonic()
        if self.headers.get("Transfer-Encoding", "").lower() == "chunked":
            while True:
                size = int(self.rfile.readline().strip() or b"0", 16)
                if size == 0:
                    self.rfile.readline()
                    break
                data = self.rfile.read(size)
                self.rfile.readline()
                digest.update(data)
                received += len(data)
        else:
            remaining = int(self.headers.get("Content-Length", "0"))
            while remaining:
                data = self.rfile.read(min(CHUNK, remaining))
                if not data:
                    break
                digest.update(data)
                received += len(data)
                remaining -= len(data)
        self._json(
            200,
            {
                "role": self.role,
                "bytes": received,
                "sha256": digest.hexdigest(),
                "seconds": round(time.monotonic() - started, 2),
                "transfer_encoding": self.headers.get("Transfer-Encoding"),
            },
        )

    def _serve_file(self) -> None:
        header = self.headers.get("Range")
        start, end, status = 0, FILE_SIZE - 1, 200
        if header and header.startswith("bytes="):
            first, _, last = header[len("bytes="):].partition("-")
            start = int(first) if first else FILE_SIZE - int(last)
            end = int(last) if first and last else FILE_SIZE - 1
            status = 206
        self.send_response(status)
        self.send_header("Content-Type", "application/octet-stream")
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Content-Length", str(end - start + 1))
        if status == 206:
            self.send_header("Content-Range", f"bytes {start}-{end}/{FILE_SIZE}")
        self.end_headers()
        position = start
        while position <= end:
            chunk_end = min(position + CHUNK - 1, end)
            self.wfile.write(file_bytes(position, chunk_end))
            position = chunk_end + 1

    def _stream(self, seconds: int) -> None:
        self.send_response(200)
        self.send_header("Content-Type", "text/plain")
        self.send_header("Transfer-Encoding", "chunked")
        self.end_headers()
        for tick in range(seconds):
            line = f"tick {tick + 1} at {time.strftime('%H:%M:%S')}\n".encode()
            self.wfile.write(f"{len(line):x}\r\n".encode() + line + b"\r\n")
            self.wfile.flush()
            time.sleep(1)
        self.wfile.write(b"0\r\n\r\n")

    def log_message(self, fmt: str, *args) -> None:
        print(f"[{self.role}] {self.address_string()} {fmt % args}", flush=True)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--role", required=True, choices=["web", "api"])
    parser.add_argument("--port", type=int, required=True)
    parser.add_argument("--host", default="127.0.0.1")
    args = parser.parse_args()
    Probe.role = args.role
    server = ThreadingHTTPServer((args.host, args.port), Probe)
    print(f"probe {args.role} listening on http://{args.host}:{args.port}", flush=True)
    server.serve_forever()


if __name__ == "__main__":
    main()
