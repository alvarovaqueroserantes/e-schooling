"""Signing up and signing in, once the app can be reached from the internet.

Three promises, each of which used to be false:

  * **sign-up can be closed**, and closed means no account, no database query
    and no hash;
  * **sign-up does not say who is registered**: a taken email gets the answer a
    new one gets, and the password is hashed either way;
  * **sign-in can only be guessed at slowly**, and a guess that has to wait
    never reaches the database or the hash.

The routes run for real through FastAPI's test client. Only the database is
replaced, by a dictionary of accounts, and the hash is made cheap: 240,000
PBKDF2 iterations per test would make this file the slowest in the suite
without testing anything more.
"""

import app
import auth
import pytest
import settings
import throttle
from fastapi.testclient import TestClient

EDGE_SECRET = "an-edge-secret-for-tests"


class Clock:
    def __init__(self) -> None:
        self.now = 5000.0

    def __call__(self) -> float:
        return self.now


@pytest.fixture
def accounts(monkeypatch):
    """The family accounts, in memory, and every query the routes sent."""
    state: dict = {"accounts": {}, "queries": []}

    def run(query: str) -> list:
        state["queries"].append(query)
        if query.startswith(("SELECT id FROM family_account", "SELECT * FROM family_account")):
            email = query.split('"')[1]
            found = state["accounts"].get(email)
            return [found] if found else []
        if query.startswith("CREATE family_account"):
            email = query.split('email = "')[1].split('"')[0]
            hashed = query.split('password_hash = "')[1].split('"')[0]
            row = {
                "id": f"family_account:n{len(state['accounts']) + 1}",
                "email": email,
                "password_hash": hashed,
            }
            state["accounts"][email] = row
            return [row]
        # The session row and `last_seen`: written, and nothing to read back.
        return []

    monkeypatch.setattr(app, "run", run)
    monkeypatch.setattr(app.product, "guardian_of", lambda account: "guardian:g")
    monkeypatch.setattr(auth, "ITERATIONS", 1000)
    monkeypatch.setattr(settings, "SIGNUP_OPEN", True)
    monkeypatch.setattr(settings, "EDGE_SECRET", None)
    monkeypatch.setattr(settings, "MAX_UPLOAD_MB", None)
    return state


@pytest.fixture
def client(accounts) -> TestClient:
    return TestClient(app.app)


def use_throttle(monkeypatch, attempts: int = 10) -> Clock:
    """A fresh throttle for this test, so no test inherits another's counts."""
    clock = Clock()
    monkeypatch.setattr(app, "logins", throttle.Throttle(attempts, 900, clock=clock))
    return clock


def sign_in(client: TestClient, email: str, password: str, **headers: str):
    return client.post(
        "/api/auth/sign-in", json={"email": email, "password": password}, headers=headers
    )


def register(client: TestClient, email: str, password: str):
    return client.post("/api/auth/register", json={"email": email, "password": password})


# ------------------------------------------------------------------ sign-up


def test_a_closed_sign_up_creates_nothing_and_says_why(client, accounts, monkeypatch):
    monkeypatch.setattr(settings, "SIGNUP_OPEN", False)
    hashed = []
    monkeypatch.setattr(app, "hash_password", lambda password: hashed.append(1) or "h")

    answer = register(client, "new@example.com", "a-long-password")

    assert answer.status_code == 403
    assert answer.json()["detail"] == app.SIGNUP_CLOSED
    assert "ask whoever runs this installation" in app.SIGNUP_CLOSED
    # Refused before anything costs anything.
    assert accounts["queries"] == []
    assert hashed == []


def test_a_taken_email_gets_exactly_the_answer_a_new_one_gets(client, accounts):
    """The 409 that used to list who has an account, one guess at a time."""
    new = register(client, "family@example.com", "the-first-password")
    taken = register(client, "family@example.com", "somebody-elses-guess")

    assert new.status_code == taken.status_code == 200
    assert new.json() == taken.json() == {"email": "family@example.com"}
    # No cookie on either: a session on one answer only would be the same leak
    # moved into a header.
    assert "set-cookie" not in new.headers
    assert "set-cookie" not in taken.headers
    # And the taken one changed nothing.
    saved = accounts["accounts"]["family@example.com"]["password_hash"]
    assert auth.verify_password("the-first-password", saved)
    assert not auth.verify_password("somebody-elses-guess", saved)


def test_the_password_is_hashed_whether_or_not_the_email_is_taken(client, monkeypatch):
    """So the answer takes as long either way: the hash is most of the time."""
    hashed: list[str] = []
    real = app.hash_password

    def counting(password: str) -> str:
        hashed.append(password)
        return real(password)

    monkeypatch.setattr(app, "hash_password", counting)
    register(client, "family@example.com", "the-first-password")
    register(client, "family@example.com", "a-second-password")
    assert hashed == ["the-first-password", "a-second-password"]


def test_a_new_account_signs_in_straight_after_with_the_password_it_chose(client, monkeypatch):
    """The product's flow: register, then sign in, and the family is in."""
    use_throttle(monkeypatch)
    assert register(client, "family@example.com", "a-long-password").status_code == 200

    answer = sign_in(client, "family@example.com", "a-long-password")
    assert answer.status_code == 200
    assert auth.COOKIE in answer.cookies


def test_the_config_says_whether_sign_up_is_open_and_what_the_upload_cap_is(client, monkeypatch):
    """What the sign-in screen asks before deciding whether to offer "Create one"."""
    config = client.get("/api/auth/config").json()
    assert config["signup_open"] is True
    assert config["max_upload_mb"] is None

    monkeypatch.setattr(settings, "SIGNUP_OPEN", False)
    monkeypatch.setattr(settings, "MAX_UPLOAD_MB", 95)
    config = client.get("/api/auth/config").json()
    assert config["signup_open"] is False
    assert config["max_upload_mb"] == 95


def test_the_config_needs_no_session(client, accounts):
    assert client.get("/api/auth/config").status_code == 200
    assert accounts["queries"] == []


# ------------------------------------------------------------------ sign-in


def test_wrong_passwords_end_in_a_429_with_retry_after(client, accounts, monkeypatch):
    use_throttle(monkeypatch, attempts=3)
    register(client, "family@example.com", "the-real-password")

    for n in range(3):
        # A different account each time, so the address limit is what stops it.
        answer = sign_in(client, f"guess{n}@example.com", "not-the-password")
        assert answer.status_code == 401
        assert answer.json()["detail"] == "wrong email or password"

    refused = sign_in(client, "family@example.com", "the-real-password")
    assert refused.status_code == 429
    assert refused.headers["retry-after"] == "900"
    assert refused.json()["detail"] == (
        "too many sign-in attempts; try again in 15 minutes"
    )


def test_a_throttled_attempt_never_reaches_the_database_or_the_hash(client, accounts, monkeypatch):
    use_throttle(monkeypatch, attempts=1)
    assert sign_in(client, "guess@example.com", "not-the-password").status_code == 401

    def hashed(*_):
        raise AssertionError("a throttled attempt must not be hashed")

    monkeypatch.setattr(app, "verify_password", hashed)
    before = len(accounts["queries"])
    for _ in range(5):
        assert sign_in(client, "guess@example.com", "not-the-password").status_code == 429
    assert len(accounts["queries"]) == before


def test_one_account_backs_off_even_from_many_addresses(client, monkeypatch):
    """What the per-address limit cannot see, the per-account backoff can.

    Each attempt claims a new address through the edge header, with the right
    secret, so the address limit never fills.
    """
    monkeypatch.setattr(settings, "EDGE_SECRET", EDGE_SECRET)
    use_throttle(monkeypatch, attempts=100)
    codes = [
        sign_in(
            client, "family@example.com", "not-the-password",
            **{"X-Eschooling-Edge-Secret": EDGE_SECRET, "X-Eschooling-Client-IP": f"198.51.100.{n}"},
        ).status_code
        for n in range(throttle.FREE_FAILURES + 2)
    ]
    assert codes == [401] * (throttle.FREE_FAILURES + 1) + [429]


def test_the_edge_address_is_believed_only_with_the_right_secret(client, monkeypatch):
    """Otherwise every guess could arrive claiming a new address."""
    monkeypatch.setattr(settings, "EDGE_SECRET", EDGE_SECRET)
    use_throttle(monkeypatch, attempts=2)

    def attempt(n: int, secret: str):
        return sign_in(
            client, f"guess{n}@example.com", "not-the-password",
            **{"X-Eschooling-Edge-Secret": secret, "X-Eschooling-Client-IP": f"198.51.100.{n}"},
        ).status_code

    # A wrong secret: the header is ignored and all of them are the test client.
    assert [attempt(n, "a-wrong-secret-value") for n in range(3)] == [401, 401, 429]

    # The right secret: each address is its own, and none of them fills up.
    use_throttle(monkeypatch, attempts=2)
    assert [attempt(n, EDGE_SECRET) for n in range(10, 16)] == [401] * 6


def test_with_no_edge_the_header_is_not_believed_either(client, monkeypatch):
    use_throttle(monkeypatch, attempts=2)
    codes = [
        sign_in(
            client, f"guess{n}@example.com", "not-the-password",
            **{"X-Eschooling-Client-IP": f"198.51.100.{n}"},
        ).status_code
        for n in range(3)
    ]
    assert codes == [401, 401, 429]


def test_an_unknown_email_is_checked_against_a_decoy(client, monkeypatch):
    """So "no such account" takes as long as "wrong password"."""
    use_throttle(monkeypatch)
    checked: list[str] = []
    real = app.verify_password

    def spying(password: str, saved: str) -> bool:
        checked.append(saved)
        return real(password, saved)

    monkeypatch.setattr(app, "verify_password", spying)
    assert sign_in(client, "nobody@example.com", "a-long-password").status_code == 401
    assert checked == [auth.decoy_hash()]


def test_the_decoy_is_a_real_hash_that_no_password_matches():
    assert auth.decoy_hash().startswith("pbkdf2_sha256$")
    assert auth.decoy_hash() == auth.decoy_hash()
    assert not auth.verify_password("", auth.decoy_hash())


def test_the_right_password_takes_its_attempt_back(client, monkeypatch):
    use_throttle(monkeypatch, attempts=3)
    register(client, "family@example.com", "the-real-password")

    assert sign_in(client, "guess1@example.com", "not-the-password").status_code == 401
    assert sign_in(client, "guess2@example.com", "not-the-password").status_code == 401
    assert sign_in(client, "family@example.com", "the-real-password").status_code == 200
    # Two failures counted, not three: one more wrong password is still a 401.
    assert sign_in(client, "guess3@example.com", "not-the-password").status_code == 401
    assert sign_in(client, "guess4@example.com", "not-the-password").status_code == 429
