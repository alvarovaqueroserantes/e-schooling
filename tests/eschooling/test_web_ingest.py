"""The one loader that fetches what it is told to, and the guard on it.

Every other source in this project is a file the family uploaded or a YouTube id.
A web page is different in kind: a person types an address and the **server** goes
and gets it, from a machine where SurrealDB answers on 8000 and the inherited API
on 5055 — neither reachable from any browser.

So `http://127.0.0.1:8000/key/source` typed into the box is not a typo, it is a
request for this service to read its own database and hand the contents back as
study material. The guard refuses by address rather than by name, which is the
only version that works: `localhost`, `0.0.0.0`, `[::1]`, a domain that resolves
to `10.0.0.5`, and the cloud metadata address are all the same request wearing
different words.

The redirect case is the one that makes or breaks it. A guard that only reads
what was typed is decoration: a public address is allowed to answer “go to
localhost instead”, and nothing the family typed ever looked wrong.
"""

import urllib.error
import urllib.request

import ingest_web
import pytest

INSIDE = [
    "http://localhost:5055/api/notebooks",
    "http://127.0.0.1:8000/key/source",
    "https://127.0.0.1/anything",
    "http://[::1]:8000/",
    "http://0.0.0.0:5055/",
    "http://192.168.1.10/router",
    "http://10.0.0.5/",
    # The address a cloud machine's credentials live behind. Not private in the
    # everyday sense, and the single most valuable thing to reach this way.
    "http://169.254.169.254/latest/meta-data/",
]


@pytest.mark.parametrize("url", INSIDE)
def test_an_address_inside_this_machine_is_refused(url):
    why = ingest_web.reachable(url)
    assert why, f"{url} was allowed"
    assert "inside this machine" in why


@pytest.mark.parametrize(
    "url", ["file:///etc/passwd", "ftp://example.com/x", "javascript:alert(1)", "not a url"]
)
def test_only_http_and_https_are_fetched_at_all(url):
    why = ingest_web.reachable(url)
    assert why and "http and https" in why


def test_a_name_that_resolves_inside_is_refused_however_it_is_spelled(monkeypatch):
    """The guard reads the address, not the hostname.

    A domain that anyone may register can be pointed at `127.0.0.1`, and it has
    been, repeatedly, for exactly this purpose. Nothing about the spelling of
    `study-materials.example` says so.
    """
    monkeypatch.setattr(
        ingest_web.socket,
        "getaddrinfo",
        lambda host, port: [(2, 1, 6, "", ("127.0.0.1", 0))],
    )
    why = ingest_web.reachable("https://study-materials.example/nile")
    assert why and "inside this machine" in why


def test_an_ordinary_page_is_allowed(monkeypatch):
    """The guard has to say yes, or it is not a guard, it is an outage."""
    monkeypatch.setattr(
        ingest_web.socket,
        "getaddrinfo",
        lambda host, port: [(2, 1, 6, "", ("93.184.216.34", 0))],
    )
    assert ingest_web.reachable("https://example.org/wiki/Nile") is None


def test_a_site_that_does_not_exist_says_so_rather_than_being_fetched(monkeypatch):
    def missing(host, port):
        raise ingest_web.socket.gaierror("no such host")

    monkeypatch.setattr(ingest_web.socket, "getaddrinfo", missing)
    why = ingest_web.reachable("https://nothing.example/x")
    assert why and "no site called" in why


def test_a_redirect_is_checked_like_a_fresh_address():
    """Without this the guard is decoration.

    A public page is allowed to answer “go to localhost instead”, and the
    library follows it without asking anyone. The check has to happen at every
    hop, not once at the top.
    """
    guard = ingest_web._Guarded()
    with pytest.raises(urllib.error.URLError) as refused:
        guard.redirect_request(
            None, None, 302, "Found", {}, "http://127.0.0.1:8000/key/source"
        )
    assert "redirects somewhere it should not" in str(refused.value)


def test_a_redirect_to_an_ordinary_page_is_followed(monkeypatch):
    """It has to keep working: a link to an article is redirected to its
    canonical address constantly, and refusing those would refuse most of the
    web."""
    monkeypatch.setattr(
        ingest_web.socket,
        "getaddrinfo",
        lambda host, port: [(2, 1, 6, "", ("93.184.216.34", 0))],
    )
    passed = {}
    monkeypatch.setattr(
        urllib.request.HTTPRedirectHandler,
        "redirect_request",
        lambda self, req, fp, code, msg, headers, newurl: passed.setdefault(
            "url", newurl
        ),
    )
    guard = ingest_web._Guarded()
    assert guard.redirect_request(None, None, 301, "Moved", {}, "https://example.org/a")
    assert passed["url"] == "https://example.org/a"


def test_what_looks_like_a_page_is_a_question_about_shape_and_not_about_safety():
    """Two separate questions, kept separate. `is_page` sorts a paste into
    videos and pages; `reachable` decides whether an address may be fetched. An
    address inside the machine is still shaped like a page, and conflating the
    two would refuse it with the wrong reason."""
    assert ingest_web.is_page("http://127.0.0.1:8000/x") is True
    assert ingest_web.reachable("http://127.0.0.1:8000/x") is not None
    assert ingest_web.is_page("file:///etc/passwd") is False
    assert ingest_web.is_page("just some words") is False
