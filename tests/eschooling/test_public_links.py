"""The links the product hands out point where the family can open them.

A child's link and a password-reset link both end up in a message or on a
screen and get opened on another device, so both are built from the one public
address in `settings`, `ESCHOOLING_PUBLIC_URL`. Before stage 2B the child's link
read that variable on its own in `product.py`, with its own copy of the
default, and the reset link was built on `localhost:3001` unless whoever ran the
command remembered `--web`.
"""

import sys

import account
import product
import recover
import settings

LIVE = "https://eschooling.eschooling-edge.workers.dev"


def test_the_childs_link_is_built_on_the_public_address(monkeypatch):
    monkeypatch.setattr(settings, "PUBLIC_URL", LIVE)
    assert product.child_link("tok") == f"{LIVE}/learn/tok"

    profile = product.public_student({"id": "student_profile:s", "access_token": "tok"})
    assert profile["link"] == f"{LIVE}/learn/tok"
    assert product.public_student({"id": "student_profile:s"})["link"] is None


def test_a_new_link_is_built_on_the_public_address_too(monkeypatch):
    monkeypatch.setattr(settings, "PUBLIC_URL", LIVE)
    monkeypatch.setattr(product, "_student_of_the_account", lambda account, sid: {"id": "student_profile:s"})
    written: list[str] = []
    monkeypatch.setattr(product, "rows", lambda query: written.append(query) or [])

    link = product.grant_access({"id": "family_account:f"}, "student_profile:s")["link"]
    token = link.removeprefix(f"{LIVE}/learn/")
    assert link.startswith(f"{LIVE}/learn/")
    assert f'access_token = "{token}"' in written[0]


def test_on_the_laptop_the_childs_link_is_what_it_always_was():
    assert settings.public_url("") == "http://localhost:5056"


def test_the_reset_link_has_one_shape():
    assert recover.link(LIVE, "tok") == f"{LIVE}/reset?t=tok"
    assert recover.link(f"{LIVE}/", "tok") == f"{LIVE}/reset?t=tok"


def test_the_reset_command_defaults_to_the_public_address(monkeypatch):
    monkeypatch.setattr(settings, "WEB_URL", LIVE)
    args = account.parser().parse_args(["--email", "family@example.com", "--reset"])
    assert args.web == LIVE


def test_the_reset_command_prints_a_link_on_the_public_address(monkeypatch, capsys):
    monkeypatch.setattr(settings, "WEB_URL", LIVE)
    monkeypatch.setattr(account, "rows", lambda query: [{"id": "family_account:f"}])
    monkeypatch.setattr(account.recover, "issue", lambda email: "a-single-use-token")
    monkeypatch.setattr(sys, "argv", ["account.py", "--email", "family@example.com", "--reset"])

    assert account.main() == 0
    assert f"{LIVE}/reset?t=a-single-use-token" in capsys.readouterr().out


def test_an_explicit_web_address_still_wins(monkeypatch, capsys):
    monkeypatch.setattr(settings, "WEB_URL", LIVE)
    monkeypatch.setattr(account, "rows", lambda query: [{"id": "family_account:f"}])
    monkeypatch.setattr(account.recover, "issue", lambda email: "tok")
    monkeypatch.setattr(
        sys, "argv",
        ["account.py", "--email", "family@example.com", "--reset", "--web", "http://192.168.1.20:3001"],
    )
    account.main()
    assert "http://192.168.1.20:3001/reset?t=tok" in capsys.readouterr().out


def test_on_the_laptop_the_reset_link_still_opens_the_product_on_3001():
    """The BFF's own port serves no pages; the product has always been on 3001."""
    assert settings.web_url("http://localhost:5056") == "http://localhost:3001"
    assert settings.web_url("http://127.0.0.1:5056") == "http://127.0.0.1:3001"
    # Anything else is taken as it is: behind the edge one origin serves both.
    assert settings.web_url(LIVE) == LIVE
    assert settings.web_url("http://localhost:3001") == "http://localhost:3001"
