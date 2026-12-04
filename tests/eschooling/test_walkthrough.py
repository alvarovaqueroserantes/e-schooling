"""The walkthrough's borrowed session, which is lent out and given back.

The walkthrough is the project's only end-to-end test, and until now it asked
for the family's password. A test that needs somebody to type a password is a
test that does not get run.

So `--check` opens its own session against the database. That does not lower the
bar: whoever runs this already has the database credentials, which are more than
a family's password. What needs care is what always needs care with something
lent — that it is given back, and that nothing is lent that should not be.
"""

from pathlib import Path

import demo_video
import pytest


@pytest.fixture
def base(monkeypatch):
    state = {"accounts": [{"id": "family_account:f", "email": "family@example.com"}],
             "sessions": [], "queries": []}
    counter = {"n": 0}

    def rows(query: str):
        state["queries"].append(query)
        if query.startswith("SELECT id FROM family_account"):
            email = query.split('"')[1]
            return [a for a in state["accounts"] if a["email"] == email]
        if query.startswith("CREATE eschooling_session"):
            counter["n"] += 1
            row = {"id": f"eschooling_session:{counter['n']}",
                   "token_hash": query.split('token_hash = "')[1].split('"')[0]}
            state["sessions"].append(row)
            return [row]
        if query.startswith("DELETE eschooling_session:"):
            key = query.split()[1].rstrip(";")
            state["sessions"] = [s for s in state["sessions"] if s["id"] != key]
            return []
        return []

    import migrate

    monkeypatch.setattr(migrate, "rows", rows)
    return state


def test_the_session_is_lent_and_given_back(base):
    token, row = demo_video.borrow("family@example.com")
    assert base["sessions"], "it opened no session"
    demo_video.give_back(row)
    assert base["sessions"] == [], "it left an extra session in the database"


def test_the_token_is_stored_hashed(base):
    """Like any other session. Being a test does not make it different: stored
    in the clear, it would be in the clear all the same."""
    from auth import hash_token

    token, _ = demo_video.borrow("family@example.com")
    assert base["sessions"][0]["token_hash"] == hash_token(token)
    assert not any(token in q for q in base["queries"])


def test_it_is_labelled_so_it_is_known_where_it_came_from(base):
    """One more anonymous session in the table is a session nobody can explain
    the day somebody looks at who has signed in."""
    demo_video.borrow("family@example.com")
    assert any("walkthrough check" in q for q in base["queries"])


def test_an_account_that_does_not_exist_is_lent_nothing(base):
    with pytest.raises(SystemExit) as why:
        demo_video.borrow("nobody@example.com")
    assert "nobody@example.com" in str(why.value)
    assert base["sessions"] == []


# ------------------------------------------------- the token that was not one


def test_a_token_that_cannot_be_one_is_reported_before_walking_through_anything():
    """Written after somebody passed `--child-token "..."` with the three dots
    literally.

    The walkthrough did the right thing — `/learn/...` is a 404 — and reported it
    terribly: “the child view: the screen came back empty”, which sounds as if the
    product is broken when what was wrong was the argument. A check that fails
    confusingly when whoever runs it makes a mistake is a check people learn to
    distrust.
    """
    for bad in ("...", "", "abc", "the-token-for-marta", "a" * 200):
        with pytest.raises(SystemExit) as why:
            demo_video.check_token(bad)
        assert "shaped like a child token" in str(why.value)
        assert "Children" in str(why.value), "it does not say where to find it"


def test_a_real_token_passes():
    """The test one of my mistakes earned.

    I put 43 characters — what `token_urlsafe(32)` gives — and the real ones are
    32, because the product generates them from 24 bytes. The guard rejected
    **every** good token, which is the worst kind of guard there is: the one that
    has to be switched off. Running it against a real token caught it.

    That is why the length is derived from where tokens are generated and not
    copied here.
    """
    import secrets

    from product import TOKEN_BYTES

    for _ in range(50):
        demo_video.check_token(secrets.token_urlsafe(TOKEN_BYTES))


def test_the_length_is_not_copied_from_anywhere():
    """A check with its own copy of the number is a check that rejects the good
    tokens the day somebody changes the other one."""
    from product import TOKEN_BYTES

    source = Path(demo_video.__file__).read_text()
    assert "TOKEN_BYTES" in source, "the length is copied instead of derived"
    assert demo_video._token_length() == len(__import__("secrets").token_urlsafe(TOKEN_BYTES))


def test_it_is_checked_before_the_browser_opens():
    """Finding out the argument was wrong after walking through fourteen screens
    is finding out late."""
    source = Path(demo_video.__file__).read_text()
    before = source.index("check_token(args.child_token)")
    after = source.index("sync_playwright() as p")
    assert before < after, "the token is checked after the browser starts"


def test_the_session_is_given_back_even_if_the_walkthrough_finds_something():
    """The failure that only showed up by counting rows.

    The first two runs that found something left through the exception before
    getting as far as giving the session back, and left it open in the database.
    A tool that only cleans up when everything goes well cleans up exactly when
    it was not needed.
    """
    source = Path(demo_video.__file__).read_text()
    body = source[source.index("def main("):]
    finally_at = body.index("finally:")
    given_back_at = body.index('give_back(BORROWED["row"])')
    assert finally_at < given_back_at, "the session is given back outside the finally"
    # And somewhere the `finally` can see it: kept inside the walkthrough, the
    # exception takes it along.
    assert 'BORROWED: dict[str, str | None] = {"row": None}' in source
