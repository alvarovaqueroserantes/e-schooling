"""Switching tier or provider, and being able to go back.

What makes trying a tier safe is not that the switch works: it is that **going
back is one command**, `--tier free`. A change that is undone in a dozen manual
steps does not get undone, because the moment to undo it is exactly when
something is going wrong and nobody has the head for a dozen steps.

The inherited API, its database and Ollama are one object here, `Stack`, made
of dicts: every request the switch makes lands on it and changes it the way the
real endpoints would. That is enough to test the whole of `--tier free` on a
fresh database (what LIVE starts as) and on an existing one, the refusals that
must leave everything as it was, and what the P3 switch still does.
"""

import json
import re
import shutil
from pathlib import Path
from types import SimpleNamespace

import context_window
import model_choice
import provider
import pytest

GEMMA = "gemma4:26b-a4b-it-qat"
BGE = "bge-m3:latest"
HOSTED_MODEL = "openai/gpt-oss-20b"
OLLAMA_HERE = "http://host.docker.internal:11434"
SECRET = "fw-secret-123"


class Stack:
    """The API, the database and Ollama, as dicts that change like the real ones."""

    def __init__(self) -> None:
        self.credentials: list[dict] = []
        self.models: list[dict] = []
        self.defaults: dict = {"default_chat_model": None, "default_embedding_model": None}
        self.transformations: list[dict] = []
        #: Where Ollama answers from here, and with which tags.
        self.ollama: dict[str, set[str]] = {OLLAMA_HERE: {GEMMA, BGE}}
        #: What the api container sees through a credential, when it differs.
        self.api_sees: dict[str, set[str]] | None = None
        #: Every write, in order, and the bodies of the API ones.
        self.changes: list[tuple[str, str]] = []
        self.bodies: list[dict] = []
        self.synced: list[dict] = []
        self.env: list[str] = []
        self._count = 0

    def _new(self, table: str) -> str:
        self._count += 1
        return f"{table}:n{self._count}"

    def credential(self, identifier: str) -> dict:
        return next(c for c in self.credentials if c["id"] == identifier)

    # ---- onclient

    def get(self, path, timeout=None):
        if path.startswith("/api/credentials?provider="):
            wanted = path.split("=", 1)[1]
            return [dict(c) for c in self.credentials if c["provider"] == wanted]
        if path == "/api/models":
            return [dict(m) for m in self.models]
        if path == "/api/models/defaults":
            return dict(self.defaults)
        if path == "/api/transformations":
            return list(self.transformations)
        raise AssertionError(f"unexpected GET {path}")

    def post(self, path, body, timeout=None):
        self.changes.append(("POST", path))
        self.bodies.append(body)
        if path == "/api/credentials":
            row = {"id": self._new("credential"), "has_api_key": bool(body.get("api_key")),
                   **{k: v for k, v in body.items() if k != "api_key"}}
            self.credentials.append(row)
            return dict(row)
        found = re.fullmatch(r"/api/credentials/(credential:\w+)/(discover|register-models)", path)
        assert found, f"unexpected POST {path}"
        credential = self.credential(found.group(1))
        if found.group(2) == "discover":
            seen = (self.api_sees if self.api_sees is not None else self.ollama)
            names = seen.get(credential.get("base_url") or "", set())
            return {"discovered": [{"name": n, "provider": "ollama"} for n in sorted(names)]}
        created = existing = 0
        for model in body["models"]:
            if any(m["name"].lower() == model["name"].lower() and m["type"] == model["model_type"]
                   and m["provider"] == model["provider"] for m in self.models):
                existing += 1
                continue
            self.models.append({"id": self._new("model"), "name": model["name"],
                                "provider": model["provider"], "type": model["model_type"],
                                "credential": credential["id"]})
            created += 1
        return {"created": created, "existing": existing}

    def put(self, path, body, timeout=None):
        self.changes.append(("PUT", path))
        self.bodies.append(body)
        if path == "/api/models/defaults":
            self.defaults.update(body)
            return dict(self.defaults)
        found = re.fullmatch(r"/api/credentials/(credential:\w+)", path)
        assert found, f"unexpected PUT {path}"
        self.credential(found.group(1)).update(body)
        return dict(self.credential(found.group(1)))

    # ---- migrate.rows and migrate.sql, the queries the tools really send

    def rows(self, query):
        if query == "SELECT name, provider FROM credential;":
            return [{"name": c["name"], "provider": c["provider"]} for c in self.credentials]
        if query in ("SELECT id, name FROM model;", "SELECT name FROM model;"):
            return [{"id": m["id"], "name": m["name"]} for m in self.models]
        found = re.fullmatch(r'SELECT id, credential FROM model WHERE name = "(.+)" AND provider = "(.+)";', query)
        assert found, f"unexpected query {query}"
        return [{"id": m["id"], "credential": m.get("credential")} for m in self.models
                if m["name"] == found.group(1) and m["provider"] == found.group(2)]

    def sql(self, query):
        self.changes.append(("SQL", query))
        found = re.fullmatch(r"UPDATE (credential:\w+) SET config = \{ num_ctx: (\d+) \};", query)
        if found:
            self.credential(found.group(1))["num_ctx"] = int(found.group(2))
            return []
        found = re.fullmatch(r"UPDATE (model:\w+) SET credential = (credential:\w+);", query)
        assert found, f"unexpected statement {query}"
        next(m for m in self.models if m["id"] == found.group(1))["credential"] = found.group(2)
        return []

    # ---- Ollama, as seen from the container running the tool

    def tags(self, base_url, timeout=5):
        return set(self.ollama[base_url]) if base_url in self.ollama else None


@pytest.fixture
def stack(tmp_path, monkeypatch):
    """A switch against `Stack`, with the override file in `tmp_path`.

    The reinstall notes the model and parameters it would have seen, because
    seeing the new choice is its whole job; the `.env` write notes its value.
    """
    s = Stack()
    s.overrides = tmp_path / "model-overrides.local.json"
    monkeypatch.setenv(model_choice.ENV_VAR, str(s.overrides))
    monkeypatch.setattr(provider.onclient, "get", s.get)
    monkeypatch.setattr(provider.onclient, "post", s.post)
    monkeypatch.setattr(provider.onclient, "put", s.put)
    monkeypatch.setattr(provider, "rows", s.rows)
    monkeypatch.setattr(context_window, "rows", s.rows)
    monkeypatch.setattr(context_window, "sql", s.sql)
    monkeypatch.setattr(context_window, "ollama_tags", s.tags)
    monkeypatch.setattr(provider.settings, "OLLAMA", OLLAMA_HERE)

    def sync(*args, **kwargs):
        s.synced.append({stem: (c.model, dict(c.params)) for stem, c in model_choice.choices().items()})
        return 0

    monkeypatch.setattr(provider.transformations, "sync", sync)
    monkeypatch.setattr(provider, "write_env", lambda value, path=None: s.env.append(value))
    return s


def nothing_changed(s: Stack, file_absent: bool = True) -> None:
    assert s.changes == [], "the database or the API was written"
    assert s.synced == [] and s.env == []
    if file_absent:
        assert not s.overrides.exists()


def preset(name: str) -> dict:
    return json.loads(model_choice.preset_path(name).read_text(encoding="utf-8"))


def snapshot(folder: Path) -> dict:
    """Bytes and modification time of every prompt file: a rewrite with the same
    bytes is still a write."""
    return {p.name: (p.read_bytes(), p.stat().st_mtime_ns) for p in sorted(folder.glob("*.md"))}


# -------------------------------------------------------------- --tier free


def test_the_free_tier_sets_up_a_fresh_database_end_to_end(stack, capsys):
    """What LIVE starts as: no credential, no model, no default embedding model."""
    assert provider.main(["--tier", "free"]) == 0

    [credential] = stack.credentials
    assert credential["provider"] == "ollama"
    assert credential["base_url"] == OLLAMA_HERE
    assert credential["num_ctx"] == 32768
    assert stack.changes[0] == ("POST", "/api/credentials")

    assert sorted((m["name"], m["type"], m["credential"]) for m in stack.models) == [
        (BGE, "embedding", credential["id"]), (GEMMA, "language", credential["id"]),
    ]
    embedding = next(m for m in stack.models if m["type"] == "embedding")
    assert stack.defaults["default_embedding_model"] == embedding["id"]

    assert json.loads(stack.overrides.read_text(encoding="utf-8")) == preset("free")
    assert len(stack.synced) == 1
    assert stack.synced[0]["levelled-quiz"] == (GEMMA, {"max_tokens": 16384, "reasoning": "on"})
    assert stack.synced[0]["timeline"] == (GEMMA, {"max_tokens": 8192, "reasoning": "off"})
    assert stack.env == ["local"]

    out = capsys.readouterr().out
    assert "tier                    = free (local; evidence: e-schooling/24-model-bakeoff-2026-09.md)" in out
    assert f"  {'levelled-quiz':22}= reasoning on, max_tokens 16384" in out
    assert "provider.py --tier free" in out


def test_another_providers_credential_is_never_repointed_at_ollama(stack, monkeypatch):
    """The list decides which credential gets its address rewritten. If the API
    ever stopped honouring `?provider=`, a Groq row listed first must still be
    left alone."""
    stack.credentials.append({"id": "credential:groq1", "name": "eSchooling (groq)",
                              "provider": "groq", "base_url": None, "has_api_key": True})
    real_get = stack.get

    def unfiltered(path, timeout=None):
        if path.startswith("/api/credentials?provider="):
            return [dict(c) for c in stack.credentials]
        return real_get(path, timeout)

    monkeypatch.setattr(provider.onclient, "get", unfiltered)
    provider.main(["--tier", "free"])

    assert not any(path == "/api/credentials/credential:groq1" for _, path in stack.changes)
    assert stack.credential("credential:groq1")["base_url"] is None
    assert ("POST", "/api/credentials") in stack.changes


def test_running_the_free_tier_again_changes_nothing_that_is_already_right(stack):
    """Idempotent: whoever is not sure they ran it runs it again."""
    provider.main(["--tier", "free"])
    written = stack.overrides.read_bytes()
    stack.changes.clear()

    provider.main(["--tier", "free"])

    assert ("POST", "/api/credentials") not in stack.changes
    assert ("PUT", "/api/models/defaults") not in stack.changes
    assert not any(kind == "PUT" and path.startswith("/api/credentials/") for kind, path in stack.changes)
    assert len(stack.credentials) == 1 and len(stack.models) == 2
    assert stack.overrides.read_bytes() == written


def test_an_existing_localhost_credential_is_pointed_where_ollama_answers(stack, capsys):
    """The trap of 14 September: `localhost` inside a container is the container."""
    stack.credentials.append({"id": "credential:old", "name": "Default (Migrated from env)",
                              "provider": "ollama", "base_url": "http://localhost:11434"})
    stack.models += [
        {"id": "model:gemma", "name": GEMMA, "provider": "ollama", "type": "language", "credential": None},
        {"id": "model:bge", "name": BGE, "provider": "ollama", "type": "embedding", "credential": None},
    ]
    stack.defaults["default_embedding_model"] = "model:bge"

    assert provider.main(["--tier", "free"]) == 0

    assert [c["base_url"] for c in stack.credentials] == [OLLAMA_HERE]
    # The rows that were there are linked, not registered a second time.
    assert len(stack.models) == 2
    assert {m["credential"] for m in stack.models} == {"credential:old"}
    assert stack.credential("credential:old")["num_ctx"] == 32768
    # An embedding default that is already the tier's is left alone.
    assert ("PUT", "/api/models/defaults") not in stack.changes
    out = capsys.readouterr().out
    assert "before: base_url http://localhost:11434" in out
    assert f"after:  base_url {OLLAMA_HERE}" in out
    assert "restart the api service" in out


def test_a_credential_that_answers_is_not_touched(stack):
    stack.credentials.append({"id": "credential:ok", "name": "eSchooling (ollama)",
                              "provider": "ollama", "base_url": OLLAMA_HERE})
    provider.main(["--tier", "free"])
    assert not any(path.startswith("/api/credentials/credential:ok") and kind == "PUT"
                   for kind, path in stack.changes)


def test_a_different_embedding_default_is_refused_and_nothing_changes(stack):
    """Changing it would make every vector in the index unfindable until a reindex."""
    stack.models.append({"id": "model:nomic", "name": "nomic-embed-text:latest",
                         "provider": "ollama", "type": "embedding", "credential": None})
    stack.defaults["default_embedding_model"] = "model:nomic"
    with pytest.raises(SystemExit) as why:
        provider.main(["--tier", "free"])
    assert "nomic-embed-text:latest" in str(why.value)
    assert "reindex" in str(why.value)
    nothing_changed(stack)


def test_with_ollama_answering_nowhere_it_stops_before_changing_anything(stack):
    stack.ollama = {}
    with pytest.raises(SystemExit) as why:
        provider.main(["--tier", "free"])
    assert "Ollama does not answer" in str(why.value)
    assert "host.docker.internal" in str(why.value)
    nothing_changed(stack)


def test_a_model_that_is_not_pulled_is_named_with_its_pull_command(stack):
    stack.ollama = {OLLAMA_HERE: {BGE}}
    with pytest.raises(SystemExit) as why:
        provider.main(["--tier", "free"])
    assert f"ollama pull {GEMMA}" in str(why.value)
    nothing_changed(stack)


def test_when_the_api_cannot_see_ollama_no_model_or_override_is_written(stack):
    """This container reaches Ollama and the api container does not."""
    stack.api_sees = {}
    with pytest.raises(SystemExit) as why:
        provider.main(["--tier", "free"])
    assert "api container" in str(why.value)
    assert stack.models == []
    assert not stack.overrides.exists() and stack.synced == [] and stack.env == []


def test_an_override_file_nobody_can_read_stops_the_switch_before_anything_changes(stack):
    stack.overrides.write_text("{not json", encoding="utf-8")
    with pytest.raises(SystemExit):
        provider.main(["--tier", "free"])
    nothing_changed(stack, file_absent=False)
    assert stack.overrides.read_text(encoding="utf-8") == "{not json"


def test_to_local_is_the_free_tier(stack):
    assert provider.main(["--to", "local"]) == 0
    assert json.loads(stack.overrides.read_text(encoding="utf-8")) == preset("free")
    assert stack.env == ["local"]


def test_tier_and_to_together_are_refused(stack):
    with pytest.raises(SystemExit):
        provider.main(["--tier", "free", "--to", "local"])
    nothing_changed(stack)


# ------------------------------------------------------------ hosted tiers


def filled_medium(tmp_path: Path) -> Path:
    """The medium preset with its placeholders filled in, as the owner would."""
    data = preset("medium")
    data["default"] = "accounts/example/models/glm-flash"
    data["credential"]["base_url"] = "https://inference.example/v1"
    copy = tmp_path / "medium.local.json"
    copy.write_text(json.dumps(data), encoding="utf-8")
    return copy


def test_a_committed_hosted_preset_with_placeholders_is_refused(stack, monkeypatch):
    monkeypatch.setenv("FIREWORKS_API_KEY", SECRET)
    with pytest.raises(SystemExit) as why:
        provider.main(["--tier", "medium", "--confirm-hosted"])
    assert "fill in the Fireworks model id" in str(why.value)
    nothing_changed(stack)


def test_without_the_key_a_hosted_tier_changes_nothing(stack, tmp_path, monkeypatch, capsys):
    monkeypatch.delenv("FIREWORKS_API_KEY", raising=False)
    with pytest.raises(SystemExit) as why:
        provider.main(["--tier", str(filled_medium(tmp_path)), "--confirm-hosted"])
    assert "FIREWORKS_API_KEY is missing" in str(why.value)
    nothing_changed(stack)
    # What would leave is shown all the same: it is worth reading before getting a key.
    assert "sends this out of the machine" in capsys.readouterr().out


def test_without_confirming_a_hosted_tier_says_what_leaves_and_changes_nothing(
    stack, tmp_path, monkeypatch, capsys
):
    monkeypatch.setenv("FIREWORKS_API_KEY", SECRET)
    with pytest.raises(SystemExit) as why:
        provider.main(["--tier", str(filled_medium(tmp_path))])
    assert "--confirm-hosted" in str(why.value)
    nothing_changed(stack)
    out = capsys.readouterr().out
    for sentence in preset("medium")["data_leaves_the_machine"]:
        assert sentence in out
    assert SECRET not in out


def test_a_confirmed_hosted_tier_sets_itself_up_and_never_prints_the_key(
    stack, tmp_path, monkeypatch, capsys
):
    monkeypatch.setenv("FIREWORKS_API_KEY", SECRET)
    assert provider.main(["--tier", str(filled_medium(tmp_path)), "--confirm-hosted"]) == 0

    [credential] = stack.credentials
    assert credential["provider"] == "openai_compatible"
    assert credential["name"] == "eSchooling (medium tier)"
    assert credential["base_url"] == "https://inference.example/v1"
    assert credential["has_api_key"] and stack.bodies[0]["api_key"] == SECRET
    assert [(m["name"], m["type"], m["credential"]) for m in stack.models] == [
        ("accounts/example/models/glm-flash", "language", credential["id"]),
    ]
    # Nothing of Ollama's is touched by a hosted tier.
    assert not any(kind == "SQL" and "num_ctx" in query for kind, query in stack.changes)

    assert json.loads(stack.overrides.read_text(encoding="utf-8"))["tier"] == "medium"
    assert stack.synced[0]["debate"] == ("accounts/example/models/glm-flash",
                                         {"max_tokens": 8192, "reasoning": "low"})
    assert stack.env == ["hosted"]
    assert SECRET not in capsys.readouterr().out


def test_going_to_a_hosted_tier_and_back_is_one_command_and_no_prompt_file_is_written(
    stack, tmp_path, monkeypatch
):
    """The property the override file exists for, now with tiers.

    Run on copies of the real prompts, and the real folder is checked as well,
    read-only, in case anything reached past the copies.
    """
    real = model_choice.PROMPTS
    copies = tmp_path / "copies"
    shutil.copytree(real, copies)
    monkeypatch.setattr(model_choice, "PROMPTS", copies)
    before, real_before = snapshot(copies), snapshot(real)
    monkeypatch.setenv("FIREWORKS_API_KEY", SECRET)

    provider.main(["--tier", str(filled_medium(tmp_path)), "--confirm-hosted"])
    assert snapshot(copies) == before
    provider.main(["--tier", "free"])

    assert snapshot(copies) == before
    assert snapshot(real) == real_before
    assert json.loads(stack.overrides.read_text(encoding="utf-8")) == preset("free")
    assert stack.env == ["hosted", "local"]
    assert {model for model, _ in stack.synced[-1].values()} == {GEMMA}


# ----------------------------------------------------- the P3 switch (--to)


@pytest.fixture
def legacy(stack, monkeypatch):
    monkeypatch.setattr(
        provider, "credential_for",
        lambda name, spec: stack.changes.append(("credential", name)) or "credential:groq",
    )
    monkeypatch.setattr(provider, "model_for",
                        lambda *args: stack.changes.append(("model row", args[0])))
    return stack


def test_the_p3_switch_asks_for_confirmation_and_changes_nothing_without_it(legacy, capsys):
    with pytest.raises(SystemExit) as why:
        provider.main(["--to", "hosted"])
    assert "--confirm-hosted" in str(why.value)
    nothing_changed(legacy)
    assert "to groq" in capsys.readouterr().out


def test_the_p3_switch_writes_its_model_as_this_machines_default_and_leaves_the_tier(legacy):
    model_choice.write_tier(model_choice.preset_path("free"), legacy.overrides)
    assert provider.main(["--to", "hosted", "--confirm-hosted"]) == 0
    assert json.loads(legacy.overrides.read_text(encoding="utf-8")) == {"default": HOSTED_MODEL}
    assert legacy.changes == [("credential", "groq"), ("model row", HOSTED_MODEL)]
    # The reinstall sees the hosted model everywhere, and none of the free tier's parameters.
    assert all(value == (HOSTED_MODEL, {}) for value in legacy.synced[0].values())
    assert legacy.env == ["hosted"]


def test_repeating_the_p3_switch_changes_nothing(legacy):
    provider.main(["--to", "hosted", "--confirm-hosted"])
    first = legacy.overrides.read_bytes()
    provider.main(["--to", "hosted", "--confirm-hosted"])
    assert legacy.overrides.read_bytes() == first


# --------------------------------------------------------------------- --show

HEADER = '''---
name: "Teaching guide"
title: "Teaching guide"
description: "A guide."
apply_default: false
model: "gemma4:26b-a4b-it-qat"
---

The body of the prompt, which talks about any model: at all and is none of this code's business.
'''


@pytest.fixture
def installed(tmp_path, monkeypatch):
    """Three prompt files, and what `--show` reads from the database and the API
    in a hosted install."""
    prompts = tmp_path / "prompts"
    prompts.mkdir()
    for name in ("teaching-guide.md", "levelled-quiz.md", "narration.md"):
        (prompts / name).write_text(HEADER, encoding="utf-8")
    overrides = tmp_path / "model-overrides.local.json"
    monkeypatch.setenv(model_choice.ENV_VAR, str(overrides))
    monkeypatch.setattr(model_choice, "PROMPTS", prompts)

    def rows(query: str):
        if "FROM credential" in query:
            return [
                {"name": "eSchooling (groq)", "provider": "groq"},
                {"name": "Default (Migrated from env)", "provider": "ollama"},
            ]
        return [{"id": "model:hosted", "name": HOSTED_MODEL}]

    monkeypatch.setattr(provider, "rows", rows)
    monkeypatch.setattr(
        provider.onclient, "get",
        lambda path: [{"name": "Teaching guide", "model_id": "model:hosted"}],
    )
    monkeypatch.setenv("ESCHOOLING_LLM_PROVIDER", "hosted")
    return SimpleNamespace(prompts=prompts, overrides=overrides)


def test_show_says_which_tier_which_model_and_where_it_comes_from(installed, capsys):
    installed.overrides.write_text(json.dumps({"default": HOSTED_MODEL}), encoding="utf-8")
    provider.show()
    out = capsys.readouterr().out.splitlines()
    assert out == [
        "ESCHOOLING_LLM_PROVIDER = hosted",
        "tier                    = none: a hand-written override file",
        f"prompts                 = 3, asking for {HOSTED_MODEL}",
        "models from             = override file default: 3",
        f"override file           = {installed.overrides}",
        "credential              = eSchooling (groq) (groq)",
        "credential              = Default (Migrated from env) (ollama)",
        f"transformations         = 1 installed, using {HOSTED_MODEL}",
    ]


def test_show_without_an_override_file_says_the_headers_and_the_defaults_apply(installed, capsys):
    provider.show()
    out = capsys.readouterr().out
    assert "tier                    = none: the prompt headers' models" in out
    assert f"{installed.overrides} (absent)" in out
    assert "parameters              =" not in out


def test_show_names_the_tier_and_the_parameters_of_every_prompt(installed, capsys):
    installed.overrides.write_text(json.dumps({
        "tier": "free", "description": "Local.", "provider": "local",
        "credential": {"provider": "ollama"}, "embedding": BGE,
        "evidence": "e-schooling/24-model-bakeoff-2026-09.md", "default": GEMMA,
        "params": {"reasoning": "off", "max_tokens": 8192},
        "prompts": {"levelled-quiz": {"params": {"reasoning": "on", "max_tokens": 16384}}},
    }), encoding="utf-8")
    provider.show()
    out = capsys.readouterr().out
    assert "tier                    = free (local; evidence: e-schooling/24-model-bakeoff-2026-09.md)" in out
    assert "parameters              = per prompt:" in out
    assert f"  {'levelled-quiz':22}= reasoning on, max_tokens 16384" in out
    assert f"  {'narration':22}= reasoning off, max_tokens 8192" in out
    assert "WARNING" not in out


def test_show_warns_loudly_when_the_prompts_disagree(installed, capsys):
    """Some prompts on one model and some on another: the material would come
    from two models and nothing downstream would show it."""
    installed.overrides.write_text(
        json.dumps({"prompts": {"narration": HOSTED_MODEL}}), encoding="utf-8"
    )
    provider.show()
    out = capsys.readouterr().out
    assert "WARNING: the prompts do not all ask for the same model" in out
    assert f"narration             = {HOSTED_MODEL} ({model_choice.FROM_PROMPT})" in out
    assert "models from             = override file prompt entry: 1, prompt header: 2" in out


# --------------------------------------------------------------------- .env


def test_it_sets_the_variable_that_gets_forgotten(tmp_path):
    """Step five, the one nobody remembers.

    With the prompts pointing at a hosted provider and this variable at “local”,
    `gpu.make_sure()` and `context_window.fits()` would run against a machine
    with no Ollama. That is why the tool does it, and not a note in a document.
    """
    env = tmp_path / ".env"
    env.write_text("SURREAL_USER=root\nOPEN_NOTEBOOK_PASSWORD=x\n", encoding="utf-8")
    provider.write_env("hosted", env)
    assert "ESCHOOLING_LLM_PROVIDER=hosted" in env.read_text(encoding="utf-8")


def test_it_replaces_the_variable_instead_of_stacking_it(tmp_path):
    """Two lines with the same variable are one variable and one disagreement."""
    env = tmp_path / ".env"
    env.write_text("ESCHOOLING_LLM_PROVIDER=hosted\nSURREAL_USER=root\n", encoding="utf-8")
    provider.write_env("local", env)
    text = env.read_text(encoding="utf-8")
    assert text.count("ESCHOOLING_LLM_PROVIDER=") == 1
    assert "ESCHOOLING_LLM_PROVIDER=local" in text


def test_the_file_ends_in_a_newline(tmp_path):
    """The failure that took three attempts on a Windows machine.

    Without a final newline, the next thing somebody appends gets welded onto
    this line — PowerShell's `Add-Content` pastes the text as it is — and the
    resulting variable **stops existing** without anything saying so. What you
    see is a tool complaining that something you have just set is missing, which
    looks nothing like the cause.

    It also checks that it does not leave two, because a file that gains a blank
    line every time it runs ends up being something else.
    """
    env = tmp_path / ".env"
    env.write_text("SURREAL_USER=root\n", encoding="utf-8")

    provider.write_env("hosted", env)
    text = env.read_text(encoding="utf-8")
    assert text.endswith("\n")
    assert not text.endswith("\n\n")

    # And what really matters: the next thing appended is its own line.
    with env.open("a", encoding="utf-8") as f:
        f.write("ESCHOOLING_EMBED_URL=https://example\n")
    lines = [x for x in env.read_text(encoding="utf-8").split("\n") if x]
    assert "ESCHOOLING_LLM_PROVIDER=hosted" in lines
    assert "ESCHOOLING_EMBED_URL=https://example" in lines

    # And repeating it does not make the file grow.
    before = len(env.read_text(encoding="utf-8"))
    provider.write_env("hosted", env)
    assert len(env.read_text(encoding="utf-8")) == before


def test_it_leaves_a_copy_of_what_was_there(tmp_path):
    """It is writing into the file that holds the secrets."""
    env = tmp_path / ".env"
    env.write_text("OPEN_NOTEBOOK_PASSWORD=secret\n", encoding="utf-8")
    provider.write_env("hosted", env)
    assert (tmp_path / ".env.bak").read_text(encoding="utf-8") == "OPEN_NOTEBOOK_PASSWORD=secret\n"


def test_it_does_not_invent_an_env_that_does_not_exist(tmp_path, capsys):
    provider.write_env("hosted", tmp_path / "does-not-exist")
    assert "by hand" in capsys.readouterr().out
    assert not (tmp_path / "does-not-exist").exists()


# ------------------------------------------------------------- providers


def test_every_p3_provider_runs_the_weights_p3_ran_locally():
    """The whole idea of the P3 step: same weights, so the quality should not move.

    If one day one of these points at a bigger model, that step stops isolating
    the change of place from the change of model. A better model is a tier.
    """
    for name, spec in provider.HOSTED.items():
        assert "gpt-oss-20b" in spec["model"], name
        assert spec["key_env"].endswith("_API_KEY"), name
        assert spec["where"].startswith("https://"), name


def test_the_key_is_not_a_command_line_argument():
    """It stays in the shell history, and it never leaves.

    Checked against the tool's own parser, because the documentation does not
    fail when somebody adds the option.
    """
    names = {action.dest for action in provider.build_parser()._actions}
    assert {"tier", "confirm_hosted", "to", "provider", "show"} <= names
    assert not any("key" in n or "secret" in n or "token" in n for n in names)
