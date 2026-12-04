"""What the doctor says about local models, read from Ollama and not assumed.

Three things it used to take for granted, all of them true on the Mac it was
written on and false on the Windows PC the project moved to:

  * **the model is gpt-oss.** The GPU check looked for that name in `ollama ps`,
    and every missing model whose name contained "eschooling" was told to
    `ollama create` from the gpt-oss Modelfile. The prompts can ask for any
    model now, through `model_choice`, and a library tag is pulled, not built.
  * **there is an `ollama` command.** In the container there is not; Ollama runs
    on the host and answers over HTTP, so placement is read from `/api/ps`.
  * **a split is a fault.** On a GPU smaller than the model it is how the model
    runs. It is a warning there, and a failure only where a restart can fix it.

Every HTTP answer here is faked at `urllib.request.urlopen`, the layer the code
really calls, so the parsing of Ollama's own JSON is under test too.
"""

import io
import json

import doctor
import gpu
import model_choice
import pytest

GB = 1024**3


@pytest.fixture
def ollama(monkeypatch):
    """A local installation whose Ollama answers what `state` says."""
    state: dict = {"tags": [], "ps": []}

    def urlopen(url, timeout=None):
        address = getattr(url, "full_url", url)
        if address.endswith("/api/tags"):
            return io.BytesIO(json.dumps({"models": state["tags"]}).encode())
        if address.endswith("/api/ps"):
            return io.BytesIO(json.dumps({"models": state["ps"]}).encode())
        raise AssertionError(f"unexpected request to {address}")

    monkeypatch.setattr(doctor.urllib.request, "urlopen", urlopen)
    monkeypatch.setattr(doctor, "reachable", lambda url, timeout=5: True)
    monkeypatch.setattr(doctor.models, "LOCAL", True)
    monkeypatch.setattr(doctor.models, "EMBED_URL", "")
    monkeypatch.setattr(gpu, "can_restart", lambda: False)
    return state


def prompts_ask_for(monkeypatch, *names):
    monkeypatch.setattr(
        model_choice, "choices",
        lambda *a, **k: {
            f"prompt-{i}": model_choice.Choice(name, model_choice.FROM_DEFAULT)
            for i, name in enumerate(names)
        },
    )


def rows_named(results):
    return {name: (state, detail, fix) for state, name, detail, fix in results}


def test_the_models_checked_are_the_ones_model_choice_resolves(ollama, monkeypatch):
    prompts_ask_for(monkeypatch, "gemma4:26b-a4b-it-qat")
    ollama["tags"] = [{"name": "gemma4:26b-a4b-it-qat"}, {"name": "bge-m3:latest"}]
    found = rows_named(doctor.check_models())
    assert found["model gemma4:26b-a4b-it-qat"][0] == doctor.OK
    assert not any("gpt-oss" in name for name in found)


def test_a_missing_library_tag_is_pulled_not_created(ollama, monkeypatch):
    prompts_ask_for(monkeypatch, "qwen3.5:9b")
    ollama["tags"] = [{"name": "bge-m3:latest"}]
    state, detail, fix = rows_named(doctor.check_models())["model qwen3.5:9b"]
    assert (state, detail, fix) == (doctor.BAD, "missing", "ollama pull qwen3.5:9b")


def test_only_the_modelfile_model_is_created_from_the_modelfile(ollama, monkeypatch):
    prompts_ask_for(monkeypatch, "gpt-oss-eschooling:latest")
    ollama["tags"] = [{"name": "bge-m3:latest"}]
    _, _, fix = rows_named(doctor.check_models())["model gpt-oss-eschooling:latest"]
    assert fix == "ollama create gpt-oss-eschooling -f e-schooling/models/Modelfile.eschooling"


def test_an_untagged_name_is_its_latest_tag(ollama, monkeypatch):
    prompts_ask_for(monkeypatch, "llama3.1")
    ollama["tags"] = [{"name": "llama3.1:latest"}, {"name": "bge-m3:latest"}]
    assert rows_named(doctor.check_models())["model llama3.1"][0] == doctor.OK


def test_the_embedding_model_is_not_asked_of_ollama_when_it_is_hosted(ollama, monkeypatch):
    prompts_ask_for(monkeypatch, "gemma4:26b-a4b-it-qat")
    monkeypatch.setattr(doctor.models, "EMBED_URL", "https://api.example/v1/openai")
    ollama["tags"] = [{"name": "gemma4:26b-a4b-it-qat"}]
    assert list(rows_named(doctor.check_models())) == ["model gemma4:26b-a4b-it-qat"]


def test_with_a_hosted_provider_no_local_model_is_checked(ollama, monkeypatch):
    monkeypatch.setattr(doctor.models, "LOCAL", False)
    assert doctor.check_models() == []
    assert doctor.check_gpu() == []


def test_a_split_off_the_mac_is_reported_as_a_warning_with_its_numbers(ollama):
    ollama["ps"] = [
        {"name": "gemma4:26b-a4b-it-qat", "size": 16 * GB, "size_vram": 6 * GB,
         "context_length": 32768},
        {"name": "bge-m3:latest", "size": 1 * GB, "size_vram": 1 * GB},
    ]
    found = rows_named(doctor.check_gpu())
    state, detail, fix = found["GPU gemma4:26b-a4b-it-qat"]
    assert state == doctor.WARN
    assert "38% GPU / 62% CPU" in detail and "context 32,768" in detail
    assert fix == ""
    assert found["GPU bge-m3:latest"][0] == doctor.OK


def test_on_the_mac_a_split_is_still_a_fault_with_its_fix(ollama, monkeypatch):
    monkeypatch.setattr(gpu, "can_restart", lambda: True)
    ollama["ps"] = [{"name": "gpt-oss-eschooling:latest", "size": 16 * GB, "size_vram": 5 * GB}]
    state, _, fix = rows_named(doctor.check_gpu())["GPU gpt-oss-eschooling:latest"]
    assert state == doctor.BAD
    assert "dev-stack.sh gpu" in fix


def test_nothing_loaded_is_a_warning_and_not_a_failure(ollama):
    assert doctor.check_gpu() == [
        (doctor.WARN, "GPU", "no model is loaded right now, so where it sits cannot be read", "")
    ]


def test_a_prompts_model_nobody_linked_is_reported_under_the_window(ollama, monkeypatch):
    import context_window

    prompts_ask_for(monkeypatch, "gemma4:26b-a4b-it-qat")
    monkeypatch.setattr(context_window, "window", lambda model=None: 32768)
    monkeypatch.setattr(context_window, "model_window", lambda name: 8192)
    found = rows_named(doctor.check_context_window())
    assert found["context window"][0] == doctor.OK
    state, detail, fix = found["context window gemma4:26b-a4b-it-qat"]
    assert state == doctor.BAD and "8192 tokens" in detail
    assert "context_window.py" in fix


# ======================================================================
# What a tier and a fresh database need (ADR 037)
# ======================================================================


def test_the_active_tier_is_reported_and_no_tier_is_a_warning_with_its_fix(tmp_path, monkeypatch):
    overrides = tmp_path / "model-overrides.local.json"
    monkeypatch.setenv(model_choice.ENV_VAR, str(overrides))
    [(state, name, detail, fix)] = doctor.check_tier()
    assert (state, name) == (doctor.WARN, "tier") and "prompt headers" in detail
    assert "provider.py --tier free" in fix

    overrides.write_text(json.dumps({"default": "qwen3.5:9b"}), encoding="utf-8")
    [(state, _, detail, _)] = doctor.check_tier()
    assert state == doctor.WARN and "hand-written" in detail

    model_choice.write_tier(model_choice.preset_path("free"), overrides)
    [(state, _, detail, _)] = doctor.check_tier()
    assert state == doctor.OK and detail.startswith("free (local)")


def test_an_override_file_nobody_can_read_fails_the_tier_check_without_ending_the_report(tmp_path, monkeypatch):
    overrides = tmp_path / "model-overrides.local.json"
    overrides.write_text("{not json", encoding="utf-8")
    monkeypatch.setenv(model_choice.ENV_VAR, str(overrides))
    [(state, _, detail, fix)] = doctor.check_tier()
    assert state == doctor.BAD and "cannot be read" in detail and str(overrides) in fix


@pytest.fixture
def api(monkeypatch):
    """What the new checks read from the inherited API, in a dict."""
    import onclient

    state: dict = {
        "transformations": [],
        "models": [{"id": "model:gemma", "name": "gemma4:26b-a4b-it-qat"},
                   {"id": "model:gptoss", "name": "gpt-oss-eschooling:latest"},
                   {"id": "model:bge", "name": "bge-m3:latest"}],
        "defaults": {"default_embedding_model": None},
        "credentials": [],
    }

    def get(path, timeout=None):
        if path == "/api/transformations":
            return state["transformations"]
        if path == "/api/models":
            return state["models"]
        if path == "/api/models/defaults":
            return state["defaults"]
        if path == "/api/credentials?provider=ollama":
            return state["credentials"]
        raise AssertionError(f"unexpected GET {path}")

    monkeypatch.setattr(onclient, "get", get)
    return state


def installed_on(api, model_id, quiz_on=None):
    """Every committed prompt installed on `model_id`, the quiz on `quiz_on` if given."""
    api["transformations"] = [
        {"name": name, "model_id": quiz_on if stem == "levelled-quiz" and quiz_on else model_id}
        for stem, name in model_choice.names().items()
    ]


def test_transformations_on_the_chosen_model_pass(api):
    installed_on(api, "model:gemma")
    [(state, name, detail, _)] = doctor.check_transformations()
    assert (state, name) == (doctor.OK, "transformations")
    assert "on the chosen models" in detail


def test_a_transformation_left_on_another_model_fails_with_the_reinstall(api):
    """A tier switched without reinstalling: its parameters would not be sent."""
    installed_on(api, "model:gemma", quiz_on="model:gptoss")
    [(state, name, detail, fix)] = doctor.check_transformations()
    assert (state, name) == (doctor.BAD, "transformation levelled-quiz")
    assert "gpt-oss-eschooling:latest" in detail and "gemma4:26b-a4b-it-qat" in detail
    assert fix.endswith("transformations.py")


def test_a_missing_transformation_is_still_reported_first(api):
    api["transformations"] = [{"name": "Teaching guide", "model_id": "model:gemma"}]
    [(state, name, detail, _)] = doctor.check_transformations()
    expected_missing = len(model_choice.stems()) - 1
    assert (state, name) == (doctor.BAD, "transformations")
    assert f"{expected_missing} missing" in detail


def test_no_default_embedding_model_fails_because_ask_would_find_nothing(api):
    [(state, _, detail, fix)] = doctor.check_embedding_default()
    assert state == doctor.BAD and "Ask" in detail and "--tier free" in fix
    api["defaults"]["default_embedding_model"] = "model:bge"
    assert doctor.check_embedding_default() == [
        (doctor.OK, "default embedding model", "bge-m3:latest", "")
    ]


def test_the_ollama_credential_has_to_answer_from_where_the_doctor_runs(api, monkeypatch):
    import context_window

    monkeypatch.setattr(doctor.models, "LOCAL", True)
    [(state, _, detail, _)] = doctor.check_ollama_credential()
    assert state == doctor.BAD and detail.startswith("none")

    api["credentials"] = [{"name": "Default", "base_url": "http://localhost:11434"}]
    answering = {"http://host.docker.internal:11434"}
    monkeypatch.setattr(context_window, "answers", lambda base, timeout=5: base in answering)
    [(state, name, detail, fix)] = doctor.check_ollama_credential()
    assert state == doctor.BAD and "localhost:11434 does not answer" in detail
    assert "--tier free" in fix and name == "Ollama credential Default"

    api["credentials"][0]["base_url"] = "http://host.docker.internal:11434"
    assert doctor.check_ollama_credential()[0][0] == doctor.OK


def test_with_a_hosted_provider_the_ollama_credential_is_not_checked(api, monkeypatch):
    monkeypatch.setattr(doctor.models, "LOCAL", False)
    assert doctor.check_ollama_credential() == []
