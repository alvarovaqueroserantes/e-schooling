"""Keeping the big model on the GPU, which is where it is decided whether this works.

This failure showed up **three times in a single working session** and it never
announces itself: the model falls back to the CPU, everything takes about eight
times longer or returns 502, and from the outside it looks like a slow platform
and not like a problem.

What lies behind every decision here was measured, not assumed:

  * it reproduces at will — loading the embeddings model and then the big one,
    which is what `ask` does on every question, leaves it at 34%;
  * **unloading does not cure it**: `ollama stop` really does take it out of
    memory, and when it is reloaded with the whole GPU free it is still at 34%,
    so it is not a problem of room but of the split stuck in the Ollama process;
  * restarting Ollama does cure it, and it costs 13 seconds.

So the tests are about the two ways of getting it wrong that are left:
restarting when there was no need, and restarting in a loop when it does not
help.

**That restart only exists on macOS.** On the Windows PC the models run in
Ollama natively while this code runs in Docker, with no `launchctl` and no Ollama
process to restart, and a model bigger than the GPU is meant to run split. The
tests at the end are about that machine: nothing restarted, the split read from
`/api/ps` and said as a warning, once.
"""

import io
import json

import gpu
import pytest


@pytest.fixture(autouse=True)
def fresh(monkeypatch):
    monkeypatch.setattr(gpu, "_last_try", 0.0)
    monkeypatch.setattr(gpu, "_last_said", {})


@pytest.fixture
def mac(monkeypatch):
    """The machine the restart was written for: macOS with `launchctl`."""
    monkeypatch.setattr(gpu, "can_restart", lambda: True)


@pytest.fixture
def windows(monkeypatch):
    """Anywhere else: Windows, Linux, a container."""
    monkeypatch.setattr(gpu, "can_restart", lambda: False)
    monkeypatch.setattr(gpu, "restart", lambda say=None: pytest.fail("it tried to restart"))


def loaded_at(pct, size=16_000_000_000, name="gpt-oss-eschooling:latest"):
    return [{"name": name, "size": size, "size_vram": int(size * pct / 100)}]


def test_the_split_is_read_from_the_size_in_memory(monkeypatch):
    """From `size_vram` against `size`, which is what `ollama ps` shows in its
    PROCESSOR column. A flag could not tell 34% from 100%."""
    monkeypatch.setattr(gpu, "loaded", lambda: loaded_at(34))
    assert gpu.on_gpu() == 34
    monkeypatch.setattr(gpu, "loaded", lambda: loaded_at(100))
    assert gpu.on_gpu() == 100


def test_with_the_model_not_loaded_nothing_is_restarted(monkeypatch):
    """It will load on its own with the request that comes next, and with the GPU
    free. Restarting here would be paying thirteen seconds to bring forward a
    problem that will most likely not happen."""
    monkeypatch.setattr(gpu, "loaded", lambda: [])
    monkeypatch.setattr(gpu, "restart", lambda say=None: pytest.fail("it restarted"))
    assert gpu.make_sure() is True


def test_with_the_model_where_it_should_be_nothing_is_touched(monkeypatch):
    monkeypatch.setattr(gpu, "loaded", lambda: loaded_at(100))
    monkeypatch.setattr(gpu, "restart", lambda say=None: pytest.fail("it restarted"))
    assert gpu.make_sure() is True
    # And 99% is not a problem either: restarting over one point would be.
    monkeypatch.setattr(gpu, "loaded", lambda: loaded_at(99))
    assert gpu.make_sure() is True


def test_degraded_is_restarted_and_said(monkeypatch, mac):
    state = {"pct": 34}
    monkeypatch.setattr(gpu, "loaded", lambda: loaded_at(state["pct"]))

    def restarts(say=print):
        state["pct"] = 100
        return True

    monkeypatch.setattr(gpu, "restart", restarts)
    monkeypatch.setattr(gpu, "warm", lambda model: None)
    said: list[str] = []
    assert gpu.make_sure("gpt-oss-eschooling:latest", say=said.append) is True
    # Said before the wait, not after: fifteen seconds of silence and a hung
    # task look the same.
    assert any("34% GPU" in m for m in said)
    assert any("Restarting" in m for m in said)
    assert any("back at 100%" in m for m in said)


def test_if_the_restart_does_not_fix_it_it_says_so_and_does_not_lie(monkeypatch, mac):
    """Another application holding the GPU, for example. Saying “fixed” when it
    is not is worse than not trying."""
    monkeypatch.setattr(gpu, "loaded", lambda: loaded_at(34, name="m"))
    monkeypatch.setattr(gpu, "restart", lambda say=print: True)
    monkeypatch.setattr(gpu, "warm", lambda model: None)
    said: list[str] = []
    assert gpu.make_sure("m", say=said.append) is False
    assert any("still at 34%" in m for m in said)


def test_it_does_not_restart_in_a_loop(monkeypatch, mac):
    """If a restart does not fix it, retrying on every generation turns a slow
    platform into one that also restarts itself every minute."""
    monkeypatch.setattr(gpu, "loaded", lambda: loaded_at(34, name="m"))
    times = {"n": 0}

    def restarts(say=print):
        times["n"] += 1
        return True

    monkeypatch.setattr(gpu, "restart", restarts)
    monkeypatch.setattr(gpu, "warm", lambda model: None)
    for _ in range(5):
        gpu.make_sure("m", say=lambda m: None)
    assert times["n"] == 1


def test_if_ollama_cannot_be_restarted_it_says_so_and_carries_on(monkeypatch, mac):
    """`launchctl` only works if Ollama was launched that way. On another machine
    it does not, and that cannot be an exception that takes generation down
    with it."""
    monkeypatch.setattr(gpu, "loaded", lambda: loaded_at(34, name="m"))

    class Failure:
        returncode = 1
        stderr = "Could not find service"

    monkeypatch.setattr(gpu.subprocess, "run", lambda *a, **k: Failure())
    said: list[str] = []
    assert gpu.make_sure("m", say=said.append) is False
    assert any("could not restart" in m for m in said)


def test_with_ollama_down_it_stays_out_of_the_way(monkeypatch):
    """Ollama being down is another problem, with its own message somewhere
    else. This function cannot turn it into an exception."""
    def fails(*a, **k):
        raise OSError("connection refused")

    monkeypatch.setattr(gpu.urllib.request, "urlopen", fails)
    assert gpu.loaded() == []
    assert gpu.on_gpu() is None
    assert gpu.make_sure() is True


# ======================================================================
# Off the Mac: nothing to restart, and a split that may be the design
# ======================================================================


def test_only_macos_with_launchctl_can_restart(monkeypatch):
    monkeypatch.setattr(gpu.sys, "platform", "linux")
    monkeypatch.setattr(gpu.shutil, "which", lambda name: "/usr/bin/launchctl")
    assert gpu.can_restart() is False

    monkeypatch.setattr(gpu.sys, "platform", "darwin")
    monkeypatch.setattr(gpu.shutil, "which", lambda name: None)
    assert gpu.can_restart() is False

    monkeypatch.setattr(gpu.shutil, "which", lambda name: "/bin/launchctl")
    assert gpu.can_restart() is True


def test_a_split_is_said_once_and_nothing_is_restarted(monkeypatch, windows):
    """A 16 GB model on an 8 GB laptop GPU runs split by design. Saying so is
    useful once; forty times across a batch is a warning nobody reads."""
    monkeypatch.setattr(gpu, "loaded", lambda: loaded_at(38, name="gemma4:26b-a4b-it-qat"))
    said: list[str] = []
    assert gpu.make_sure("gemma4:26b-a4b-it-qat", say=said.append) is False
    assert len(said) == 1
    assert "gemma4:26b-a4b-it-qat is split between GPU and CPU" in said[0]
    assert "38% GPU / 62% CPU" in said[0]

    for _ in range(5):
        gpu.make_sure("gemma4:26b-a4b-it-qat", say=said.append)
    assert len(said) == 1


def test_a_model_that_fits_says_nothing_off_the_mac_either(monkeypatch, windows):
    monkeypatch.setattr(gpu, "loaded", lambda: loaded_at(100, name="qwen3.5:9b"))
    said: list[str] = []
    assert gpu.make_sure("qwen3.5:9b", say=said.append) is True
    assert said == []
    assert gpu.warning("qwen3.5:9b") is None


def test_the_model_asked_about_is_the_one_measured(monkeypatch):
    both = (
        loaded_at(100, size=1_200_000_000, name="bge-m3:latest")
        + loaded_at(38, name="gemma4:26b-a4b-it-qat")
    )
    monkeypatch.setattr(gpu, "loaded", lambda: both)
    assert gpu.on_gpu("bge-m3") == 100
    assert gpu.on_gpu("gemma4:26b-a4b-it-qat") == 38
    assert gpu.on_gpu("qwen3.5:9b") is None


def test_without_a_name_the_largest_loaded_model_is_the_one_that_matters(monkeypatch):
    """It used to look for "gpt-oss" by name. The embedding model is a gigabyte
    that fits anywhere; the generation model, whichever it is, is what drags."""
    both = (
        loaded_at(100, size=1_200_000_000, name="bge-m3:latest")
        + loaded_at(38, name="gemma4:26b-a4b-it-qat")
    )
    monkeypatch.setattr(gpu, "loaded", lambda: both)
    assert gpu.on_gpu() == 38


def test_the_placement_is_read_from_what_api_ps_really_answers(monkeypatch):
    """The shape Ollama returns, faked at the HTTP layer rather than above it."""
    answer = {
        "models": [{
            "name": "gpt-oss:20b",
            "model": "gpt-oss:20b",
            "size": 16_106_127_360,
            "size_vram": 6_979_321_856,
            "context_length": 32768,
            "digest": "abc",
            "details": {"family": "gptoss", "parameter_size": "20.9B"},
        }]
    }
    monkeypatch.setattr(
        gpu.urllib.request, "urlopen",
        lambda url, timeout=None: io.BytesIO(json.dumps(answer).encode()),
    )
    [where] = gpu.placements()
    assert (where.name, where.context_length, where.on_gpu) == ("gpt-oss:20b", 32768, 43)
    assert where.describe() == "43% GPU / 57% CPU (6.5 of 15.0 GB in VRAM, context 32,768)"
    assert "split between GPU and CPU" in (gpu.warning("gpt-oss:20b") or "")
