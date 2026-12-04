"""Web page ingest, and the one place in this project that fetches what it is told to.

Every other loader reads a file the family uploaded or a video id. This one takes
a URL a person typed and makes the *server* go and get it, which is a different
kind of thing: the server sits on a machine where SurrealDB answers on port 8000
and the inherited API on 5055, neither of which is reachable from outside. A URL
of `http://127.0.0.1:8000/key/…` typed into the box would otherwise be fetched
from a position no browser has, and the contents handed back as study material.

So `reachable()` runs first, and it refuses by address rather than by name:
anything that is not http(s), and anything that resolves to a loopback, private,
link-local or otherwise reserved address — at every hop of every redirect, since
a public URL that redirects to `localhost` is the obvious way round a check that
only looks at what was typed.

What it does not close is DNS rebinding: the name is resolved to check it and
resolved again to fetch it, and a hostile server can answer differently the
second time. Closing that means pinning the address through the connection and
the TLS handshake, which is real work for a self-hosted family tool where the
person typing the URL is the person who owns the machine. It is written down
here rather than left to be discovered.

The reading itself is `readers.web_article()`, and the marks are the page's own
headings. A web page is the only source in this project whose citation can open
at the exact sentence — `marks.py` builds a text fragment out of the quoted
passage — because it is the only one the browser can search when it arrives.

Usage:
    uv run python e-schooling/tools/ingest_web.py URL... --notebook notebook:xxx
"""

from __future__ import annotations

import argparse
import ipaddress
import socket
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import marks  # noqa: E402
import onclient  # noqa: E402
import readers  # noqa: E402
from progress import Reporter, print_progress  # noqa: E402

#: A page is not a video: nobody is rate-limiting us and the pages are usually
#: on different hosts. Still not zero, because a syllabus is often twenty pages
#: of one site and hammering it is rude.
DELAY = 2.0

#: Enough for a long article, far short of a video file someone linked by
#: mistake. Counted as it arrives rather than trusted from `Content-Length`,
#: which a server is free to lie about.
MAX_MB = 12

TIMEOUT = 30

#: Said plainly, because a page that blocks unknown clients is a thing that
#: happens and the family should see a refusal rather than a hang.
AGENT = "Mozilla/5.0 (compatible; eSchooling/1.0; +homeschool study material)"


@dataclass
class Result:
    ok: list[str] = field(default_factory=list)
    refused: list[tuple[str, str]] = field(default_factory=list)
    error: list[tuple[str, str]] = field(default_factory=list)


def is_page(url: str) -> bool:
    """Whether this looks like a web address at all. Shape only, not safety."""
    try:
        parsed = urllib.parse.urlparse(url.strip())
    except ValueError:
        return False
    return parsed.scheme in ("http", "https") and bool(parsed.hostname)


def reachable(url: str) -> str | None:
    """Why this URL must not be fetched, or `None` if it may be.

    Returns the reason rather than a boolean so the family is told which of the
    two things went wrong: a typo, or an address that points back inside the
    machine this service runs on.
    """
    try:
        parsed = urllib.parse.urlparse(url)
    except ValueError:
        return "that is not an address"
    if parsed.scheme not in ("http", "https"):
        return f"only http and https can be read, not {parsed.scheme or 'that'}"
    host = parsed.hostname
    if not host:
        return "that address has no site in it"
    try:
        found = socket.getaddrinfo(host, None)
    except socket.gaierror:
        return f"there is no site called {host}"
    for family, _, _, _, address in found:
        try:
            ip = ipaddress.ip_address(address[0])
        except ValueError:
            return f"{host} resolves to something that is not an address"
        # Everything that is not ordinary public internet. `is_global` is the
        # single question worth asking: it already covers loopback, the private
        # ranges, link-local, and the reserved blocks that get used to reach a
        # cloud machine's metadata service.
        if not ip.is_global:
            return f"{host} points inside this machine's own network ({ip})"
    return None


class _Guarded(urllib.request.HTTPRedirectHandler):
    """A redirect is a new fetch, so it gets checked like one.

    Without this the guard is decoration: a public address that answers with a
    redirect to `http://localhost:8000` sends the server there with its own
    credentials and its own network position, and nothing typed by the family
    ever looked wrong.
    """

    def redirect_request(self, req, fp, code, msg, headers, newurl):  # type: ignore[no-untyped-def]
        why = reachable(newurl)
        if why:
            raise urllib.error.URLError(f"the page redirects somewhere it should not: {why}")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def fetch(url: str) -> str:
    """The page's HTML, refusing anything that is not one."""
    why = reachable(url)
    if why:
        raise urllib.error.URLError(why)
    opener = urllib.request.build_opener(_Guarded)
    request = urllib.request.Request(url, headers={"User-Agent": AGENT})
    with opener.open(request, timeout=TIMEOUT) as answer:
        kind = (answer.headers.get_content_type() or "").lower()
        if kind not in ("text/html", "application/xhtml+xml", "text/plain"):
            raise urllib.error.URLError(f"that address is a {kind}, not a page")
        blob = answer.read(MAX_MB * 1024 * 1024 + 1)
        if len(blob) > MAX_MB * 1024 * 1024:
            raise urllib.error.URLError(f"that page is larger than {MAX_MB} MB")
        charset = answer.headers.get_content_charset() or "utf-8"
    return blob.decode(charset, "replace")


def existing_urls(notebook_id: str) -> set[str]:
    """Pages already in this notebook, so a second run adds only what is new.

    Same trick as the video loader, reading the origin line the ingest wrote.
    """
    found: set[str] = set()
    listing = onclient.get(f"/api/sources?notebook_id={notebook_id}")
    sources = listing if isinstance(listing, list) else listing.get("sources", [])
    for item in sources:
        full = onclient.get(f"/api/sources/{item['id']}")
        where = marks.origin(full.get("full_text") or "")
        if where and where.get("kind") == "page" and where.get("url"):
            found.add(str(where["url"]))
    return found


def ingest(
    urls: list[str],
    notebook: str,
    delay: float = DELAY,
    report: Reporter | None = None,
) -> Result:
    """Reads web pages into a notebook, keeping each passage's heading."""
    say = report or print_progress
    res = Result()
    total = len(urls)

    done = existing_urls(notebook)
    if done:
        say(f"already read, skipped: {len(done)}", 0, total)

    for i, url in enumerate(urls, 1):
        url = url.strip()
        if url in done:
            say(f"[{i}/{total}] already there", i, total)
            continue
        why = reachable(url)
        if why:
            res.refused.append((url, why))
            say(f"[{i}/{total}] refused: {why}", i, total)
            continue
        try:
            say(f"[{i}/{total}] reading {url[:60]}…", i - 1, total)
            positions, title = readers.web_article(fetch(url))
            text = readers.with_marks(positions)
            if not text.strip():
                res.refused.append((url, "there is no article on that page"))
                say(f"[{i}/{total}] nothing to read at {url[:50]}", i, total)
                continue
            source = onclient.post_multipart(
                "/api/sources",
                {
                    "type": "text",
                    "notebook_id": notebook,
                    "title": (title or url)[:120],
                    # The origin line `marks.origin()` reads back, and the thing
                    # that later lets a citation open at the sentence.
                    "content": f"Page: {url}\n\n{text}",
                    "embed": "true",
                    "async_processing": "false",
                },
            )
            res.ok.append(url)
            say(
                f"[{i}/{total}] {(title or url)[:50]} | {len(positions)} sections | "
                f"{len(marks.MARK.findall(text))} marks -> {source['id']}",
                i, total,
            )
        except Exception as e:  # noqa: BLE001 - one bad page must not stop the batch
            reason = str(getattr(e, "reason", e)) or f"{type(e).__name__}"
            res.error.append((url, reason[:160]))
            say(f"[{i}/{total}] failed on {url[:50]}: {reason[:80]}", i, total)
        time.sleep(delay)
    return res


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("urls", nargs="+")
    ap.add_argument("--notebook", required=True)
    args = ap.parse_args()
    res = ingest(args.urls, args.notebook)
    print(f"\nread {len(res.ok)}")
    for url, why in res.refused:
        print(f"  refused: {url} — {why}")
    for url, why in res.error:
        print(f"  failed:  {url} — {why}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
