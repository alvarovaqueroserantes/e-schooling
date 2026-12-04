"""Making the context window the Modelfile asks for actually take effect.

`Modelfile.eschooling` declares `PARAMETER num_ctx 16384`, and its own comment
explains exactly why: past a certain length the model loses the structure
instructions and returns a guide with no tags, so no anchored citations — "it
fails silently, which is the worst way to fail".

**That fix has never worked.** Esperanto sends `num_ctx` on every single
request:

    # esperanto/providers/llm/ollama.py:118
    options["num_ctx"] = self._config.get("num_ctx", 8192)

An option in the request beats a PARAMETER in the Modelfile, so the model has
been running at 8,192 tokens the whole time, and the README and document 18 have
been saying 16k about a model that never had it. Ollama says so in its own log,
which is where this was finally caught:

    level=WARN msg="truncating input prompt" limit=8192 prompt=8426 keep=4

`keep=4` is the damning part: four tokens of the front survive, and the front is
where the instructions are.

The place that does work is upstream's own: `credential.config.num_ctx`
(migration 15), which reaches `AIFactory.create_language(config=...)` and from
there esperanto. It needs two things that are easy to get wrong separately — the
value on the credential, and **the model actually linked to that credential**,
because a model with no credential gets the env-var path and never sees the
config at all. `gpt-oss-eschooling` had no credential.

So this tool sets both and then **checks by loading the model and reading back
what Ollama says it got**, rather than by trusting that the write worked. That is
the whole lesson of the previous attempt: it was written, it looked right, and
nothing ever asked the model what window it actually had.

**A plain library tag is the same trap again.** A model pulled for a comparison
(`gemma4:26b-a4b-it-qat`) has no Modelfile and, until somebody links it, no
credential — so esperanto sends 8,192 for it while the Ollama credential says
32,768. The guard therefore asks for the window of the model that is about to
run, not the credential's, and `--model` links such a tag the same way the
prompts' models are linked.

Usage:
    uv run python e-schooling/tools/context_window.py --check
    uv run python e-schooling/tools/context_window.py
    uv run python e-schooling/tools/context_window.py --model gemma4:26b-a4b-it-qat
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import urllib.request
from collections.abc import Iterable
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import model_choice  # noqa: E402
import models  # noqa: E402
import settings  # noqa: E402
from migrate import record_id, rows, sql  # noqa: E402

MODELFILE = Path(__file__).parent.parent / "models" / "Modelfile.eschooling"
OLLAMA = settings.OLLAMA

#: The model `ollama create` builds from that Modelfile. The only model whose
#: window the Modelfile has anything to say about.
MODELFILE_MODEL = "gpt-oss-eschooling:latest"

#: What esperanto sends when a model's credential carries no `num_ctx`, and what
#: a model row with no credential at all gets.
ESPERANTO_DEFAULT = 8192

#: The window to ask for. Bigger than the Modelfile's 16,384 because the reason
#: for that number no longer holds: it was picked to cover the longest
#: transcript in the corpus (57,309 characters), and the corpus now takes whole
#: books and web pages — the longest source in this database is an article of
#: 83,374 characters, which is over 20,000 tokens on its own.
#:
#: Measured on this machine (M4 Pro, 24 GB unified): gpt-oss:20b loads at 16.3 GB
#: with a 32,768 window and stays at 100% GPU. The next step up would not.
WANTED = 32768


def declared() -> int | None:
    """What the Modelfile asks for. Kept only to report the gap."""
    if not MODELFILE.exists():
        return None
    found = re.search(r"(?m)^PARAMETER\s+num_ctx\s+(\d+)", MODELFILE.read_text())
    return int(found.group(1)) if found else None


def wanted_by_the_prompts() -> set[str]:
    """Every model name the prompts ask for on this machine.

    Asked of `model_choice` rather than written here, so renaming the model in
    one place does not leave this pointing at a model nobody uses — and so a
    local override counts, which reading the headers directly would miss.
    """
    return {c.model for c in model_choice.choices().values() if c.model}


#: The least held back for what the model produces: gpt-oss reasons at length
#: before it answers, and that reasoning shares the window with the input.
#: Measured on this installation, a guide is 800-1,700 tokens of visible output;
#: the reasoning is not visible and is the reason this is not 2,048.
#:
#: A request that sets a larger `max_tokens` holds back that instead (see
#: `reserved()`): the free tier gives the quiz 16,384 tokens and the family
#: lesson 12,288, and an input that leaves only 4,096 of the window gets its
#: document cut off before the end.
RESERVED = 4096

#: The densest real material in this database, measured across its 50 sources
#: with `o200k_base`: 3.98 characters per token. Rounded down, because the cost
#: of being wrong in this direction is a refusal and in the other it is a guide
#: with no citations.
CHARS_PER_TOKEN = 3.5


def _tagged(name: str) -> str:
    """Ollama lists an untagged model as `name:latest`."""
    return name if ":" in name else f"{name}:latest"


def _quoted(text: str) -> str:
    """A value safe inside a double-quoted SurrealQL string."""
    return text.replace("\\", "\\\\").replace('"', '\\"')


#: The fields read about a model row. `credential.config.num_ctx` follows the
#: record link, so the window comes back in the same query as the row.
MODEL_FIELDS = "id, name, provider, credential, credential.config.num_ctx AS num_ctx"


def _model_rows(model: str) -> list[dict]:
    """The model rows for a row id (`model:...`) or a name, tagged or not."""
    if model.startswith("model:"):
        try:
            return rows(f"SELECT {MODEL_FIELDS} FROM {record_id(model)};")
        except ValueError:
            return []
    found: list[dict] = []
    for name in sorted({model, _tagged(model)}):
        found += rows(f'SELECT {MODEL_FIELDS} FROM model WHERE name = "{_quoted(name)}";')
    return found


def model_window(model: str) -> int | None:
    """The window esperanto sends for this Ollama model, or None if unknown.

    Unknown means no row by that name or id, or a row that is not an Ollama
    model — a hosted model has no `num_ctx` to speak of, and guessing 8,192 for
    it would refuse material that fits.
    """
    found = [r for r in _model_rows(model) if r.get("provider") == "ollama"]
    if not found:
        return None
    row = found[0]
    if row.get("credential") and row.get("num_ctx"):
        return int(row["num_ctx"])
    return ESPERANTO_DEFAULT


def model_of(transformation_id: str) -> str | None:
    """The model row a transformation runs on, if it names one."""
    try:
        found = rows(f"SELECT model_id FROM {record_id(transformation_id)};")
    except Exception:  # noqa: BLE001 - not knowing leaves the old answer in place
        return None
    value = (found[0].get("model_id") if found else None) or None
    return str(value) if value else None


def window(model: str | None = None) -> int:
    """The window that will actually be sent, which is the only one that counts.

    Read from the credential rather than from the Modelfile, because that is
    what esperanto puts in the request — and esperanto's own default when it
    finds nothing there is 8,192, which is where this whole problem came from.

    With `model` (a name or a row id) it is **that model's** window: the
    credential's `num_ctx` if the row is linked to one that has it, 8,192 if it
    is not. That is what keeps the guard honest for a plain library tag nobody
    linked. A model this cannot find, or one that is not Ollama's, gets the
    answer this always gave.
    """
    if model:
        found = model_window(model)
        if found is not None:
            return found
    found_rows = rows("SELECT config FROM credential WHERE provider = 'ollama';")
    for row in found_rows:
        value = (row.get("config") or {}).get("num_ctx")
        if value:
            return int(value)
    return ESPERANTO_DEFAULT


def reserved(max_tokens: int | None = None) -> int:
    """The tokens held back for the output: the request's budget, never under `RESERVED`.

    Ollama counts what the model writes, reasoning included, against the same
    window as the input. Holding back less than the budget the request asks
    for lets an input through that leaves the document no room to finish.
    """
    return max(RESERVED, max_tokens or 0)


def fits(text: str, room: int | None = None, model: str | None = None,
         max_tokens: int | None = None) -> tuple[bool, int, int]:
    """Whether this input fits, as (does it, tokens it needs, tokens there are).

    Counted with a real tokeniser when one is available, because a ratio is a
    guess and this is a decision. `tiktoken` is already a dependency and
    `o200k_base` is the family gpt-oss's own tokeniser comes from.

    `model` is the model about to run; see `window()`. `max_tokens` is the
    output budget of the request about to be sent, and what is held back for
    the output; see `reserved()`.
    """
    have = room if room is not None else window(model)
    try:
        import tiktoken

        needed = len(tiktoken.get_encoding("o200k_base").encode(text))
    except Exception:  # noqa: BLE001 - a missing tokeniser must not stop a guide
        needed = int(len(text) / CHARS_PER_TOKEN)
    return needed + reserved(max_tokens) <= have, needed, have


def loaded() -> dict[str, int]:
    """What Ollama says each running model's window actually is.

    The only honest answer to “did it work”, and the one the previous attempt
    never asked for.
    """
    with urllib.request.urlopen(f"{OLLAMA}/api/ps", timeout=20) as answer:
        running = json.load(answer).get("models") or []
    return {m["name"]: int(m.get("context_length") or 0) for m in running}


def loaded_window(name: str, running: dict[str, int] | None = None) -> int:
    """The window a running model got, matching `name` and `name:latest` alike."""
    running = loaded() if running is None else running
    return next((got for n, got in running.items() if _tagged(n) == _tagged(name)), 0)


def warm(model: str, room: int) -> None:
    """Load a model the way esperanto loads it, so there is something to read back.

    `num_ctx` goes in the request on purpose. Warming the model *without* it
    loads it at the Modelfile's value instead, and this check reported “16384,
    TOO SMALL” against a correctly configured install for exactly that reason —
    it was measuring the Modelfile, which is the one number in this whole
    business that never mattered.

    What it does measure, and what is worth measuring, is whether Ollama can
    actually give that window on this machine: asked for more memory than there
    is, it quietly settles for less, and `/api/ps` is where it admits to it.
    """
    body = json.dumps({
        "model": model, "prompt": "ok", "stream": False,
        "options": {"num_ctx": room},
    }).encode()
    request = urllib.request.Request(
        f"{OLLAMA}/api/generate", body, {"Content-Type": "application/json"}
    )
    with urllib.request.urlopen(request, timeout=600):
        pass


def ollama_credential() -> str | None:
    found = rows("SELECT id FROM credential WHERE provider = 'ollama';")
    return str(found[0]["id"]) if found else None


def ollama_tags(base_url: str | None, timeout: float = 5) -> set[str] | None:
    """The models Ollama has at `base_url`, as tags, or None if nobody answers.

    Stricter than `what_went_wrong.responds()` on purpose. That one counts a
    timeout or a name that does not resolve as "somebody may be there", which is
    right for a busy API and wrong here: the question is whether *this* address,
    from *this* container, gets Ollama's list, and `localhost` inside a
    container is the container.
    """
    if not base_url:
        return None
    try:
        with urllib.request.urlopen(f"{base_url.rstrip('/')}/api/tags", timeout=timeout) as answer:
            listing = json.load(answer).get("models") or []
    except Exception:  # noqa: BLE001 - any failure is "not from here"
        return None
    return {_tagged(str(m.get("name") or "")) for m in listing if m.get("name")}


def answers(base_url: str | None, timeout: float = 5) -> bool:
    """Whether Ollama answers at `base_url` from where this runs."""
    return ollama_tags(base_url, timeout) is not None


def link(credential: str, names: Iterable[str], provider: str = "ollama") -> list[str]:
    """Links the `provider` rows called `names` to `credential`. Returns the names linked.

    Without this a model takes the env-var path, where the credential's config
    never arrives, which is how a value can be right in the database and wrong
    in every request. Only rows of that provider are ever touched.
    """
    linked = []
    for name in sorted(set(names)):
        query = (
            f'SELECT id, credential FROM model WHERE name = "{_quoted(name)}" '
            f'AND provider = "{_quoted(provider)}";'
        )
        for model in rows(query):
            if str(model.get("credential") or "") != credential:
                sql(f"UPDATE {model['id']} SET credential = {credential};")
                linked.append(name)
    return linked


def set_window(credential: str, window: int, names: Iterable[str]) -> dict:
    """Puts the window on the Ollama credential and links the models named."""
    sql(f"UPDATE {credential} SET config = {{ num_ctx: {int(window)} }};")
    return {"credential": credential, "window": window, "linked": link(credential, names)}


def apply(window: int = WANTED, also: Iterable[str] = ()) -> dict:
    """Puts the window on the credential and links the models that need it.

    `also` names more Ollama models to link, beyond the ones the prompts ask
    for: the library tags a comparison is about to run.

    **Refused unless the provider is local.** With a hosted provider the prompts
    name hosted models, and linking those rows to the Ollama credential would
    send every generation to a server that does not have them: a working hosted
    setup broken by a command meant to tune a laptop. For the same reason only
    rows whose provider is Ollama are ever linked.
    """
    if not models.LOCAL:
        raise SystemExit(
            f"the provider is “{models.PROVIDER}”, not local, so there is no "
            "Ollama window to set here, and linking the prompts' models to the "
            "Ollama credential would break them. Switch back first:\n"
            "  uv run python e-schooling/tools/provider.py --tier free"
        )
    credential = ollama_credential()
    if not credential:
        raise SystemExit(
            "there is no Ollama credential; `provider.py --tier free` creates one, "
            "or create it in the inherited panel (port 3000) before running this"
        )
    return set_window(credential, window, set(wanted_by_the_prompts()) | set(also))


def check(window_asked: int = WANTED, also: Iterable[str] = ()) -> int:
    """Loads each model the prompts name and reports the window it really got."""
    names = sorted(set(wanted_by_the_prompts()) | set(also))
    in_the_modelfile = declared()
    uses_the_modelfile = any(_tagged(n) == MODELFILE_MODEL for n in names)
    if uses_the_modelfile and in_the_modelfile and in_the_modelfile != window_asked:
        # Only worth saying when the model built from it is in use: a plain
        # library tag has no Modelfile, so the note would be about nothing.
        print(
            f"note: the Modelfile asks for {in_the_modelfile} and this asks for "
            f"{window_asked}. The Modelfile's value is inert either way — "
            "esperanto overrides it on every request."
        )
    configured = window()
    if configured != window_asked:
        print(
            f"the credential says {configured} and this asks for {window_asked}; "
            "run it without --check to set it"
        )
    bad = configured != window_asked
    for name in names:
        own = model_window(name)
        if own is not None and own < configured:
            print(
                f"  {name:28} is not linked to the Ollama credential, so esperanto "
                f"sends {own}; run this without --check (add --model {name} if the "
                "prompts do not ask for it)"
            )
            bad = True
            continue
        warm(name, configured)
        got = loaded_window(name)
        mark = "ok" if got >= configured else "REDUCED BY OLLAMA"
        print(f"  {name:28} asked {configured:6} · got {got:6}  {mark}")
        if got < configured:
            # Ollama settles for less when the memory is not there, and says
            # nothing about it anywhere a caller would look.
            bad = True
        print(
            f"      sources over about {int(got * CHARS_PER_TOKEN):,} characters "
            "are refused rather than truncated"
        )
    return 1 if bad else 0


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true", help="only report what is loaded")
    ap.add_argument("--window", type=int, default=WANTED)
    ap.add_argument(
        "--model", action="append", default=[],
        help="an Ollama model to link and check besides the prompts' own; repeatable",
    )
    args = ap.parse_args()

    if not args.check:
        done = apply(args.window, also=args.model)
        print(f"credential {done['credential']} set to num_ctx {done['window']}")
        for name in done["linked"]:
            print(f"  linked {name} to it")
        # Said rather than done, because restarting the API from here would
        # take the caller's own service down under them.
        print("\nrestart the API for it to reach esperanto:")
        print("  ./e-schooling/tools/dev-stack.sh restart api\n")
    return check(args.window, also=args.model)


if __name__ == "__main__":
    sys.exit(main())
