"""What stands between the internet and the routes, tested on the real app.

The checks in `gate.py` are wired in `app.py` from settings read at import, so
each test here rebuilds the app from an environment it sets (`served`) and puts
the original back afterwards. That is slower than testing the middleware alone,
and it is the point: the order they are added in is part of what is tested.
"""

import importlib
import re

import app
import gate
import pytest
import settings
from fastapi.testclient import TestClient
from migrate import SurrealError

SECRET = "an-edge-secret-for-tests"
HEADER = "X-Eschooling-Edge-Secret"
PUBLIC = "https://eschooling.example.org"
TOKEN = "a" * 32

#: Every variable these tests set or depend on, cleared before each build so
#: the container's own environment cannot leak into what is being asserted.
READ = (
    "ESCHOOLING_SIGNUP_OPEN", "ESCHOOLING_EDGE_SECRET", "ESCHOOLING_LOGIN_ATTEMPTS",
    "ESCHOOLING_LOGIN_WINDOW_SECONDS", "ESCHOOLING_API_DOCS", "ESCHOOLING_MAX_UPLOAD_MB",
    "ESCHOOLING_PUBLIC_URL", "ESCHOOLING_CORS_ORIGINS", "ESCHOOLING_COOKIE_SECURE",
    "ESCHOOLING_COOKIE_SAMESITE",
)


@pytest.fixture
def served(monkeypatch):
    """Builds the app from the given environment; restores the real one after."""

    def build(**environment: str) -> TestClient:
        for name in READ:
            monkeypatch.delenv(name, raising=False)
        for name, value in environment.items():
            monkeypatch.setenv(name, value)
        importlib.reload(settings)
        importlib.reload(app)
        return TestClient(app.app)

    yield build
    monkeypatch.undo()
    importlib.reload(settings)
    importlib.reload(app)


def no_database(query: str) -> list:
    raise AssertionError(f"this request must not reach the database: {query}")


def broken_database(query: str) -> list:
    raise SurrealError("Database index `idx_account_email` already contains 'family@example.com'")


CREDENTIALS = {"email": "family@example.com", "password": "a-long-password"}


# -------------------------------------------------------------- edge secret


def test_without_the_edge_secret_nothing_but_health_is_answered(served, monkeypatch):
    client = served(ESCHOOLING_EDGE_SECRET=SECRET)
    monkeypatch.setattr(app, "run", no_database)

    assert client.get("/health").status_code == 200
    refused = [
        client.get("/api/auth/me"),
        client.get(f"/learn/{TOKEN}"),
        client.get("/docs"),
        client.post("/api/auth/sign-in", json=CREDENTIALS),
        client.post("/api/auth/register", json=CREDENTIALS),
    ]
    for answer in refused:
        assert answer.status_code == 403
        assert answer.json()["detail"] == "this service only answers through its public address"


def test_with_the_right_secret_the_request_goes_through(served, monkeypatch):
    client = served(ESCHOOLING_EDGE_SECRET=SECRET)
    monkeypatch.setattr(app, "run", no_database)
    # No cookie, so the session lookup never needs the database: a plain 401.
    assert client.get("/api/auth/me", headers={HEADER: SECRET}).status_code == 401


def test_a_wrong_short_long_or_doubled_secret_is_refused(served):
    client = served(ESCHOOLING_EDGE_SECRET=SECRET)
    for sent in (SECRET + "x", SECRET[:-1], SECRET.upper(), ""):
        assert client.get("/api/auth/me", headers={HEADER: sent}).status_code == 403
    doubled = [(HEADER, SECRET), (HEADER, SECRET)]
    assert client.get("/api/auth/me", headers=doubled).status_code == 403


def test_the_secret_never_appears_in_what_is_sent_back(served):
    client = served(ESCHOOLING_EDGE_SECRET=SECRET)
    for answer in (
        client.get("/api/auth/me"),
        client.get("/api/auth/me", headers={HEADER: "a-wrong-guess-at-it"}),
    ):
        assert SECRET not in answer.text
        assert all(SECRET not in value for value in answer.headers.values())


def test_the_secret_is_compared_in_constant_time(monkeypatch):
    """As digests of equal length, so neither the content nor the length leaks."""
    compared: list[tuple[bytes, bytes]] = []
    real = gate.hmac.compare_digest

    def spying(a, b):
        compared.append((a, b))
        return real(a, b)

    monkeypatch.setattr(gate.hmac, "compare_digest", spying)
    assert gate.edge_verified([SECRET.encode()], SECRET) is True
    assert gate.edge_verified([b"short"], SECRET) is False
    assert len(compared) == 2
    assert all(len(a) == len(b) == 32 for a, b in compared)


def test_with_no_secret_configured_the_edge_check_is_off(served):
    """The laptop: nothing in front, nothing to check."""
    client = served()
    assert client.get("/api/auth/me").status_code == 401
    assert gate.edge_verified([SECRET.encode()], None) is False


# ------------------------------------------------------------ origin check


@pytest.mark.parametrize("method", ["POST", "PUT", "PATCH", "DELETE"])
def test_a_change_asked_for_by_another_site_is_refused(served, monkeypatch, method):
    client = served()
    monkeypatch.setattr(app, "run", no_database)
    answer = client.request(
        method, "/api/auth/sign-in", json=CREDENTIALS, headers={"Origin": "https://evil.example"}
    )
    assert answer.status_code == 403
    assert answer.json()["detail"] == "changes are only accepted from this site's own pages"


def test_reading_from_another_site_is_left_to_cors(served):
    """A GET changes nothing; whether the page may read the answer is CORS's call."""
    client = served()
    answer = client.get("/api/auth/me", headers={"Origin": "https://evil.example"})
    assert answer.status_code == 401
    assert "access-control-allow-origin" not in answer.headers


def test_on_the_laptop_scripts_and_the_local_pages_still_work(served):
    """No `Origin` is a script; the local product and panel send their own.

    A 422 means the request got past the origin check to body validation.
    """
    client = served()
    assert client.post("/api/auth/sign-in", json={}).status_code == 422
    for origin in (
        "http://localhost:3001",
        "http://127.0.0.1:3001",
        "http://localhost:3000",
        "http://localhost:5056",
    ):
        answer = client.post("/api/auth/sign-in", json={}, headers={"Origin": origin})
        assert answer.status_code == 422, origin


def test_behind_the_edge_only_the_public_origin_may_change_things(served):
    client = served(
        ESCHOOLING_PUBLIC_URL=PUBLIC,
        ESCHOOLING_COOKIE_SECURE="true",
        ESCHOOLING_CORS_ORIGINS=PUBLIC,
    )
    assert client.post("/api/auth/sign-in", json={}, headers={"Origin": PUBLIC}).status_code == 422
    for origin in ("http://localhost:3001", "null", "https://eschooling.example.org.evil.example"):
        answer = client.post("/api/auth/sign-in", json={}, headers={"Origin": origin})
        assert answer.status_code == 403, origin


def test_the_childs_done_button_on_its_own_page_is_accepted(served, monkeypatch):
    """The one form the child's page has posts back to the same origin."""
    client = served(ESCHOOLING_PUBLIC_URL=PUBLIC, ESCHOOLING_COOKIE_SECURE="true")
    monkeypatch.setattr(app, "run", lambda query: [])
    answer = client.post(
        f"/learn/{TOKEN}/abc/1/done", headers={"Origin": PUBLIC}, follow_redirects=False
    )
    # Past the origin check: the made-up token is what answers.
    assert answer.status_code == 404


# ---------------------------------------------------------------- API docs


def test_the_docs_are_served_by_default(served):
    client = served()
    for path in ("/docs", "/redoc", "/openapi.json"):
        assert client.get(path).status_code == 200, path


def test_the_docs_are_not_served_when_switched_off(served):
    client = served(ESCHOOLING_API_DOCS="false")
    for path in ("/docs", "/redoc", "/openapi.json"):
        assert client.get(path).status_code == 404, path
    # And the rest of the app is still there.
    assert client.get("/health").status_code == 200


# ---------------------------------------------------------- error sanitising


def test_an_unplanned_failure_answers_with_a_reference_and_logs_the_detail(
    served, monkeypatch, capsys
):
    client = served()
    monkeypatch.setattr(app, "run", broken_database)

    answer = client.post("/api/auth/sign-in", json=CREDENTIALS)

    assert answer.status_code == 500
    body = answer.json()
    assert re.fullmatch(r"[0-9a-f]{8}", body["reference"])
    assert body["detail"] == f"something went wrong on the server (reference {body['reference']})"
    # The database describing itself stays on the server.
    assert "idx_account_email" not in answer.text
    assert "family@example.com" not in answer.text

    logged = capsys.readouterr().err
    assert f"error {body['reference']} on POST /api/auth/sign-in" in logged
    assert "SurrealError" in logged
    assert "idx_account_email" in logged


def test_the_log_names_the_route_and_not_the_token_in_the_path(served, monkeypatch, capsys):
    client = served()

    def broken(query: str) -> list:
        raise RuntimeError("unexpected")

    monkeypatch.setattr(app, "run", broken)
    answer = client.get(f"/learn/{TOKEN}")
    assert answer.status_code == 500
    logged = capsys.readouterr().err
    assert "on GET /learn/{token}" in logged
    assert TOKEN not in logged.split("Traceback")[0]


def test_answers_the_product_meant_to_give_are_kept_as_they_are(served, monkeypatch):
    client = served()
    monkeypatch.setattr(app, "run", lambda query: [])

    wrong = client.post("/api/auth/sign-in", json=CREDENTIALS)
    assert wrong.status_code == 401
    assert wrong.json() == {"detail": "wrong email or password"}

    missing = client.get(f"/learn/{TOKEN}")
    assert missing.status_code == 404
    assert missing.json() == {"detail": "not found"}


def test_the_reference_still_reaches_a_local_page_on_another_port(served, monkeypatch):
    """The sanitiser sits inside CORS: a 500 nobody can read looks like a dead server."""
    client = served()
    monkeypatch.setattr(app, "run", broken_database)
    answer = client.post(
        "/api/auth/sign-in", json=CREDENTIALS, headers={"Origin": "http://localhost:3001"}
    )
    assert answer.status_code == 500
    assert answer.headers["access-control-allow-origin"] == "http://localhost:3001"
    assert "reference" in answer.json()
