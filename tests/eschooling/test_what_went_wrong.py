"""What a family sees when something goes down.

Today, with Ollama off, the screen shows this:

    Could not finish: <urlopen error [Errno 61] Connection refused>

True, and of no use at all. Whoever reads it does not know what 61 is, or that
there is a model, or that it lives on 11434. All they see is that the platform
does not work and that it looks like their fault.

The rule that governs this file is the opposite of the expected one: **a failure
it does not recognize goes out exactly as it came.** A kind and wrong message is
worse than a technical and true one — the technical one, at least, can be pasted
into a search. So the tests are as much about what it translates as about what
it refuses to translate.
"""

import urllib.error
from pathlib import Path

import pytest
import what_went_wrong
from what_went_wrong import plainly


@pytest.fixture
def down(monkeypatch):
    """Lets a test choose which ports answer, without touching the real machine."""
    ports: set[str] = set()
    monkeypatch.setattr(
        what_went_wrong, "listening", lambda port, timeout=1.5: port not in ports
    )
    return ports


REAL = urllib.error.URLError(OSError(61, "Connection refused"))


def test_the_real_failure_does_not_say_what_it_could_not_reach():
    """The measurement that brought down the first version of this file.

    It looked for the port inside the message. A urllib `URLError` carries the
    URL nowhere — not in the text, not in `.url`, not in `.filename` — so all
    that arrives is “connection refused” without saying to what.
    """
    assert str(REAL) == "<urlopen error [Errno 61] Connection refused>"
    assert getattr(REAL, "url", None) is None
    assert getattr(REAL, "filename", None) is None


def test_a_model_that_is_off_is_named_and_so_is_how_to_start_it(down):
    """The most common failure of all, and the one that was told worst."""
    down.add("11434")
    said = plainly(REAL)
    assert "model is not running" in said
    assert "ollama" in said.lower()
    assert "Errno" not in said


def test_the_bottom_one_is_named_when_several_are_down(down):
    """If the database is down, the API being down is not a second problem: it
    is the same one. Naming the bottom one is naming the one to fix."""
    down.update({"8000", "5055", "11434"})
    assert "database" in plainly(REAL)


def test_every_service_in_this_house_has_its_own_sentence(down):
    for port, signal in (
        ("11434", "model"),
        ("5055", "Open Notebook API"),
        ("8000", "database"),
        ("5056", "eSchooling service"),
    ):
        down.clear()
        down.add(port)
        said = plainly(REAL)
        assert signal in said, port
        assert "dev-stack" in said or "ollama" in said.lower()


def test_if_everything_answers_by_the_time_it_looks_it_says_that(down):
    """It happens with Ollama, which restarts on its own. Saying “everything is
    fine” would be odd, and saying “I do not know” is accurate."""
    said = plainly(REAL)
    assert "for a moment" in said
    assert "doctor.py" in said


def test_a_model_that_is_not_downloaded_says_which_one_and_how():
    said = plainly('HTTPError: model "gpt-oss-eschooling:latest" not found')
    assert "gpt-oss-eschooling:latest" in said
    assert "ollama pull gpt-oss-eschooling:latest" in said


def test_a_502_points_at_the_likely_cause_and_says_it_is_likely():
    said = plainly("HTTPError: HTTP Error 502: Bad Gateway")
    assert "usually" in said
    assert "dev-stack.sh gpu" in said


def test_a_timeout_brings_up_the_gpu():
    """Because it almost always is that: the model fallen back to the CPU runs
    eight times slower, and what shows from outside is the time running out."""
    assert "gpu" in plainly("TimeoutError: the read operation timed out")


def test_what_this_project_already_says_well_is_left_alone():
    """This code's `SystemExit`s are written for a person:
    “this source needs about 40,000 tokens and the model has 32,768…”.
    Translating them again would be translating them twice."""
    mine = SystemExit(
        "this source needs about 40,000 tokens and the model has 32,768. "
        "Either shorten the material or raise the window"
    )
    assert plainly(mine).startswith("this source needs about 40,000 tokens")


def test_a_failure_it_does_not_recognize_goes_out_as_it_came():
    """The rule that holds up everything else. A kind and wrong message is worse
    than a technical and true one."""
    odd = ValueError("invalid literal for int() with base 10: 'nine'")
    said = plainly(odd)
    assert "ValueError" in said and "nine" in said
    # And nothing invented on top.
    assert "dev-stack" not in said and "ollama" not in said.lower()


def test_it_never_returns_something_empty():
    """A failed task's row with no text is a task that failed without saying
    anything, which is where we came from."""
    for anything in (SystemExit(), SystemExit(0), Exception(), ValueError("")):
        assert plainly(anything).strip()


def test_what_it_returns_fits_in_a_task_row():
    long = ValueError("x" * 5000)
    assert len(plainly(long)) <= 300


def test_busy_is_not_the_same_as_down(monkeypatch):
    """How this came to say “the API is not running” about an API that was
    running and busy.

    A refused connection means nobody is listening. A timeout means somebody is
    there and taking a while — which, with a task running behind it, is normal.
    Only the first is an absence, and when in doubt the service counts as up:
    being wrong that way accuses nobody, and the other way it accuses the one who
    did not do it.
    """
    import socket

    def slow(url, timeout=None):
        raise urllib.error.URLError(socket.timeout("timed out"))

    monkeypatch.setattr(what_went_wrong.urllib.request, "urlopen", slow)
    assert what_went_wrong.listening("5055") is True

    # And a timeout that escapes without being wrapped in URLError, which also happens.
    def raw(url, timeout=None):
        raise TimeoutError("timed out")

    monkeypatch.setattr(what_went_wrong.urllib.request, "urlopen", raw)
    assert what_went_wrong.listening("5055") is True


def test_refused_is_an_absence(monkeypatch):
    def closed(url, timeout=None):
        raise urllib.error.URLError(ConnectionRefusedError(61, "Connection refused"))

    monkeypatch.setattr(what_went_wrong.urllib.request, "urlopen", closed)
    assert what_went_wrong.listening("5055") is False


def test_an_error_response_is_still_a_response(monkeypatch):
    """The BFF answers 404 on `/`. Somebody is there."""
    def not_found(url, timeout=None):
        raise urllib.error.HTTPError(url, 404, "Not Found", {}, None)

    monkeypatch.setattr(what_went_wrong.urllib.request, "urlopen", not_found)
    assert what_went_wrong.listening("5056") is True


def test_there_is_a_single_answer_to_whether_something_is_up():
    """`doctor.py` had its own, with the logic this file had already corrected,
    and it once again accused an API that was up and **busy** — with complete
    confidence and with the command to start it underneath.

    Two answers to the same question drift apart. This is the right one, and the
    other file uses it.
    """
    import doctor

    source = Path(doctor.__file__).read_text()
    assert "from what_went_wrong import responds" in source
    assert "except Exception:  # noqa: BLE001 - any failure means “not there”" not in source


def test_a_500_is_a_broken_service_and_not_an_absent_one(monkeypatch):
    """A 500 answers, so somebody is there — but it is not serving. It counts as
    down because the question is whether it serves, not whether it breathes."""
    class ServerError:
        status = 500
        def __enter__(self): return self
        def __exit__(self, *a): return False

    monkeypatch.setattr(
        what_went_wrong.urllib.request, "urlopen", lambda url, timeout=None: ServerError()
    )
    assert what_went_wrong.responds("http://127.0.0.1:5055/health") is False
