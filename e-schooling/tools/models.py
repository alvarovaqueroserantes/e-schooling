"""Everything that leaves this machine for a model goes through here.

Before this there were two doors and they did not agree. `generate_guide.
execute()` checked the GPU, refused an input that would not fit the window, and
retried a provider that had fallen over. `ask.run_transformation()` did none of
those three — same API, same models, no guards — so the two paths that call a
model behaved differently depending on which one you happened to be on, and the
weaker one was the one a family triggers by typing a question.

One door has three consequences, and only the first was the reason for building
it:

  * **The provider becomes a choice instead of an assumption.** The Ollama-only
    checks run when the provider is local and stand aside when it is not, so the
    same code is correct on the laptop and on a server with no GPU in it.
  * **There is somewhere to put a guard.** Two of them live here, in §2 below,
    and neither could exist while there were two doors — a guard on one of them
    is a guard with a hole next to it.
  * **A failure has one shape.** Retrying was tuned to "Ollama restarted itself
    and is answering 502". A hosted endpoint answers 429 and tells you when to
    come back, which the old loop treated as fatal.

What this module deliberately does **not** decide: which model to use, or with
which parameters. That is `model_choice.py` — the prompt's `model:` header, or
this machine's override file, which a tier writes — and putting it here as well
would make two sources of truth for one answer. Swapping the provider or the
tier is editing data, not editing this file.

What it does is **carry the answer to the request** (§4): a product call names
no model and no parameter, and it gets the parameters `model_choice` gives the
prompt behind the transformation, but only while that transformation is
installed on the model `model_choice` chose for it. Parameters tuned for one
model are not sent to another.

The one exception is a caller that names a model on purpose. Comparing models
(`evaluate_models.py`) has to send the same transformation to several of them,
so `generate()` takes an optional `model` and per-request generation
parameters, and a caller that passes any of them gets exactly those.
"""

from __future__ import annotations

import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).parent))
import onclient  # noqa: E402
import settings  # noqa: E402

#: Where the models run. `local` is Ollama on this machine and is what this
#: laptop has always done; anything else means a hosted endpoint, and the three
#: Ollama-shaped checks stand aside.
#:
#: This does not change *where the request goes* — generation still goes to the
#: inherited API, which resolves the provider from a credential row. It changes
#: which guards apply and how a failure is retried, which are the two things
#: that are genuinely different about a machine you do not own.
PROVIDER = (os.environ.get("ESCHOOLING_LLM_PROVIDER") or "local").strip().lower()
LOCAL = PROVIDER == "local"

#: Where embeddings go, **decided on its own and not by `PROVIDER` above**.
#:
#: The first version tied the two together and that was wrong, in a way that
#: only showed up against a real provider: **Groq serves no embedding model at
#: all.** Nor does it have to — generation and embedding are different jobs with
#: different vendors, and the combination “one provider for the model, another
#: for the vectors, or the vectors at home” is normal rather than exotic.
#:
#: So the rule is simple: if there is a hosted endpoint here, embeddings go
#: there; if not, they go to Ollama. OpenAI-shaped because every provider that
#: serves `bge-m3` speaks that, and `bge-m3` is the one we want — same weights
#: and the same 1024 dimensions as the local one, so the 1,547 vectors already
#: in the table stay valid and the two thresholds calibrated against its score
#: distribution keep meaning what they meant.
#:
#: Note the model is named differently on each side: `bge-m3:latest` for Ollama,
#: `BAAI/bge-m3` for most hosted providers. Same weights, so
#: `ESCHOOLING_EMBED_MODEL` moves with the endpoint.
EMBED_URL = (os.environ.get("ESCHOOLING_EMBED_URL") or "").rstrip("/")
EMBED_KEY = os.environ.get("ESCHOOLING_EMBED_KEY") or ""

#: How long to wait when a provider says “not now”. Ollama restarting takes
#: about thirteen seconds; a rate limit is usually shorter than that and says so
#: in a header. The cap exists so a wrong header cannot park a task for an hour.
MAX_WAIT = 120


def _say(report=None):
    return report or (lambda message, *rest: print(message, flush=True))


# ==========================================================================
# §1 · The transports
#
# Two functions, each doing exactly one thing, so a test can replace one and
# assert on whether it was reached. That is not a convenience: the privacy test
# in §2 has to prove the request did not go out, and a test that can only see
# the exception would pass just as happily if it went out and then raised.
# ==========================================================================


def _execute(transformation_id: str, text: str, **request: Any) -> Any:
    """The one call that runs a transformation. Replaced wholesale in tests.

    `request` carries the optional `model_id`, `max_tokens`, `temperature` and
    `reasoning`, and is empty unless a caller asked for one of them — so the
    body a product call sends is exactly the body it always sent.

    It returns the API's whole answer, because that answer now says which model
    ran and what it cost. A replacement may return just the text, which is what
    every test written before the answer had anything else in it does;
    `_answer()` reads both.
    """
    return onclient.post(
        "/api/transformations/execute",
        {"transformation_id": transformation_id, "input_text": text, **request},
    )


def _answer(raw: Any) -> tuple[str, dict[str, Any]]:
    """The text of an answer and the rest of it, whichever shape it came in."""
    if isinstance(raw, dict):
        text = raw.get("output") or raw.get("result") or ""
        return str(text), raw
    return str(raw or ""), {}


def registered_models() -> list[dict]:
    """The model rows the inherited API knows. A function so tests replace it."""
    listing = onclient.get("/api/models")
    return listing if isinstance(listing, list) else listing.get("models", [])


def _tagged(name: str) -> str:
    """Ollama lists an untagged model as `name:latest`."""
    return name if ":" in name else f"{name}:latest"


def model_id_for(model: str, registered: list[dict] | None = None) -> str:
    """The row id of a language model named `model`, or `model` if it is an id.

    Refused rather than guessed in both directions: a name nobody registered
    would otherwise fall back to the transformation's own model and the run
    would be recorded against a model it never used, and two rows with the same
    name (one per provider) are exactly the case where guessing picks the wrong
    one.
    """
    if model.startswith("model:"):
        return model
    rows = registered if registered is not None else registered_models()
    wanted = {model, _tagged(model)}
    found = sorted({
        str(row["id"])
        for row in rows
        if (row.get("name") in wanted or _tagged(str(row.get("name") or "")) in wanted)
        and (row.get("type") or "language") == "language"
    })
    if not found:
        raise SystemExit(
            f"no language model called “{model}” is registered in the inherited "
            "API. Register it in the technical panel (port 3000, Settings → "
            "Models) with its provider and credential, then try again."
        )
    if len(found) > 1:
        raise SystemExit(
            f"more than one model row is called “{model}”: {', '.join(found)}. "
            "Name the one you mean by its id."
        )
    return found[0]


def _embed_local(texts: list[str], model: str) -> list[list[float]]:
    req = urllib.request.Request(
        f"{settings.OLLAMA}/api/embed",
        data=json.dumps({"model": model, "input": texts}).encode(),
        headers={"Content-Type": "application/json"},
    )
    return json.load(urllib.request.urlopen(req, timeout=900))["embeddings"]


def _embed_hosted(texts: list[str], model: str) -> list[list[float]]:
    headers = {"Content-Type": "application/json"}
    if EMBED_KEY:
        headers["Authorization"] = f"Bearer {EMBED_KEY}"
    req = urllib.request.Request(
        f"{EMBED_URL}/embeddings",
        data=json.dumps({"model": model, "input": texts}).encode(),
        headers=headers,
    )
    try:
        answer = json.load(urllib.request.urlopen(req, timeout=900))
    except urllib.error.HTTPError as e:
        # The provider almost always says in the body what is wrong — “insufficient
        # credits”, “model not found” — and that is worth more than the number. A
        # twenty-line stack trace to say “add credit” is a bad message.
        detail = ""
        try:
            detail = (e.read() or b"").decode("utf-8", "replace")[:300].strip()
        except Exception:  # noqa: BLE001 - reading the reason must not break the error
            pass
        hints = {
            401: "the key is not valid; check ESCHOOLING_EMBED_KEY",
            402: "the account has no credit; add some in the provider's dashboard",
            404: f"that endpoint does not serve “{model}”; check ESCHOOLING_EMBED_MODEL",
            429: "too many requests; wait a little",
        }
        raise SystemExit(
            f"the embeddings provider answered {e.code}"
            + (f": {hints[e.code]}" if e.code in hints else "")
            + (f"\n  it said: {detail}" if detail else "")
            + "\n  Or keep the embeddings at home: remove ESCHOOLING_EMBED_URL and "
            "run `ollama pull bge-m3` (1.2 GB)."
        ) from e
    # Ordered by index rather than trusted to arrive in order: the spec says
    # they may not, and a silently reordered batch pairs every vector with the
    # wrong chunk — which is worse than an error because nothing looks wrong.
    rows = sorted(answer["data"], key=lambda d: d["index"])
    return [r["embedding"] for r in rows]


# ==========================================================================
# §2 · The two guards
#
# They protect different things and are deliberately separate. One is about
# what leaves; the other is about whether what came back is worth keeping.
# ==========================================================================


#: Shorter than this and a name is not looked for at all. Two reasons, and the
#: second was found by this module's own test on its first run.
#:
#: A one-letter name matches a standalone "A" in any English sentence. And even
#: at two letters, a plain substring search is wrong in a way that would have
#: been discovered in production: a child called **Bo** matches inside
#: “a·bo·ut”, so the guard would have refused every guide in the house and read
#: as the platform being broken. A guard that fires on healthy input is the
#: worst kind — it gets switched off, and then it is not a guard.
#:
#: So: word boundaries, and a floor underneath them.
MIN_NAME = 2


def _word(name: str) -> re.Pattern[str]:
    """`name` as a whole word, case-folded. Cached: this runs per request."""
    if name not in _WORDS:
        _WORDS[name] = re.compile(rf"\b{re.escape(name)}\b", re.IGNORECASE)
    return _WORDS[name]


_WORDS: dict[str, re.Pattern[str]] = {}


def identifiers() -> tuple[set[str], set[str]]:
    """Every child name and access token this installation holds.

    A function and not a constant so a test can replace it without a database,
    and so it is re-read rather than frozen at import: a child added after the
    process started must be protected too.
    """
    from migrate import rows

    names: set[str] = set()
    tokens: set[str] = set()
    for row in rows("SELECT name, access_token FROM student_profile;"):
        name = (row.get("name") or "").strip()
        token = (row.get("access_token") or "").strip()
        # A one-letter name would match half the alphabet. Two is the shortest
        # that can be looked for in a body of text without matching everything.
        if len(name) >= MIN_NAME:
            names.add(name)
        if token:
            tokens.add(token)
    return names, tokens


def refuse_if_identifying(text: str) -> None:
    """The net: nothing that names a child, or carries their key, leaves here.

    The allow-list in `generate_guide.profile_block()` is the first layer and
    the stronger one — it decides what a profile is allowed to become, so a
    column added to `student_profile` next month is invisible by default rather
    than sent by default.

    This is the second layer, and it is not redundant, because **the name can
    arrive through the material rather than through the profile**. The question
    box is adult-authenticated, so an adult writes “why does Nora keep getting
    confused about fractions?” and that sentence goes straight to two
    transformations. No allow-list can see that. This can.

    The access token is checked unconditionally and for a different reason: it
    is an unauthenticated URL that opens the child's whole view. That value in a
    third party's logs is the worst single outcome available here, and unlike a
    name it has no legitimate reason to appear anywhere near a prompt.
    """
    names, tokens = identifiers()
    for token in tokens:
        # A token is opaque and long, so a plain substring is right: it can
        # arrive glued to a URL and there is no such thing as a false positive
        # on forty random characters.
        if token in text:
            raise SystemExit(
                "refused to send: the text contains a child's access link. "
                "That token is the only thing standing between a stranger and "
                "everything that child can see, and it is not going to a "
                "third party."
            )
    for name in names:
        if len(name) < MIN_NAME:
            continue
        if _word(name).search(text):
            raise SystemExit(
                f"refused to send: the text names a child (“{name}”). The "
                "material a family owns can go to a model; who it is for "
                "cannot. Say “the student” instead."
            )


#: Below this a text is too short to judge. Borrowed from `quality.py`, which
#: arrived at it for the same reason: “it has no ideas” says nothing useful
#: about a heading and two lines.
ENOUGH_TO_JUDGE = 120


def check_evidence(out: str) -> None:
    """Abstains when a guide came back with nothing anyone can check.

    This replaces what `context_window.fits()` used to guard, and it is
    strictly stronger. `fits()` caught **one cause**: an input too long for the
    window, which Ollama answers by dropping the front of the prompt — the
    instructions — and returning a plausible text in an invented format with no
    reliability tags, so nothing can be anchored. That failure ran for days.

    But truncation is not the only way to arrive there. A model that formats
    differently, a provider that leaves its reasoning in the content, a prompt
    edited carelessly: all of them produce the same thing, and it is the most
    dangerous output this system can make — a complete, plausible, well-written
    lesson with **no evidence in it at all**, saved without an error because
    every downstream step handles "zero ideas" by doing nothing.

    So the guard moves from the cause to the failure, and stops being something
    that has to be revisited every time the provider changes.

    A deliberate note on what this does **not** cover: a story, a quiz and a
    narration carry no tags on purpose — “a story with [12:04] every two
    sentences is not a story”. Only the callers that ask for evidence get this
    check, which is why it is a parameter and not a default.
    """
    from anchor_citations import extract_ideas

    if len(out.split()) < ENOUGH_TO_JUDGE:
        return
    if extract_ideas(out):
        return
    raise SystemExit(
        "the model returned a guide with no reliability tags at all, so not "
        "one line of it can be traced to the material. That is what a "
        "truncated prompt looks like, and also what a model that ignored the "
        "format looks like. It is not saved, because a lesson nobody can "
        "check is worse than no lesson.\n"
        "  uv run python e-schooling/tools/context_window.py --check"
    )


#: A ceiling on one request, in characters of input. It guards **money**, which
#: is a different job from the guard above — that one guards evidence. Said out
#: loud here because they look similar enough that somebody will eventually
#: delete one believing it duplicates the other, and it matters which.
#:
#: The number is four times the largest excerpt the generators build (20,000
#: characters), so it never fires in normal use and does fire on a loop that has
#: started concatenating its own output.
MAX_INPUT_CHARS = int(os.environ.get("ESCHOOLING_MAX_INPUT_CHARS") or 80_000)


def check_size(text: str) -> None:
    if len(text) <= MAX_INPUT_CHARS:
        return
    raise SystemExit(
        f"refused to send {len(text):,} characters; the ceiling is "
        f"{MAX_INPUT_CHARS:,}. Nothing here builds an input that big, so this "
        "is a loop feeding on its own output rather than a long book. Raise "
        "ESCHOOLING_MAX_INPUT_CHARS if it really is a long book."
    )


# ==========================================================================
# §3 · The doors
# ==========================================================================


def _wait_for(error: urllib.error.HTTPError, attempt: int) -> float | None:
    """How long to wait, or None if this is not worth retrying.

    429 is the one the old loop got wrong. It only knew 502/503/504, which is
    Ollama restarting itself; a hosted endpoint says 429 and usually says in a
    header when to come back, and treating that as fatal throws away the rest of
    a twelve-week batch over a pause of four seconds.
    """
    if error.code == 429:
        header = (error.headers.get("Retry-After") or "").strip() if error.headers else ""
        if header.isdigit():
            return min(float(header), MAX_WAIT)
        return min(5.0 * attempt, MAX_WAIT)
    if error.code in (502, 503, 504):
        return min(20.0 * attempt, MAX_WAIT)
    return None


#: The reasoning controls a request may ask for: thinking `off` or `on`, or an
#: effort level. The inherited API maps them onto each provider and refuses one
#: a provider cannot honour.
REASONING = ("off", "on", "minimal", "low", "medium", "high", "xhigh", "max")


@dataclass(frozen=True)
class Generation:
    """One answered request, and what is known about how it was produced.

    `parameters` holds what was *asked for*; None means "not overridden", which
    is the product's default (8,192 output tokens, the model's configured
    temperature, no reasoning override). The API's own view of the effective
    values is in `details["parameters"]` when it reports one.
    """

    text: str
    model: str | None
    model_id: str | None
    model_name: str | None
    parameters: dict[str, Any]
    seconds: float
    attempts: int
    usage: dict[str, int] = field(default_factory=dict)
    finish_reason: str | None = None
    details: dict[str, Any] = field(default_factory=dict)


def _checked_parameters(max_tokens: int | None, temperature: float | None,
                        reasoning: str | None) -> dict[str, Any]:
    """The parameters as they will be sent, refused here rather than by the API."""
    if max_tokens is not None and (
        isinstance(max_tokens, bool) or not isinstance(max_tokens, int) or max_tokens < 1
    ):
        raise SystemExit(f"max_tokens has to be a positive whole number, not {max_tokens!r}")
    if temperature is not None and (
        isinstance(temperature, bool)
        or not isinstance(temperature, (int, float))
        or not 0 <= temperature <= 2
    ):
        raise SystemExit(f"temperature has to be between 0 and 2, not {temperature!r}")
    if reasoning is not None and reasoning not in REASONING:
        raise SystemExit(
            f"reasoning “{reasoning}” is not one of: {', '.join(REASONING)}"
        )
    return {"max_tokens": max_tokens, "temperature": temperature, "reasoning": reasoning}


def generate(transformation_id: str, text: str, *, tries: int = 3,
             report=None, expects_evidence: bool = False,
             model: str | None = None, max_tokens: int | None = None,
             temperature: float | None = None, reasoning: str | None = None) -> str:
    """Runs a transformation. The only way out of this codebase to a model.

    `expects_evidence` says whether the output is supposed to carry reliability
    tags. True for a teaching guide; false for a story, a quiz, a narration, a
    timeline or a list of search terms, none of which carry tags on purpose.

    `model`, `max_tokens`, `temperature` and `reasoning` are for a caller that
    compares models; see `generate_detailed()`. Without them the task's own
    parameters apply (§4). Returns the text, as it always has.
    """
    return generate_detailed(
        transformation_id, text, tries=tries, report=report,
        expects_evidence=expects_evidence, model=model, max_tokens=max_tokens,
        temperature=temperature, reasoning=reasoning,
    ).text


def generate_detailed(transformation_id: str, text: str, *, tries: int = 3,
                      report=None, expects_evidence: bool = False,
                      model: str | None = None, max_tokens: int | None = None,
                      temperature: float | None = None,
                      reasoning: str | None = None) -> Generation:
    """`generate()`, and what is known about how the answer was produced.

    A separate function rather than a richer return value from `generate()`:
    nine generators and the question path use that string, and changing what
    they get back is nine chances to break one for a feature none of them uses.
    Both go through the same guards, which is the point — a comparison that
    took a side door would be measuring a path the product does not use.

    `model` is a model row id (`model:...`) or a registered model name; absent,
    the transformation's own model runs. The other three are sent only when
    set: `max_tokens` (output budget, reasoning included), `temperature` and
    `reasoning` (see `REASONING`).

    **A caller that sets none of the four gets the task's parameters** from
    `task_parameters()`: the product's own call. A caller that sets any of them
    gets exactly what it set and nothing from the model choice, because a
    comparison that inherited this machine's tier would not be the comparison
    it says it is.
    """
    say = _say(report)
    if not model and max_tokens is None and temperature is None and reasoning is None:
        task = task_parameters(transformation_id, say)
        max_tokens = task.get("max_tokens")
        temperature = task.get("temperature")
        reasoning = task.get("reasoning")
    asked = _checked_parameters(max_tokens, temperature, reasoning)
    request: dict[str, Any] = {k: v for k, v in asked.items() if v is not None}
    if model:
        request["model_id"] = model_id_for(model)

    if LOCAL:
        # Only meaningful against Ollama, and both are measured decisions worth
        # keeping for the day the laptop is the provider again.
        import context_window
        import gpu

        named = model if model and not model.startswith("model:") else None
        gpu.make_sure(model=named, say=lambda m: say(m))
        # The window of the model that is about to run, not the credential's: a
        # library tag nobody linked gets esperanto's 8,192 whatever the
        # credential says, and a guard reading 32,768 would let Ollama truncate.
        runs_on = model or context_window.model_of(transformation_id)
        # The reserve is this request's own output budget, whether the caller
        # named it or the tier gave it to the task: a quiz asking for 16,384
        # tokens needs them free in the window, not 4,096.
        budget = asked["max_tokens"]
        room, needed, have = context_window.fits(text, model=runs_on, max_tokens=budget)
        if not room:
            link = f" --model {model}" if named else ""
            held = context_window.reserved(budget)
            why = f"max_tokens {budget:,}" if budget and budget >= held else "the least held back"
            raise SystemExit(
                f"this source needs about {needed:,} tokens and the output budget "
                f"reserves {held:,} more ({why}): {needed + held:,} in all, and the "
                f"model has {have:,}. Ollama would drop the front of the prompt — "
                "the instructions — or stop the document before it ends, so it is "
                "not sent. Either shorten the material, lower max_tokens, or raise "
                f"the window:\n  uv run python e-schooling/tools/context_window.py{link}"
            )

    check_size(text)
    refuse_if_identifying(text)

    seconds = 0.0
    raw: Any = ""
    attempts = 0
    for attempt in range(1, tries + 1):
        attempts = attempt
        started = time.monotonic()
        try:
            raw = _execute(transformation_id, text, **request)
            seconds = time.monotonic() - started
            break
        except urllib.error.HTTPError as e:
            wait = _wait_for(e, attempt)
            if wait is None or attempt == tries:
                raise
            say(
                f"    provider unavailable ({e.code}); retry "
                f"{attempt}/{tries - 1} in {wait:.0f}s"
            )
            time.sleep(wait)
    else:  # pragma: no cover - the loop always breaks or raises
        raw = ""

    out, answer = _answer(raw)
    if expects_evidence:
        check_evidence(out)

    reported = answer.get("generation")
    generation: dict[str, Any] = reported if isinstance(reported, dict) else {}
    counted = generation.get("usage")
    usage: dict[str, Any] = counted if isinstance(counted, dict) else {}
    return Generation(
        text=out,
        model=model,
        model_id=generation.get("model_id") or answer.get("model_id") or request.get("model_id"),
        model_name=generation.get("model_name"),
        parameters=asked,
        seconds=round(seconds, 3),
        attempts=attempts,
        usage={k: int(v) for k, v in usage.items() if isinstance(v, (int, float))},
        finish_reason=generation.get("finish_reason"),
        details={k: v for k, v in generation.items() if k not in ("usage", "finish_reason")},
    )


def embed(texts: list[str], model: str | None = None) -> list[list[float]]:
    """Embeds a batch. Same model either side of the move, on purpose.

    The question a family types reaches here through the search path, so it goes
    past the same net as everything else.
    """
    from anchor_citations import EMBED_MODEL

    model = model or EMBED_MODEL
    for text in texts:
        refuse_if_identifying(text)
    if EMBED_URL:
        return _embed_hosted(texts, model)
    try:
        return _embed_local(texts, model)
    except (urllib.error.URLError, OSError) as no:
        # Naming both ways out, because the useful answer depends on the
        # machine and this message is the only place anyone will look.
        raise SystemExit(
            f"nowhere to embed: there is no ESCHOOLING_EMBED_URL and Ollama at "
            f"{settings.OLLAMA} is not answering.\n"
            "  Either point ESCHOOLING_EMBED_URL at a hosted endpoint that "
            "serves bge-m3 (and set ESCHOOLING_EMBED_MODEL=BAAI/bge-m3),\n"
            "  or run Ollama with `ollama pull bge-m3` — it is 1.2 GB, not the "
            "fourteen the big model takes."
        ) from no


# ==========================================================================
# §4 · The task's own parameters
# ==========================================================================


#: How long before the same "these parameters were not sent" is said again for
#: one transformation. A batch of twelve guides says it once, the way `gpu.py`
#: says a split: a warning that repeats on every line is a warning nobody reads.
SAY_AGAIN = 600

_last_said: dict[str, float] = {}


def _say_now_and_then(key: str, message: str, say) -> None:
    if time.time() - _last_said.get(key, 0.0) >= SAY_AGAIN:
        _last_said[key] = time.time()
        say(message)


def installed_transformation(transformation_id: str) -> dict | None:
    """The installed transformation's `name` and the `model` it runs on, by name.

    A function so tests replace it. None when the id is not a transformation id
    or no row has it.
    """
    from migrate import record_id, rows

    try:
        query = f"SELECT name, model_id.name AS model FROM {record_id(transformation_id)};"
    except ValueError:
        return None
    found = rows(query)
    return found[0] if found else None


def task_parameters(transformation_id: str, say) -> dict[str, Any]:
    """The parameters `model_choice` gives the prompt this transformation runs.

    Empty — the product's defaults — in every case where sending them could be
    wrong, and said when that case is one somebody has to fix:

      * no prompt has parameters (no override file, or one without `params`):
        nothing is looked up at all;
      * the override file cannot be read: said, because the tier is not running;
      * the transformation is not one of eSchooling's prompts: not ours to tune;
      * **it is installed on a different model than the one chosen for it**:
        said, with the command that fixes it. That is a tier switched without
        reinstalling, or a sync that skipped a model nobody registered, and
        sixteen thousand tokens of reasoning budget meant for gemma4 have no
        business going to whatever is really installed.

    The prompt is found through the installed row's `name` and the prompt
    headers, because the transformation id is this database's and the file
    stem is what the override file keys by.
    """
    import model_choice

    try:
        chosen = model_choice.choices()
    except SystemExit as e:
        _say_now_and_then(
            "choice", f"    warning: no per-task parameters are sent, because the "
            f"model choice cannot be read: {e}", say,
        )
        return {}
    if not any(choice.params for choice in chosen.values()):
        return {}
    row = installed_transformation(transformation_id)
    if not row:
        return {}
    name = str(row.get("name") or "")
    stem = model_choice.stem_for_name(name)
    choice = chosen.get(stem) if stem else None
    if choice is None or not choice.params:
        return {}
    installed = str(row.get("model") or "")
    if not installed or _tagged(installed) != _tagged(choice.model or ""):
        _say_now_and_then(
            transformation_id,
            f"    warning: “{name}” is installed on {installed or 'no model'}, but "
            f"the model choice gives it {choice.model}, so its parameters "
            f"({model_choice.describe(choice.params)}) are not sent. Reinstall the "
            "transformations:\n"
            "      uv run python e-schooling/tools/transformations.py",
            say,
        )
        return {}
    return dict(choice.params)
