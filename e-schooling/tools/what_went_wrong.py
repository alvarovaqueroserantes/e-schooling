"""Translating a failure into something a family can do.

Today, when Ollama is not running, the task is marked failed and the screen
shows this:

    Could not finish: <urlopen error [Errno 61] Connection refused>

Which is true and of no use at all. The family does not know what 61 is, or
that there is a model, or that it lives on 11434. All they see is that the
platform does not work and that it looks like their fault.

What this does is look at the exception and return a sentence saying **what
happened and what to do**, in the same style as `doctor.py`: never a problem
without a remedy, because a list of problems without remedies gets read once.

And what it does **not** do is invent an explanation. A failure it does not
recognize goes out exactly as it came, because a kind and wrong message is worse
than a technical and true one: the technical one can at least be pasted into a
search.

The `SystemExit`s this project writes pass through whole: they are already
written for a person, and translating them again would be translating twice.

**It does not guess which one went down: it asks.** The first version looked
for the port inside the message, and the test brought it down with the real
failure: a urllib `URLError` carries the URL nowhere — not in the text, not in
`.url`, not in `.filename` — so all that is left is “connection refused” without
saying to what. Measured, not assumed. So on a refused connection it knocks on
the four doors of this house and says which one does not open, which is also
the truth of that moment rather than a deduction from a string.
"""

from __future__ import annotations

import re
import urllib.error
import urllib.request

#: The ports of this house, with what lives on each one. A “connection refused”
#: without a port says nothing; with a port it says exactly which service has to
#: be started.
PORTS = {
    "11434": (
        "the model is not running on this machine",
        "open Ollama, or run it: ollama serve",
    ),
    "5055": (
        "the Open Notebook API is not running",
        "./e-schooling/tools/dev-stack.sh start",
    ),
    "8000": (
        "the database is not running",
        "./e-schooling/tools/dev-stack.sh start",
    ),
    "5056": (
        "the eSchooling service is not running",
        "./e-schooling/tools/dev-stack.sh start",
    ),
}

DOWN = re.compile(r"(connection refused|failed to establish|max retries|errno 61)", re.I)
MODEL_MISSING = re.compile(r"model ['\"]?([\w.:-]+)['\"]? not found", re.I)


#: From the bottom up. If the database is down, the API being down is not a
#: second problem: it is the same one, and naming the bottom one is naming the
#: one that has to be fixed.
ORDER = ["8000", "5055", "5056", "11434"]


def responds(url: str, timeout: float = 4.0) -> bool:
    """Whether anybody is behind that address.

    A single answer to “is this up?” for the whole project. `doctor.py` had its
    own, with the logic this file had already corrected, and once again it
    accused an API that was up and busy. Two answers to the same question drift
    apart; this is the right one.
    """
    try:
        with urllib.request.urlopen(url, timeout=timeout) as answer:
            return answer.status < 500
    except urllib.error.HTTPError:
        # A 404 or a 401 is an answer: somebody is there.
        return True
    except urllib.error.URLError as e:
        return not isinstance(e.reason, ConnectionRefusedError)
    except ConnectionRefusedError:
        return False
    except Exception:  # noqa: BLE001 - a timeout is not an absence
        return True


def listening(port: str, timeout: float = 4.0) -> bool:
    """Whether anybody is listening on that port.

    **A refused connection and a timeout are not the same thing**, and treating
    them alike is how this came to say “the API is not running” about an API that
    was running and busy. Refused means nobody is there; timed out means somebody
    is there and taking a while — which, with a task running behind it, is
    normal. Only the first one counts as down.

    When in doubt it says the service is up, because the cost of being wrong in
    that direction is accusing nobody, and in the other it is accusing the one
    who did not do it.
    """
    return responds(f"http://127.0.0.1:{port}/", timeout)


def which_is_down(text: str) -> str | None:
    """Which of the four is not answering right now.

    Asked rather than deduced from the message, because the message does not
    say: a urllib `URLError` arrives as “connection refused” and nothing more.
    And asking works out better anyway — it is the truth of this moment instead
    of an inference about a string.
    """
    # If somebody took the trouble to put the port in the message, believe it.
    for port in ORDER:
        if port in text:
            return port
    for port in ORDER:
        if not listening(port):
            return port
    return None


def plainly(error: BaseException | str) -> str:
    """The failure, said for whoever is going to read it.

    It returns a single string because that is what fits in a task's row: the
    cause and the remedy separated by a full stop.
    """
    # What this project says to itself is already written for a person:
    # “this source needs about 40,000 tokens and the model has 32,768…”.
    # Translating it again would be translating it twice.
    if isinstance(error, SystemExit):
        return str(error.code or "").strip() or "could not finish"

    text = f"{type(error).__name__}: {error}" if isinstance(error, BaseException) else str(error)

    missing = MODEL_MISSING.search(text)
    if missing:
        return (
            f"the model “{missing.group(1)}” is not downloaded. "
            f"Download it: ollama pull {missing.group(1)}"
        )

    if DOWN.search(text):
        port = which_is_down(text)
        if port:
            what, how = PORTS[port]
            return f"{what}. {how}"
        # Everything answers now: it went down and came back in the meantime,
        # which happens with Ollama. Saying “everything is fine” would be odd,
        # and saying “I do not know” is accurate.
        return (
            "a service stopped responding for a moment and is back now. "
            "Try again; if it happens again: uv run python e-schooling/tools/doctor.py"
        )

    # The two that only exist with a hosted provider. They are added because
    # they are real — an expired key and a rate limit do happen — and no more
    # are added on the strength of guessing: this file lets through what it does
    # not recognize precisely because a kind and wrong message is worse than a
    # technical and true one.
    if re.search(r"\b401\b", text) or "invalid_api_key" in text.lower():
        return (
            "the model provider rejected the API key. Check the saved credential "
            "or the environment variable: uv run python e-schooling/tools/doctor.py"
        )

    if re.search(r"\b402\b", text):
        return (
            "the model provider says the account has no credit. "
            "Top it up in the provider's dashboard, or switch back to the local models"
        )

    if re.search(r"\b429\b", text):
        return (
            "the provider is rate-limiting the requests. It retries on its own; "
            "if it keeps happening, lower ESCHOOLING_MAX_TASKS or wait a few minutes"
        )

    # A 502/503/504 from the API is almost always Ollama restarting on its own
    # and coming back halfway. The likely cause is named, and named as likely.
    if re.search(r"\b50[234]\b", text):
        return (
            "the model did not respond properly. This is usually Ollama restarting; "
            "if it stays like this: ./e-schooling/tools/dev-stack.sh gpu"
        )

    if "timed out" in text.lower() or "timeout" in text.lower():
        return (
            "it took too long. If the model is running on the CPU instead of the GPU, it is about "
            "eight times slower: ./e-schooling/tools/dev-stack.sh gpu"
        )

    # Not recognized: it goes out as it came. A kind and wrong message is worse
    # than a technical and true one.
    return text[:300]
