"""Keeping the big model on the GPU, and making it noticeable when it is not.

This failure showed up three times in a single working session, and always the
same way: the model falls back to the CPU and everything takes about eight
times longer or returns 502. From the outside it does not look “degraded”, it
looks like a slow platform. The command that fixes it has been written in
`dev-stack.sh` since phase D; what was missing was somebody running it without
having to remember to.

What was measured before writing this, because it changed the whole design:

  * **it reproduces at will.** Loading the embeddings model first and the big
    one afterwards — which is exactly what `ask` does on every question — leaves
    it at 34% GPU on the first try.
  * **unloading does not cure it.** `ollama stop` really does take it out of
    memory, and when it is loaded again with the whole GPU free it is still at
    34%. So it is not that it does not fit: the split gets stuck in the Ollama
    process.
  * **restarting Ollama does, and it is cheap:** 13 seconds from start to
    finish, and it is back at 100%.

Thirteen seconds against a guide that takes eight times longer. That is why
this does it on its own instead of suggesting it — **on the Mac**.

**Anywhere else it restarts nothing.** The restart is `launchctl`, which only
exists on macOS. On the Windows PC this project moved to, Ollama runs natively
and the code runs in Docker, where there is neither `launchctl` nor an Ollama
process to restart. And there a split is not a fault to repair: a model bigger
than the laptop's 8 GB of VRAM is *meant* to run split, with llama.cpp keeping
the dense layers on the GPU and moving expert weights to system RAM. So off the
Mac this reads the split from Ollama's `/api/ps` and says it, as a warning, and
generation carries on.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import time
import urllib.request
from dataclasses import dataclass
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import settings  # noqa: E402

OLLAMA = settings.OLLAMA

#: Below this, enough of it is on the CPU to be noticeable. Not 100% because a
#: 99% split is not a problem, and restarting over it would be.
ENOUGH = 90

#: How long to wait before trying again. If a restart does not fix it — another
#: application holding the GPU, for example — retrying every time something is
#: generated turns a slow platform into one that also restarts itself every
#: minute. Off the Mac it is how often a split is said again.
COOLDOWN = 600

_last_try = 0.0

#: When a split was last said, per model, where nothing can be restarted. A batch
#: of forty generations says it once, not forty times: a warning that repeats on
#: every line is a warning nobody reads.
_last_said: dict[str, float] = {}

GB = 1024**3


@dataclass(frozen=True)
class Placement:
    """Where one loaded model sits, as Ollama reports it in `/api/ps`."""

    name: str
    size: int
    size_vram: int
    context_length: int | None = None

    @property
    def on_gpu(self) -> int:
        """Percentage of the model in VRAM: what `ollama ps` shows as PROCESSOR."""
        return round(100 * self.size_vram / self.size) if self.size else 0

    def describe(self) -> str:
        if self.on_gpu >= 100:
            where = "100% GPU"
        elif self.size_vram <= 0:
            where = "100% CPU"
        else:
            where = f"{self.on_gpu}% GPU / {100 - self.on_gpu}% CPU"
        text = f"{where} ({self.size_vram / GB:.1f} of {self.size / GB:.1f} GB in VRAM"
        if self.context_length:
            text += f", context {self.context_length:,}"
        return text + ")"


def loaded() -> list[dict]:
    try:
        with urllib.request.urlopen(f"{OLLAMA}/api/ps", timeout=10) as answer:
            return json.load(answer).get("models") or []
    except Exception:  # noqa: BLE001 - Ollama being down is not this function's business
        return []


def placements() -> list[Placement]:
    """Every loaded model and where it sits. Empty if Ollama is not answering."""
    out = []
    for model in loaded():
        try:
            context = model.get("context_length")
            out.append(Placement(
                name=str(model.get("name") or model.get("model") or ""),
                size=int(model.get("size") or 0),
                size_vram=int(model.get("size_vram") or 0),
                context_length=int(context) if context else None,
            ))
        except (TypeError, ValueError):
            continue
    return out


def _tagged(name: str) -> str:
    """Ollama lists an untagged model as `name:latest`."""
    return name if ":" in name else f"{name}:latest"


def placement(model: str | None = None) -> Placement | None:
    """Where `model` sits, or where the largest loaded model sits if none is named.

    The largest, and not a name written here: the model that falls back to the
    CPU and drags everything with it is the generation model, whichever one this
    machine uses, and the embedding model next to it is a gigabyte that fits
    anywhere. It used to look for "gpt-oss" by name, which stopped meaning
    anything the day the prompts could ask for another model.
    """
    found = placements()
    if model:
        return next((p for p in found if _tagged(p.name) == _tagged(model)), None)
    return max(found, key=lambda p: p.size, default=None)


def on_gpu(model: str | None = None) -> int | None:
    """What percentage of the model is on the GPU, or `None` if it is not loaded.

    From the real split and not from a flag: `size_vram` against `size` is what
    `ollama ps` shows in its PROCESSOR column, and it is the only thing that
    knows whether the model is where it should be.
    """
    where = placement(model)
    return where.on_gpu if where and where.size else None


def can_restart() -> bool:
    """Whether Ollama can be restarted from here, which only macOS can do."""
    return sys.platform == "darwin" and shutil.which("launchctl") is not None


def split_warning(where: Placement) -> str:
    return (
        f"{where.name} is split between GPU and CPU: {where.describe()}. It will "
        "run several times slower than a model that fits in the GPU's memory, "
        "which is expected for a model larger than the GPU."
    )


def warning(model: str | None = None) -> str | None:
    """A sentence about a split model, or None if it is not loaded or fits."""
    where = placement(model)
    if where is None or not where.size or where.on_gpu >= ENOUGH:
        return None
    return split_warning(where)


def restart(say=print) -> bool:
    """Restarts Ollama and waits for it to answer. Returns whether it worked.

    `launchctl` on the user's own agent: no password, no sudo, and it only works
    if Ollama was launched that way. If not, it says so and does not insist —
    that is the difference between a tool that adapts to the machine and one
    that takes its own for granted.
    """
    out = subprocess.run(
        ["launchctl", "kickstart", "-k", f"gui/{os.getuid()}/com.ollama.ollama"],
        capture_output=True, text=True, timeout=120,
    )
    if out.returncode != 0:
        say(f"    could not restart Ollama: {(out.stderr or '').strip()[:80]}")
        return False
    for _ in range(40):
        try:
            urllib.request.urlopen(f"{OLLAMA}/api/tags", timeout=5)
            return True
        except Exception:  # noqa: BLE001
            time.sleep(2)
    say("    Ollama has not answered again since the restart")
    return False


def warm(model: str) -> None:
    body = json.dumps({"model": model, "prompt": "ok", "stream": False}).encode()
    request = urllib.request.Request(
        f"{OLLAMA}/api/generate", body, {"Content-Type": "application/json"}
    )
    with urllib.request.urlopen(request, timeout=600):
        pass


def make_sure(model: str | None = None, say=print) -> bool:
    """Checks the split and fixes it if it can. Returns whether it is fine.

    Called before generating and not after, because after, the price has already
    been paid. It never raises: a slow generation is better than none.

    `model` is the model about to run, when the caller knows it; otherwise the
    largest loaded model is the one looked at.
    """
    global _last_try
    where = placement(model)
    if where is None or not where.size or where.on_gpu >= ENOUGH:
        # Not loaded yet, or loaded where it should be. In the first case it
        # will load on its own with the request that comes next, and with the
        # GPU free.
        return True

    if not can_restart():
        # Windows, Linux, a container: nothing to restart from here, and a split
        # may be how this model runs on this GPU. Said, now and then, not fixed.
        if time.time() - _last_said.get(where.name, 0.0) >= COOLDOWN:
            _last_said[where.name] = time.time()
            say(f"    warning: {split_warning(where)}")
        return False

    percent = where.on_gpu
    if time.time() - _last_try < COOLDOWN:
        say(f"    the model is still at {percent}% GPU; a restart was tried recently")
        return False

    _last_try = time.time()
    say(f"    the model is at {percent}% GPU: everything would run about 8 times "
        "slower. Restarting Ollama (about 15 seconds)…")
    if not restart(say):
        return False
    if model:
        warm(model)
    now = on_gpu(model)
    if now is not None and now >= ENOUGH:
        say(f"    back at {now}% GPU")
        return True
    say(f"    still at {now}% GPU; something else is using the memory")
    return False
