"""Resetting a password without email, and the five ways to get it wrong.

Since phase E, `account.py` had been saying that the product cannot reset a
password and that a forgotten one locks whoever created the account out of their
own material. Email is still with the lawyer — and it turns out it is not needed:
this is self-hosted, whoever is locked out owns the machine, and running
something on your own computer proves it is you better than receiving a message
in an inbox that could be open in three other places.

What is needed is for the link to behave like a password reset link, and that is
what is here. The one that matters most is the last: **changing the password has
to throw everybody out.** A reset that leaves whoever was already in still inside
has not recovered anything.
"""

from datetime import datetime, timedelta, timezone

import pytest
import recover
from auth import hash_token, verify_password


@pytest.fixture
def base(monkeypatch):
    """The three tables it touches, in memory."""
    state: dict = {
        "accounts": [{"id": "family_account:f", "email": "family@example.com",
                      "password_hash": "the-old-one"}],
        "resets": [],
        "sessions": [{"id": "eschooling_session:1", "account": "family_account:f"},
                     {"id": "eschooling_session:2", "account": "family_account:f"},
                     {"id": "eschooling_session:3", "account": "family_account:other"}],
        "queries": [],
    }
    counter = {"n": 0}

    def rows(query: str):
        state["queries"].append(query)
        if query.startswith("SELECT id FROM family_account"):
            email = query.split('"')[1]
            return [a for a in state["accounts"] if a["email"] == email]
        if query.startswith("DELETE password_reset"):
            account = query.split("account = ")[1].rstrip(";")
            state["resets"] = [r for r in state["resets"] if r["account"] != account]
            return []
        if query.startswith("CREATE password_reset"):
            counter["n"] += 1
            state["resets"].append({
                "id": f"password_reset:{counter['n']}",
                "account": query.split("account = ")[1].split(",")[0],
                "token_hash": query.split('token_hash = "')[1].split('"')[0],
                "expires": query.split('<datetime>"')[1].split('"')[0],
                "used": None,
            })
            return state["resets"][-1:]
        if query.startswith("SELECT * FROM password_reset"):
            digest = query.split('"')[1]
            return [r for r in state["resets"] if r["token_hash"] == digest]
        if "SET password_hash" in query:
            state["accounts"][0]["password_hash"] = query.split('"')[1]
            return []
        if "SET used" in query:
            key = query.split()[1]
            for r in state["resets"]:
                if r["id"] == key:
                    r["used"] = "now"
            return []
        if query.startswith("DELETE eschooling_session"):
            account = query.split("account = ")[1].split(" ")[0]
            removed = [s for s in state["sessions"] if s["account"] == account]
            state["sessions"] = [s for s in state["sessions"] if s["account"] != account]
            return removed
        return []

    monkeypatch.setattr(recover, "rows", rows)
    return state


def test_a_link_works_once(base):
    token = recover.issue("family@example.com")
    assert token and recover.is_valid(token)
    assert recover.change(token, "a-new-password")["ok"] is True
    # And not any more.
    assert recover.is_valid(token) is False
    assert recover.change(token, "any-other-one")["why"] == "expired"


def test_the_token_is_never_stored_in_the_clear(base):
    """Like the sessions: a stolen database must not carry the keys inside it."""
    token = recover.issue("family@example.com")
    stored = base["resets"][0]
    assert token not in str(stored)
    assert stored["token_hash"] == hash_token(token)
    assert not any(token in q for q in base["queries"])


def test_issuing_a_new_one_kills_the_previous_one(base):
    """The link left in the terminal history three weeks ago is exactly the one
    that must not keep working."""
    old = recover.issue("family@example.com")
    new = recover.issue("family@example.com")
    assert recover.is_valid(new) is True
    assert recover.is_valid(old) is False


def test_an_expired_one_does_not_work(base):
    """Half an hour: plenty of time to get from the terminal to the browser, and
    too little for a link forgotten in a tab to still work tomorrow."""
    token = recover.issue("family@example.com")
    assert recover.is_valid(token) is True

    base["resets"][0]["expires"] = (
        datetime.now(timezone.utc) - timedelta(seconds=1)
    ).isoformat()
    assert recover.is_valid(token) is False
    assert recover.change(token, "a-long-password")["why"] == "expired"
    assert base["accounts"][0]["password_hash"] == "the-old-one"


def test_a_date_that_cannot_be_read_is_not_taken_as_valid(base):
    """A row with a broken date is treated as expired and not as eternal. That is
    the right direction to be wrong in."""
    token = recover.issue("family@example.com")
    base["resets"][0]["expires"] = "not a date"
    assert recover.is_valid(token) is False


def test_an_account_that_does_not_exist_issues_nothing(base):
    assert recover.issue("nobody@example.com") is None
    assert base["resets"] == []


def test_a_short_password_is_refused_and_does_not_use_up_the_link(base):
    """Refusing it and using the link up would punish a typo with another trip to the terminal."""
    token = recover.issue("family@example.com")
    assert recover.change(token, "short")["why"] == "short"
    assert recover.is_valid(token) is True
    assert base["accounts"][0]["password_hash"] == "the-old-one"


def test_the_password_is_stored_hashed_and_verifies(base):
    token = recover.issue("family@example.com")
    recover.change(token, "a-long-password")
    stored = base["accounts"][0]["password_hash"]
    assert "a-long-password" not in stored
    assert verify_password("a-long-password", stored) is True
    assert verify_password("whatever-it-was-before", stored) is False


def test_changing_it_signs_everybody_out_of_that_account(base):
    """The one that matters.

    If somebody had a session open, changing the password has to throw them out:
    a reset that leaves whoever was already in still inside has not recovered
    anything. And only on that account — another family's session is not
    touched.
    """
    token = recover.issue("family@example.com")
    result = recover.change(token, "a-new-password")
    assert result["sessions_closed"] == 2
    assert [s["id"] for s in base["sessions"]] == ["eschooling_session:3"]


def test_an_empty_or_made_up_token_does_not_pass(base):
    for bad in ("", "   ", "made-up", "a" * 200):
        assert recover.is_valid(bad) is False
        assert recover.change(bad, "a-long-password")["ok"] is False
