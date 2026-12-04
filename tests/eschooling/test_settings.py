"""The environment, read in one place, with nothing changed today.

This file has one job above the others: **prove that moving these constants
into a module changed no value.** Every default asserted below is the literal
that was typed into the code before `settings.py` existed, so a run with an
empty environment produces exactly the installation that already worked. If one
of these assertions ever has to be edited to make the suite pass, something was
renamed or re-defaulted by accident and the laptop stopped working.

The second job is the one that motivated the module. Three constants were
written down in more than one file — the uploads folder in two, the audio
folder in two, the Ollama address in three — and two copies of a constant is
one constant and one future disagreement. The tests at the bottom hold those
copies together by identity, so a new hardcoded path fails here rather than in
six months when a file is saved in one place and looked for in another.
"""

import importlib

import pytest
import settings

# ------------------------------- nothing changed when this module appeared


#: Everything this module reads. The tests below unset all of it before looking
#: at the defaults, because “with no environment you get what you always got” can
#: only be checked with no environment — and inside a container there is one.
#:
#: The first version did not do this, and it passed on the laptop and failed in
#: Docker, telling the truth about the environment and lying about what it
#: claimed to test.
READ_FROM_THE_ENVIRONMENT = (
    "ESCHOOLING_OLLAMA_URL", "ESCHOOLING_HOST", "ESCHOOLING_PORT", "PORT",
    "ESCHOOLING_CORS_ORIGINS", "ESCHOOLING_COOKIE_SECURE",
    "ESCHOOLING_COOKIE_SAMESITE", "ESCHOOLING_DATA_ROOT", "ESCHOOLING_UPLOADS",
    "ESCHOOLING_AUDIO", "ESCHOOLING_BACKUPS", "ESCHOOLING_PUBLIC_URL",
    # Stage 2B: facing the internet.
    "ESCHOOLING_SIGNUP_OPEN", "ESCHOOLING_EDGE_SECRET", "ESCHOOLING_LOGIN_ATTEMPTS",
    "ESCHOOLING_LOGIN_WINDOW_SECONDS", "ESCHOOLING_API_DOCS", "ESCHOOLING_MAX_UPLOAD_MB",
)


@pytest.fixture
def no_environment(monkeypatch):
    """`settings` reloaded as in a freshly cloned installation."""
    for name in READ_FROM_THE_ENVIRONMENT:
        monkeypatch.delenv(name, raising=False)
    yield importlib.reload(settings)
    monkeypatch.undo()
    importlib.reload(settings)


def test_the_defaults_are_exactly_what_was_hardcoded_before(no_environment):
    """The acceptance test for the whole of P0.

    These six values are copied from the code as it stood. They are written out
    as literals on purpose: deriving them from `settings` would make the test
    agree with any change, which is the opposite of what it is for.
    """
    s = no_environment
    assert s.OLLAMA == "http://localhost:11434"
    assert s.HOST == "127.0.0.1"
    assert s.PORT == 5056
    assert s.COOKIE_SAMESITE == "lax"
    assert s.COOKIE_SECURE is False
    assert s.origins(None) == [
        "http://localhost:3000", "http://127.0.0.1:3000",
        "http://localhost:3001", "http://127.0.0.1:3001",
    ]


def test_facing_the_internet_changes_nothing_on_the_laptop(no_environment):
    """Stage 2B's switches, unset: exactly what the laptop did before them.

    Open sign-up, the docs served, no edge in front, ten failed sign-ins per
    fifteen minutes, no upload cap beyond the per-kind ones, and the links built
    where they always were.
    """
    s = no_environment
    assert s.SIGNUP_OPEN is True
    assert s.API_DOCS is True
    assert s.EDGE_SECRET is None
    assert s.LOGIN_ATTEMPTS == 10
    assert s.LOGIN_WINDOW_SECONDS == 900
    assert s.MAX_UPLOAD_MB is None
    assert s.PUBLIC_URL == "http://localhost:5056"
    assert s.PUBLIC_ORIGIN == "http://localhost:5056"
    assert s.WEB_URL == "http://localhost:3001"


def test_the_live_values_are_read(no_environment, monkeypatch):
    """What `.env.live` sets, read back as the types the app uses."""
    live = {
        "ESCHOOLING_SIGNUP_OPEN": "false",
        "ESCHOOLING_EDGE_SECRET": "k7Jq2-long-random-value_9xZ",
        "ESCHOOLING_LOGIN_ATTEMPTS": "5",
        "ESCHOOLING_LOGIN_WINDOW_SECONDS": "900",
        "ESCHOOLING_API_DOCS": "false",
        "ESCHOOLING_MAX_UPLOAD_MB": "95",
        "ESCHOOLING_PUBLIC_URL": "https://eschooling.eschooling-edge.workers.dev/",
        "ESCHOOLING_COOKIE_SECURE": "true",
    }
    for name, value in live.items():
        monkeypatch.setenv(name, value)
    s = importlib.reload(settings)
    assert s.SIGNUP_OPEN is False
    assert s.API_DOCS is False
    assert s.EDGE_SECRET == "k7Jq2-long-random-value_9xZ"
    assert s.LOGIN_ATTEMPTS == 5
    assert s.LOGIN_WINDOW_SECONDS == 900
    assert s.MAX_UPLOAD_MB == 95
    assert s.PUBLIC_URL == "https://eschooling.eschooling-edge.workers.dev"
    assert s.PUBLIC_ORIGIN == "https://eschooling.eschooling-edge.workers.dev"
    # Behind the edge the pages and the BFF share the origin.
    assert s.WEB_URL == s.PUBLIC_URL


def test_the_paths_still_land_inside_the_checkout(no_environment):
    s = no_environment
    assert s.UPLOADS == s.CODE_ROOT / "data" / "uploads"
    assert s.AUDIO == s.CODE_ROOT / "data" / "audio"
    assert s.BACKUPS == s.CODE_ROOT / "backups"


# ------------------------------------------------- the environment is read


def test_a_path_can_be_moved_off_the_checkout(monkeypatch, tmp_path):
    """The point of the exercise: on a server the data is not in the repo."""
    monkeypatch.setenv("ESCHOOLING_DATA_ROOT", str(tmp_path / "data"))
    monkeypatch.setenv("ESCHOOLING_BACKUPS", str(tmp_path / "backups"))
    again = importlib.reload(settings)
    try:
        assert again.UPLOADS == tmp_path / "data" / "uploads"
        assert again.AUDIO == tmp_path / "data" / "audio"
        assert again.BACKUPS == tmp_path / "backups"
        # And the code root is still the code root: they stop being the same
        # thing the moment the code is in an image and the data is on a volume.
        assert again.CODE_ROOT != again.DATA_ROOT
    finally:
        monkeypatch.undo()
        importlib.reload(settings)


def test_the_origins_list_is_read_from_one_comma_separated_string():
    assert settings.origins("https://home.example") == ["https://home.example"]
    assert settings.origins("https://a.example, https://b.example") == [
        "https://a.example", "https://b.example",
    ]


def test_a_trailing_slash_is_dropped_because_an_origin_header_never_has_one():
    """The failure this prevents is indistinguishable from a missing entry.

    A browser sends `Origin: https://home.example`, never with a slash. An
    allow-list entry that carries one simply never matches, and what the family
    sees is that signing in works and nothing loads — which reads as broken
    auth and is a typo.
    """
    assert settings.origins("https://home.example/") == ["https://home.example"]
    assert settings.origins(" https://a.example/ , https://b.example ") == [
        "https://a.example", "https://b.example",
    ]


def test_unset_falls_back_to_the_two_local_pairs():
    """Nobody configured this, which is the laptop, and is fine."""
    assert settings.origins(None) == list(settings.DEV_ORIGINS)


def test_set_but_listing_nothing_is_refused_rather_than_defaulted():
    """The bug this test found on its first run.

    `ESCHOOLING_CORS_ORIGINS=","` parsed to an empty list, which means *no
    origin is allowed*. The browser then blocks every request and the server
    logs nothing, because as far as it is concerned it answered correctly —
    the exact shape of silent failure this module exists to stop.

    Unset is "nobody configured this". Set to nothing usable is somebody
    trying and getting it wrong, and those two deserve different answers.
    """
    for typo in ("", "   ", ",", " , ", ",,,"):
        with pytest.raises(SystemExit) as why:
            settings.origins(typo)
        assert "allows nobody" in str(why.value) or "allow the local pairs" in str(why.value)


# ----------------------------------------------------------------- truthy


def test_the_string_false_is_not_true():
    """`bool("false")` is True, and that is how a cookie ships with the wrong
    flag and nobody notices for a week."""
    assert settings.truthy("false") is False
    assert settings.truthy("0") is False
    assert settings.truthy("no") is False
    assert settings.truthy("1") is True
    assert settings.truthy("true") is True
    assert settings.truthy("sí") is True  # english-guard: allow


def test_unset_means_the_default_and_not_false():
    assert settings.truthy(None, default=True) is True
    assert settings.truthy("", default=True) is True
    assert settings.truthy(None) is False


# --------------------------------------------------------- the cookie guard


def test_samesite_none_without_secure_is_refused():
    """The one browsers drop in silence.

    Chrome and Safari reject a `SameSite=None` cookie that is not `Secure` and
    tell the server nothing. Signing in appears to work and every request after
    it is a 401. Refusing at startup puts the error where the cause is.
    """
    with pytest.raises(SystemExit) as why:
        settings.check_cookie("none", secure=False)
    assert "ESCHOOLING_COOKIE_SECURE" in str(why.value)

    # And the same pair with Secure on is the configuration a hosted split
    # origin actually needs, so it must pass.
    settings.check_cookie("none", secure=True)


def test_a_samesite_that_is_not_a_samesite_is_refused():
    with pytest.raises(SystemExit) as why:
        settings.check_cookie("laxx", secure=False)
    assert "lax, strict or none" in str(why.value)


def test_what_this_laptop_runs_today_passes():
    settings.check_cookie(settings.COOKIE_SAMESITE, settings.COOKIE_SECURE)


def test_an_https_public_address_needs_a_secure_cookie():
    """A refusal, not a warning: a warning is a line nobody reads in a container log.

    Nothing would visibly break without `Secure`, which is exactly why it has to
    stop the process: the session could also travel over plain http, and no
    screen would ever say so.
    """
    with pytest.raises(SystemExit) as why:
        settings.check_public_cookie("https://eschooling.example.org", secure=False)
    assert "ESCHOOLING_COOKIE_SECURE=true" in str(why.value)

    settings.check_public_cookie("https://eschooling.example.org", secure=True)
    # On loopback over http it stays the laptop's business.
    settings.check_public_cookie("http://localhost:5056", secure=False)


def test_an_https_public_address_without_a_secure_cookie_stops_the_import(
    no_environment, monkeypatch
):
    monkeypatch.setenv("ESCHOOLING_PUBLIC_URL", "https://eschooling.example.org")
    with pytest.raises(SystemExit):
        importlib.reload(settings)


# ------------------------------------------------- the switches of stage 2B


@pytest.mark.parametrize("raw", ["true", "TRUE", " 1 ", "yes", "on"])
def test_a_switch_reads_yes(raw):
    assert settings.flag("ESCHOOLING_SIGNUP_OPEN", default=False, raw=raw) is True


@pytest.mark.parametrize("raw", ["false", "False", "0", "no", "off"])
def test_a_switch_reads_no(raw):
    assert settings.flag("ESCHOOLING_SIGNUP_OPEN", default=True, raw=raw) is False


@pytest.mark.parametrize("raw", ["", "   "])
def test_an_empty_switch_is_its_default(raw):
    assert settings.flag("ESCHOOLING_API_DOCS", default=True, raw=raw) is True
    assert settings.flag("ESCHOOLING_API_DOCS", default=False, raw=raw) is False


@pytest.mark.parametrize("typo", ["flase", "ture", "disabled", "2"])
def test_a_switch_that_is_neither_yes_nor_no_stops_the_process(typo):
    """Unlike `truthy`, which would read `flase` as no and move on."""
    with pytest.raises(SystemExit) as why:
        settings.flag("ESCHOOLING_API_DOCS", default=True, raw=typo)
    assert "ESCHOOLING_API_DOCS" in str(why.value)
    assert "true or false" in str(why.value)


def test_a_number_inside_its_range_is_read():
    assert settings.whole("ESCHOOLING_LOGIN_ATTEMPTS", 10, low=1, high=1000, raw="1") == 1
    assert settings.whole("ESCHOOLING_LOGIN_ATTEMPTS", 10, low=1, high=1000, raw=" 1000 ") == 1000
    assert settings.whole("ESCHOOLING_LOGIN_ATTEMPTS", 10, low=1, high=1000, raw="") == 10
    assert settings.whole("ESCHOOLING_MAX_UPLOAD_MB", None, low=1, high=500, raw="") is None


@pytest.mark.parametrize("raw", ["0", "-5", "1001", "1.5", "ten", "5 attempts"])
def test_a_number_outside_its_range_or_not_a_number_stops_the_process(raw):
    with pytest.raises(SystemExit) as why:
        settings.whole("ESCHOOLING_LOGIN_ATTEMPTS", 10, low=1, high=1000, raw=raw)
    assert "ESCHOOLING_LOGIN_ATTEMPTS" in str(why.value)
    assert "from 1 to 1000" in str(why.value)


@pytest.mark.parametrize(
    ("name", "raw"),
    [
        ("ESCHOOLING_LOGIN_WINDOW_SECONDS", "0"),
        ("ESCHOOLING_LOGIN_WINDOW_SECONDS", "59"),
        ("ESCHOOLING_LOGIN_WINDOW_SECONDS", "86401"),
        ("ESCHOOLING_MAX_UPLOAD_MB", "0"),
        ("ESCHOOLING_MAX_UPLOAD_MB", "501"),
        ("ESCHOOLING_MAX_UPLOAD_MB", "9500"),
        ("ESCHOOLING_LOGIN_ATTEMPTS", "0"),
    ],
)
def test_each_number_is_checked_at_import(no_environment, monkeypatch, name, raw):
    monkeypatch.setenv(name, raw)
    with pytest.raises(SystemExit) as why:
        importlib.reload(settings)
    assert name in str(why.value)


def test_an_edge_secret_is_read_as_given():
    assert settings.edge_secret("  k7Jq2-long-random-value_9xZ  ") == "k7Jq2-long-random-value_9xZ"
    # Set but empty is unset, the same as every other setting here.
    assert settings.edge_secret("") is None
    assert settings.edge_secret("   ") is None


@pytest.mark.parametrize(
    "bad",
    [
        "x7Qz",
        "has a space in the middle",
        "tab\tinside-the-secret",
        # A non-ASCII letter, built from its code point so this file stays ASCII.
        "non-ascii-s" + chr(0xE9) + "cret-value",
    ],
)
def test_an_edge_secret_that_cannot_be_one_is_refused_without_being_echoed(bad):
    """A startup error lands in a log, and a secret in a log has to be rotated."""
    with pytest.raises(SystemExit) as why:
        settings.edge_secret(bad)
    assert "ESCHOOLING_EDGE_SECRET" in str(why.value)
    assert bad.strip() not in str(why.value)


def test_the_public_address_must_be_an_address(no_environment, monkeypatch):
    for bad in ("localhost:5056", "eschooling.example.org", "ftp://files.example.org", "https://"):
        with pytest.raises(SystemExit) as why:
            settings.public_url(bad)
        assert "ESCHOOLING_PUBLIC_URL" in str(why.value)
    assert settings.public_url("https://eschooling.example.org/") == "https://eschooling.example.org"


@pytest.mark.parametrize(
    ("url", "origin"),
    [
        ("http://localhost:5056", "http://localhost:5056"),
        ("https://eschooling.example.org/", "https://eschooling.example.org"),
        ("https://eschooling.example.org:443/learn/x", "https://eschooling.example.org"),
        ("http://Example.ORG:80", "http://example.org"),
        ("http://[::1]:3001", "http://[::1]:3001"),
        ("null", ""),
        ("http://[::1", ""),
    ],
)
def test_an_origin_is_written_the_way_a_browser_sends_it(url, origin):
    assert settings.origin_of(url) == origin


# ------------------------------------- the copies are held together by identity


def test_every_module_that_talks_to_ollama_uses_the_same_address():
    """Three files had this typed into them separately.

    Asserting equality against `settings` rather than against a literal is the
    point: whoever changes the address changes it once, and a fourth copy
    appearing anywhere fails here.
    """
    import anchor_citations
    import context_window
    import gpu

    assert gpu.OLLAMA == settings.OLLAMA
    assert context_window.OLLAMA == settings.OLLAMA
    assert anchor_citations.OLLAMA == settings.OLLAMA


def test_the_uploads_folder_is_one_folder_and_not_two():
    """It was computed independently in the server and in the loader.

    They agreed, because both said `parents[2]/data/uploads` — until the day
    one of them is served from an image where `parents[2]` is a different
    directory, and then a file is written in one place and looked for in
    another.
    """
    import ingest_documents

    assert ingest_documents.UPLOADS == settings.UPLOADS


def test_the_audio_folder_is_one_folder_and_not_two():
    import read_aloud

    assert read_aloud.AUDIO == settings.AUDIO


def test_the_backup_no_longer_insists_on_being_on_the_same_machine():
    """This one was not a duplicate. It was a bug.

    `backup.py` had `http://127.0.0.1:8000` written into it and never read
    `SURREAL_URL`, so on this laptop it worked by coincidence and on any other
    machine it would have gone looking for a database that is not there.
    """
    import backup
    from migrate import config

    assert backup.HTTP == config()[0]
    assert "127.0.0.1" not in backup.HTTP or config()[0] == backup.HTTP
