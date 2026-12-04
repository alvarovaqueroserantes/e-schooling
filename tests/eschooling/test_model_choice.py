"""Which model each prompt uses, decided in one place.

The provider switch used to answer that by rewriting the `model:` header of every
tracked prompt file, so each switch left twelve modified files in the checkout and
one machine's configuration mixed into the source. The header is now only the
committed default, and a gitignored file says what this machine uses instead.

These tests hold the three things that make that safe: the precedence is the one
documented, a file that cannot be trusted is refused rather than skipped, and
nothing here writes to a prompt file. All of it on copies in `tmp_path`.
"""

import json

import model_choice
import pytest
import settings
from model_choice import FROM_DEFAULT, FROM_HEADER, FROM_PROMPT, Choice

HEADER = """---
name: "{name}"
title: "{name}"
description: "A prompt for the tests."
apply_default: false
model: "gpt-oss-eschooling:latest"
---

The body can talk about a model: of its own, and that is not a header.
"""

#: File stem to `name:` header. Different on purpose: entries are keyed by stem.
PROMPTS = {
    "levelled-quiz": "Levelled quiz",
    "narration": "Narration",
    "teaching-guide": "Teaching guide",
}

LOCAL = "gpt-oss-eschooling:latest"
HOSTED = "openai/gpt-oss-20b"


@pytest.fixture(autouse=True)
def no_override_in_the_environment(monkeypatch):
    """Whatever the machine running the tests has set, these start from nothing."""
    monkeypatch.delenv(model_choice.ENV_VAR, raising=False)


@pytest.fixture
def prompts(tmp_path):
    folder = tmp_path / "prompts"
    folder.mkdir()
    for stem, name in PROMPTS.items():
        (folder / f"{stem}.md").write_text(HEADER.format(name=name), encoding="utf-8")
    return folder


@pytest.fixture
def overrides(tmp_path):
    """Where the override file goes. Not created: each test writes its own."""
    return tmp_path / "model-overrides.local.json"


def write(path, content):
    path.write_text(json.dumps(content), encoding="utf-8")


# ------------------------------------------------------------------ precedence


def test_without_an_override_file_every_prompt_uses_its_header(prompts, overrides):
    assert model_choice.choices(prompts, overrides) == {
        stem: Choice(LOCAL, FROM_HEADER) for stem in PROMPTS
    }


def test_the_default_beats_every_header(prompts, overrides):
    write(overrides, {"default": HOSTED})
    assert model_choice.choices(prompts, overrides) == {
        stem: Choice(HOSTED, FROM_DEFAULT) for stem in PROMPTS
    }


def test_a_prompt_entry_beats_the_default_for_that_prompt_only(prompts, overrides):
    write(overrides, {"default": HOSTED, "prompts": {"teaching-guide": "openai/gpt-oss-120b"}})
    chosen = model_choice.choices(prompts, overrides)
    assert chosen["teaching-guide"] == Choice("openai/gpt-oss-120b", FROM_PROMPT)
    assert chosen["narration"] == Choice(HOSTED, FROM_DEFAULT)
    assert chosen["levelled-quiz"] == Choice(HOSTED, FROM_DEFAULT)


def test_a_prompt_entry_with_no_default_leaves_the_rest_on_their_headers(prompts, overrides):
    write(overrides, {"prompts": {"narration": "llama3.1:8b"}})
    chosen = model_choice.choices(prompts, overrides)
    assert chosen["narration"] == Choice("llama3.1:8b", FROM_PROMPT)
    assert chosen["teaching-guide"] == Choice(LOCAL, FROM_HEADER)


def test_the_default_also_covers_a_prompt_whose_header_names_no_model(prompts, overrides):
    narration = prompts / "narration.md"
    narration.write_text(
        HEADER.format(name="Narration").replace(f'model: "{LOCAL}"\n', ""), encoding="utf-8"
    )
    assert model_choice.choices(prompts, overrides)["narration"] == Choice(None, FROM_HEADER)

    write(overrides, {"default": HOSTED})
    assert model_choice.choices(prompts, overrides)["narration"] == Choice(HOSTED, FROM_DEFAULT)


def test_a_windows_checkout_reads_the_same(prompts, overrides):
    """With `core.autocrlf` git checks the prompts out with CRLF line endings."""
    quiz = prompts / "levelled-quiz.md"
    quiz.write_bytes(quiz.read_bytes().replace(b"\n", b"\r\n"))
    assert model_choice.choices(prompts, overrides)["levelled-quiz"] == Choice(LOCAL, FROM_HEADER)


# ---------------------------------------------------------- where the file is


def test_with_no_variable_the_file_sits_in_the_checkout():
    assert model_choice.overrides_path() == (
        settings.CODE_ROOT / "e-schooling" / "model-overrides.local.json"
    )


def test_an_empty_variable_counts_as_unset(monkeypatch):
    monkeypatch.setenv(model_choice.ENV_VAR, "   ")
    assert model_choice.overrides_path() == model_choice.CHECKOUT_FILE


def test_the_variable_moves_the_file(monkeypatch, prompts, overrides):
    write(overrides, {"default": HOSTED})
    monkeypatch.setenv(model_choice.ENV_VAR, str(overrides))
    assert model_choice.overrides_path() == overrides
    # No path given: the variable decides which file is read.
    assert {c.model for c in model_choice.choices(prompts).values()} == {HOSTED}


def test_the_checkout_file_is_ignored_by_git():
    """Otherwise this machine's choice is one `git add .` away from the source again."""
    gitignore = settings.CODE_ROOT / ".gitignore"
    if not gitignore.exists():
        pytest.skip("no checkout here, only an image")
    assert "e-schooling/model-overrides.local.json" in gitignore.read_text(
        encoding="utf-8"
    ).splitlines()


# ------------------------------------------------------- refused, not skipped


def test_malformed_json_is_refused_and_the_file_is_named(prompts, overrides):
    overrides.write_text('{"default": "openai/gpt-oss-20b",', encoding="utf-8")
    with pytest.raises(SystemExit) as why:
        model_choice.choices(prompts, overrides)
    assert str(overrides) in str(why.value)
    assert "not valid JSON" in str(why.value)


def test_a_prompt_that_does_not_exist_is_refused(prompts, overrides):
    """A misspelt stem would otherwise override nothing, and nothing would say so."""
    write(overrides, {"prompts": {"teaching-guid": "openai/gpt-oss-120b"}})
    with pytest.raises(SystemExit) as why:
        model_choice.choices(prompts, overrides)
    assert "teaching-guid" in str(why.value)
    # And it says what the names are, which is the whole fix.
    assert "levelled-quiz, narration, teaching-guide" in str(why.value)


def test_the_name_header_is_not_a_key(prompts, overrides):
    """`name:` keys the transformation rows; entries are keyed by file stem."""
    write(overrides, {"prompts": {"Teaching guide": "openai/gpt-oss-120b"}})
    with pytest.raises(SystemExit):
        model_choice.choices(prompts, overrides)


@pytest.mark.parametrize(
    "content",
    [
        [HOSTED],                                  # not an object
        {"default": 20},                           # not a string
        {"default": ""},                           # set to nothing
        {"default": None},                         # null is not "no default"
        {"prompts": ["teaching-guide"]},           # not an object
        {"prompts": {"teaching-guide": 120}},      # not a string
        {"prompts": {"teaching-guide": "  "}},     # set to nothing
        {"defualt": HOSTED},                       # a misspelt key
    ],
)
def test_the_wrong_shape_is_refused(prompts, overrides, content):
    write(overrides, content)
    with pytest.raises(SystemExit) as why:
        model_choice.choices(prompts, overrides)
    assert str(overrides) in str(why.value)


def test_a_byte_order_mark_is_not_a_malformed_file(prompts, overrides):
    """Windows PowerShell 5 writes one with `-Encoding UTF8`, and `json` alone refuses it."""
    overrides.write_bytes(b"\xef\xbb\xbf" + json.dumps({"default": HOSTED}).encode())
    assert {c.model for c in model_choice.choices(prompts, overrides).values()} == {HOSTED}


def test_a_file_that_is_not_utf8_is_refused_rather_than_misread(prompts, overrides):
    """`Set-Content` in Windows PowerShell 5 writes UTF-16 unless told otherwise."""
    overrides.write_bytes(json.dumps({"default": HOSTED}).encode("utf-16"))
    with pytest.raises(SystemExit) as why:
        model_choice.choices(prompts, overrides)
    assert str(overrides) in str(why.value)


# -------------------------------------------------------------------- writing


def test_setting_the_default_writes_just_that(prompts, overrides):
    model_choice.set_default(HOSTED, overrides, prompts)
    assert json.loads(overrides.read_text(encoding="utf-8")) == {"default": HOSTED}


def test_setting_it_twice_leaves_the_same_file(prompts, overrides):
    model_choice.set_default(HOSTED, overrides, prompts)
    first = overrides.read_bytes()
    model_choice.set_default(HOSTED, overrides, prompts)
    assert overrides.read_bytes() == first


def test_removing_the_default_removes_a_file_left_empty(prompts, overrides):
    model_choice.set_default(HOSTED, overrides, prompts)
    model_choice.set_default(None, overrides, prompts)
    assert not overrides.exists()
    # With no file left, removing it again is not an error.
    model_choice.set_default(None, overrides, prompts)
    assert not overrides.exists()


def test_removing_the_default_keeps_the_prompt_entries(prompts, overrides):
    """Somebody wrote those by hand; a provider switch has no business deleting them."""
    write(overrides, {"default": HOSTED, "prompts": {"narration": "llama3.1:8b"}})
    model_choice.set_default(None, overrides, prompts)
    assert json.loads(overrides.read_text(encoding="utf-8")) == {
        "prompts": {"narration": "llama3.1:8b"}
    }


def test_a_malformed_file_is_reported_rather_than_replaced(prompts, overrides):
    overrides.write_text("{not json", encoding="utf-8")
    with pytest.raises(SystemExit):
        model_choice.set_default(HOSTED, overrides, prompts)
    assert overrides.read_text(encoding="utf-8") == "{not json"


def test_nothing_here_writes_to_a_prompt_file(prompts, overrides):
    """The reason this module exists.

    Bytes and modification time both: rewriting a file with the same bytes is
    still a write, and a tool that writes tracked files is one bad pattern away
    from dirtying all of them.
    """
    def snapshot():
        return {p.name: (p.read_bytes(), p.stat().st_mtime_ns) for p in prompts.iterdir()}

    before = snapshot()
    model_choice.choices(prompts, overrides)
    model_choice.set_default(HOSTED, overrides, prompts)
    model_choice.choices(prompts, overrides)
    model_choice.set_default(None, overrides, prompts)
    model_choice.choices(prompts, overrides)
    assert snapshot() == before


# ------------------------------------ the consumers ask here, not the headers


def test_the_installer_writes_the_model_this_machine_chose(monkeypatch, prompts, overrides):
    """What makes an override real: the `model_id` the transformation gets."""
    import transformations

    write(overrides, {"default": HOSTED, "prompts": {"narration": "llama3.1:8b"}})
    monkeypatch.setenv(model_choice.ENV_VAR, str(overrides))
    monkeypatch.setattr(transformations, "PROMPTS", prompts)
    registered = [
        {"id": "model:hosted", "name": HOSTED},
        {"id": "model:small", "name": "llama3.1:8b"},
        {"id": "model:local", "name": LOCAL},
    ]
    sent = []
    monkeypatch.setattr(
        transformations.onclient, "get",
        lambda path: registered if path == "/api/models" else [],
    )
    monkeypatch.setattr(
        transformations.onclient, "post", lambda path, payload: sent.append(payload)
    )

    transformations.sync()

    assert {p["name"]: p["model_id"] for p in sent} == {
        "Levelled quiz": "model:hosted",
        "Narration": "model:small",
        "Teaching guide": "model:hosted",
    }
    # The header's own key never reaches the API.
    assert not any("model" in p for p in sent)


def test_a_chosen_model_that_is_not_registered_is_skipped_and_says_where_it_came_from(
    monkeypatch, prompts, overrides, capsys
):
    import transformations

    write(overrides, {"default": HOSTED})
    monkeypatch.setenv(model_choice.ENV_VAR, str(overrides))
    monkeypatch.setattr(transformations, "PROMPTS", prompts)
    monkeypatch.setattr(
        transformations.onclient, "get",
        lambda path: [{"id": "model:local", "name": LOCAL}] if path == "/api/models" else [],
    )
    sent = []
    monkeypatch.setattr(
        transformations.onclient, "post", lambda path, payload: sent.append(payload)
    )

    transformations.sync()

    assert sent == []
    out = capsys.readouterr().out
    assert out.count("SKIPPED") == len(PROMPTS)
    assert FROM_DEFAULT in out


def test_the_context_window_tool_asks_about_the_models_really_in_use(
    monkeypatch, prompts, overrides
):
    import context_window

    write(overrides, {"prompts": {"narration": "llama3.1:8b"}})
    monkeypatch.setenv(model_choice.ENV_VAR, str(overrides))
    monkeypatch.setattr(model_choice, "PROMPTS", prompts)
    assert context_window.wanted_by_the_prompts() == {LOCAL, "llama3.1:8b"}


# ------------------------------------------------------------------ parameters


GEMMA = "gemma4:26b-a4b-it-qat"


def test_parameters_come_from_the_file_and_a_prompt_entry_adds_its_own_on_top(prompts, overrides):
    write(overrides, {
        "default": GEMMA,
        "params": {"reasoning": "off", "max_tokens": 8192},
        "prompts": {"levelled-quiz": {"params": {"reasoning": "on", "max_tokens": 16384}}},
    })
    chosen = model_choice.choices(prompts, overrides)
    # An entry with only parameters keeps the default's model, and says so.
    assert chosen["levelled-quiz"] == Choice(GEMMA, FROM_DEFAULT, {"reasoning": "on", "max_tokens": 16384})
    assert chosen["narration"] == Choice(GEMMA, FROM_DEFAULT, {"reasoning": "off", "max_tokens": 8192})


def test_an_entry_can_name_a_model_and_its_parameters_together(prompts, overrides):
    write(overrides, {"prompts": {"narration": {"model": "qwen3.5:9b", "params": {"temperature": 0.7}}}})
    chosen = model_choice.choices(prompts, overrides)
    assert chosen["narration"] == Choice("qwen3.5:9b", FROM_PROMPT, {"temperature": 0.7})
    # With no default, the rest stay on their headers and get no parameters.
    assert chosen["teaching-guide"] == Choice(LOCAL, FROM_HEADER, {})


def test_the_file_parameters_also_apply_to_a_model_from_a_header(prompts, overrides):
    write(overrides, {"params": {"reasoning": "off"}})
    assert model_choice.choices(prompts, overrides)["teaching-guide"] == Choice(
        LOCAL, FROM_HEADER, {"reasoning": "off"}
    )


def test_the_plain_file_of_before_reads_exactly_as_it_did(prompts, overrides):
    """Backward compatible: no parameters, no tier, the same choices."""
    write(overrides, {"default": HOSTED, "prompts": {"narration": "llama3.1:8b"}})
    loaded = model_choice.load(overrides, known=list(PROMPTS))
    assert loaded == model_choice.Overrides(HOSTED, {"narration": "llama3.1:8b"})
    assert all(c.params == {} for c in model_choice.choices(prompts, overrides).values())


@pytest.mark.parametrize(
    "params",
    [
        {"max_tokens": 0},
        {"max_tokens": 1.5},
        {"max_tokens": "8192"},
        {"max_tokens": True},
        {"max_tokens": None},
        {"temperature": -0.1},
        {"temperature": 2.5},
        {"temperature": True},
        {"reasoning": "a bit"},
        {"reasoning": True},
        {"reasoning": None},
        {"top_p": 0.9},
        ["reasoning", "off"],
    ],
)
def test_parameters_that_would_not_reach_the_api_are_refused(prompts, overrides, params):
    write(overrides, {"default": GEMMA, "params": params})
    with pytest.raises(SystemExit) as why:
        model_choice.choices(prompts, overrides)
    assert str(overrides) in str(why.value)
    write(overrides, {"prompts": {"narration": {"params": params}}})
    with pytest.raises(SystemExit):
        model_choice.choices(prompts, overrides)


@pytest.mark.parametrize(
    "entry",
    [{}, {"model": GEMMA, "reasoning": "on"}, {"model": ""}, {"params": {"max_tokens": 1}, "note": "x"}],
)
def test_an_entry_object_says_a_model_parameters_or_both_and_nothing_else(prompts, overrides, entry):
    write(overrides, {"prompts": {"narration": entry}})
    with pytest.raises(SystemExit) as why:
        model_choice.choices(prompts, overrides)
    assert "narration" in str(why.value)


def test_parameters_are_described_in_a_fixed_order():
    assert model_choice.describe({"max_tokens": 16384, "reasoning": "on"}) == "reasoning on, max_tokens 16384"
    assert model_choice.describe({}) == "product defaults"


# ------------------------------------------------------------ writing a tier


def test_writing_a_tier_makes_the_preset_this_machines_file_as_it_is(overrides):
    preset = model_choice.preset_path("free")
    model_choice.write_tier(preset, overrides)
    assert json.loads(overrides.read_text(encoding="utf-8")) == json.loads(preset.read_text(encoding="utf-8"))
    assert model_choice.load(overrides, known=model_choice.stems()).tier.name == "free"


def test_writing_a_tier_over_a_malformed_file_reports_it_rather_than_replacing_it(overrides):
    overrides.write_text("{not json", encoding="utf-8")
    with pytest.raises(SystemExit):
        model_choice.write_tier(model_choice.preset_path("free"), overrides)
    assert overrides.read_text(encoding="utf-8") == "{not json"


def test_a_plain_file_is_not_written_as_a_tier(tmp_path, overrides):
    plain = tmp_path / "plain.json"
    write(plain, {"default": GEMMA})
    with pytest.raises(SystemExit):
        model_choice.write_tier(plain, overrides)
    assert not overrides.exists()


def test_setting_a_default_outside_a_tier_leaves_the_tier_behind(overrides):
    """The tier's entries and parameters were tuned for its model, not for this one."""
    model_choice.write_tier(model_choice.preset_path("free"), overrides)
    model_choice.set_default(HOSTED, overrides)
    assert json.loads(overrides.read_text(encoding="utf-8")) == {"default": HOSTED}


def test_setting_a_default_keeps_hand_written_parameters_and_entries(prompts, overrides):
    write(overrides, {"params": {"max_tokens": 4096}, "prompts": {"narration": {"model": "llama3.1:8b"}}})
    model_choice.set_default(HOSTED, overrides, prompts)
    assert json.loads(overrides.read_text(encoding="utf-8")) == {
        "default": HOSTED, "params": {"max_tokens": 4096}, "prompts": {"narration": {"model": "llama3.1:8b"}},
    }


def test_writing_a_tier_never_writes_a_prompt_file(prompts, overrides):
    before = {p.name: (p.read_bytes(), p.stat().st_mtime_ns) for p in model_choice.PROMPTS.glob("*.md")}
    model_choice.write_tier(model_choice.preset_path("free"), overrides)
    model_choice.choices(path=overrides)
    after = {p.name: (p.read_bytes(), p.stat().st_mtime_ns) for p in model_choice.PROMPTS.glob("*.md")}
    assert after == before


# ------------------------------------------------ from a name back to a stem


def test_a_transformation_name_leads_back_to_its_prompt_file(prompts):
    assert model_choice.stem_for_name("Levelled quiz", prompts) == "levelled-quiz"
    assert model_choice.stem_for_name("Somebody else's transformation", prompts) is None
    assert model_choice.names(prompts) == PROMPTS
