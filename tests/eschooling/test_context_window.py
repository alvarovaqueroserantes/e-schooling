"""The context window, and the fix that never took effect.

`Modelfile.eschooling` has declared `PARAMETER num_ctx 16384` since the day the
problem was first diagnosed, and its comment says exactly what happens without
it: the model loses the structure instructions and returns a guide with no
tags, so nothing can be anchored — “it fails silently, which is the worst way to
fail”.

It never worked. Esperanto sends `num_ctx` on every request:

    options["num_ctx"] = self._config.get("num_ctx", 8192)

and an option in a request beats a PARAMETER in a Modelfile. The model ran at
8,192 tokens for days while the README, document 18 and a docstring all said
16k. Ollama had been saying so the whole time, in its own log:

    msg="truncating input prompt" limit=8192 prompt=8426 keep=4

So these tests are about the two ways that happened:

  * **the value has to be where esperanto reads it** — on the credential, not in
    the Modelfile;
  * **and the model has to be linked to that credential**, or it takes the
    env-var path and never sees the config at all. `gpt-oss-eschooling` was not
    linked, which would have made the first half look done and change nothing.

And one about the guard that stops it being silent again: an input that will not
fit is refused before it is sent, because Ollama does not refuse it — it drops
the front of the prompt and answers anyway.
"""

import context_window
import pytest


@pytest.fixture
def db(monkeypatch):
    """The credential and model tables, in a dict."""
    state = {
        "credential": [{"id": "credential:x", "provider": "ollama", "config": None}],
        "model": [
            {"id": "model:guide", "name": "gpt-oss-eschooling:latest", "credential": None},
            {"id": "model:other", "name": "llama3.1:8b", "credential": "credential:x"},
        ],
    }

    def rows(query: str):
        if "FROM credential" in query:
            return state["credential"]
        if "FROM model" in query:
            name = query.split('name = "')[1].split('"')[0]
            return [m for m in state["model"] if m["name"] == name]
        return []

    def sql(query: str):
        if query.startswith("UPDATE credential:x SET config"):
            state["credential"][0]["config"] = {
                "num_ctx": int(query.split("num_ctx:")[1].split("}")[0])
            }
        elif "SET credential" in query:
            key = query.split()[1]
            for m in state["model"]:
                if m["id"] == key:
                    m["credential"] = query.split("=")[-1].strip(" ;")
        return []

    monkeypatch.setattr(context_window, "rows", rows)
    monkeypatch.setattr(context_window, "sql", sql)
    monkeypatch.setattr(
        context_window, "wanted_by_the_prompts", lambda: {"gpt-oss-eschooling:latest"}
    )
    return state


def test_with_nothing_configured_the_window_is_esperantos_own_default(db):
    """The number that was really in force, and the one nobody wrote down."""
    assert context_window.window() == 8192


def test_the_window_is_read_from_where_esperanto_reads_it(db):
    context_window.apply(32768)
    assert db["credential"][0]["config"] == {"num_ctx": 32768}
    assert context_window.window() == 32768


def test_a_model_with_no_credential_is_linked_to_one(db):
    """Half the bug, and the half that would have looked fixed.

    A model with no credential takes the env-var path in `open_notebook/ai/
    models.py`, where `config` stays empty — so the num_ctx sitting correctly on
    the credential never reaches the request.
    """
    assert db["model"][0]["credential"] is None
    done = context_window.apply(32768)
    assert db["model"][0]["credential"] == "credential:x"
    assert done["linked"] == ["gpt-oss-eschooling:latest"]

    # Idempotent: a second run has nothing left to link.
    assert context_window.apply(32768)["linked"] == []


def test_with_no_ollama_credential_it_says_so_rather_than_writing_nothing(db):
    db["credential"].clear()
    with pytest.raises(SystemExit) as why:
        context_window.apply(32768)
    assert "no Ollama credential" in str(why.value)


# ------------------------------------------------ what fits, and what does not


def test_an_input_that_fits_is_allowed_and_one_that_does_not_is_not():
    """The arithmetic that decides whether a guide is worth attempting.

    Room is left for what the model writes, because gpt-oss reasons at length
    before answering and that reasoning shares the window with the input.
    """
    small = "The Nile flooded every year. " * 100
    ok, needed, have = context_window.fits(small, room=32768)
    assert ok and have == 32768 and 0 < needed < 32768

    huge = "The Nile flooded every year. " * 40_000
    ok, needed, _ = context_window.fits(huge, room=32768)
    assert not ok and needed > 32768


def test_the_reserve_is_what_makes_a_near_miss_a_refusal(db):
    """An input that fits with nothing to spare does not fit: the answer has to
    go somewhere, and Ollama makes room for it by dropping the front."""
    text = "word " * 4000
    _, needed, _ = context_window.fits(text)
    just_enough = needed + context_window.RESERVED
    assert context_window.fits(text, room=just_enough)[0] is True
    assert context_window.fits(text, room=just_enough - 1)[0] is False


def test_the_reserve_is_the_requests_output_budget_and_never_less_than_the_floor(db):
    """A quiz with 16,384 tokens of budget needs them free in the window.

    Ollama counts the output, reasoning included, against the same window as
    the input, so an input that leaves 4,096 tokens lets a long document start
    and cuts it off before the end.
    """
    text = "word " * 4000
    _, needed, _ = context_window.fits(text)
    room = needed + 8000
    assert context_window.fits(text, room=room)[0] is True
    assert context_window.fits(text, room=room, max_tokens=16384)[0] is False
    assert context_window.fits(text, room=needed + 16384, max_tokens=16384)[0] is True
    # A small budget does not shrink the reserve under the floor.
    assert context_window.fits(text, room=needed + 4095, max_tokens=1024)[0] is False
    assert context_window.reserved(None) == context_window.reserved(1024) == 4096
    assert context_window.reserved(12288) == 12288


def test_without_a_tokeniser_it_still_answers_and_answers_conservatively(monkeypatch):
    """A missing tokeniser must not stop a guide being written, and the fallback
    has to err towards refusing: the cost of being wrong that way is a message,
    and the other way it is a guide that cites nothing.

    3.5 characters per token against the densest real material in this database,
    which measured 3.98.
    """
    import builtins

    real = builtins.__import__

    def no_tiktoken(name, *args, **kwargs):
        if name == "tiktoken":
            raise ImportError("not here")
        return real(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", no_tiktoken)
    text = "The Nile flooded every year and left silt. " * 500
    _, guessed, _ = context_window.fits(text, room=32768)
    monkeypatch.undo()
    _, counted, _ = context_window.fits(text, room=32768)
    assert guessed >= counted, "the fallback under-counted, which is the wrong way"


# ------------------------------------------ a library tag, and a hosted switch
#
# The bake-off runs plain library tags with no Modelfile. Registered for the
# comparison and never linked, such a tag takes the env-var path and esperanto
# sends 8,192 for it — while the Ollama credential says 32,768. A guard that
# read the credential would wave a 20,000-token source through and Ollama would
# truncate it: ADR 023 again, with a different model name on it.


@pytest.fixture
def tags(monkeypatch):
    """Model rows the way `_model_rows` reads them, window included."""
    state: dict = {
        "credential": [
            {"id": "credential:x", "provider": "ollama", "config": {"num_ctx": 32768}},
        ],
        "model": [
            {"id": "model:gemma", "name": "gemma4:26b-a4b-it-qat", "provider": "ollama",
             "credential": None, "num_ctx": None},
            {"id": "model:qwen", "name": "qwen3.5:9b", "provider": "ollama",
             "credential": "credential:x", "num_ctx": 32768},
            {"id": "model:groq", "name": "openai/gpt-oss-20b", "provider": "groq",
             "credential": "credential:g", "num_ctx": None},
        ],
        "sql": [],
    }

    def rows(query: str):
        if "FROM credential" in query:
            return state["credential"]
        if "FROM model WHERE" in query:
            name = query.split('name = "')[1].split('"')[0]
            only_ollama = 'provider = "ollama"' in query
            return [
                m for m in state["model"]
                if m["name"] == name and (not only_ollama or m["provider"] == "ollama")
            ]
        if "FROM model:" in query:
            key = query.split("FROM ")[1].rstrip(";").strip()
            return [m for m in state["model"] if m["id"] == key]
        if "FROM transformation:" in query:
            return [{"model_id": "model:gemma"}]
        return []

    monkeypatch.setattr(context_window, "rows", rows)
    monkeypatch.setattr(context_window, "sql", lambda q: state["sql"].append(q) or [])
    monkeypatch.setattr(context_window.models, "LOCAL", True)
    return state


LONG = "The Nile flooded every year. " * 1500  # about ten thousand tokens


def test_a_tag_nobody_linked_gets_esperantos_default_not_the_credentials(tags):
    assert context_window.window() == 32768
    assert context_window.window("gemma4:26b-a4b-it-qat") == 8192
    assert context_window.fits(LONG, model="gemma4:26b-a4b-it-qat")[0] is False
    assert context_window.fits(LONG, model="qwen3.5:9b")[0] is True


def test_a_linked_tag_gets_the_credentials_window_by_name_or_by_id(tags):
    assert context_window.window("qwen3.5:9b") == 32768
    assert context_window.window("model:qwen") == 32768


def test_a_model_this_cannot_place_keeps_the_answer_it_always_had(tags):
    """A hosted row has no num_ctx to speak of, and an unknown name has nothing
    to read. Guessing 8,192 for either would refuse material that fits."""
    assert context_window.window("openai/gpt-oss-20b") == 32768
    assert context_window.window("nobody-registered-this") == 32768


def test_a_transformation_is_measured_on_the_model_it_runs_on(tags):
    runs_on = context_window.model_of("transformation:guide")
    assert runs_on == "model:gemma"
    assert context_window.window(runs_on) == 8192


def test_a_running_model_is_found_with_or_without_its_tag():
    running = {"llama3.1:latest": 32768, "gemma4:26b-a4b-it-qat": 16384}
    assert context_window.loaded_window("llama3.1", running) == 32768
    assert context_window.loaded_window("gemma4:26b-a4b-it-qat", running) == 16384
    assert context_window.loaded_window("qwen3.5:9b", running) == 0


def test_the_window_is_not_touched_while_the_provider_is_hosted(db, monkeypatch):
    """The known risk this closes: with a hosted provider the prompts name hosted
    models, and linking them to the Ollama credential breaks every generation."""
    monkeypatch.setattr(context_window.models, "LOCAL", False)
    with pytest.raises(SystemExit) as why:
        context_window.apply(32768)
    assert "not local" in str(why.value)
    assert db["credential"][0]["config"] is None
    assert db["model"][0]["credential"] is None


def test_only_ollama_rows_are_linked_and_a_comparison_can_add_its_tags(tags, monkeypatch):
    monkeypatch.setattr(
        context_window, "wanted_by_the_prompts", lambda: {"openai/gpt-oss-20b"}
    )
    done = context_window.apply(32768, also=["gemma4:26b-a4b-it-qat"])
    assert done["linked"] == ["gemma4:26b-a4b-it-qat"]
    assert not any("model:groq" in q for q in tags["sql"])
    assert "UPDATE model:gemma SET credential = credential:x;" in tags["sql"]
