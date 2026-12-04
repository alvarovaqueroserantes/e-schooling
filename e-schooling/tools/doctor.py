"""What an installation needs in order to work, and whether it has it.

Written after `num_ctx` was wrong for days (ADR 023). The Modelfile's
`PARAMETER` was written, the README took it for granted, document 18 repeated
it, and nobody ever asked the model what window it really had. The lesson is not
about context windows: it is that **this project has a dozen things that have to
be left set, and none of them was being checked.**

So this asks, one by one, and no answer comes from a configuration file: it
comes from the service, the model or the disk. A file saying that something is
fine is exactly what failed last time.

Every failure comes with the command that fixes it, because a list of problems
without remedies is a list that gets read once.

Usage:
    uv run python e-schooling/tools/doctor.py
"""

from __future__ import annotations

import json
import os
import shutil
import sys
import urllib.error
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

OK, WARN, BAD = "ok", "warn", "bad"

import models  # noqa: E402
import settings  # noqa: E402
from migrate import config as surreal_config  # noqa: E402
from onclient import BASE as API  # noqa: E402


#: The services, in the order in which they depend on each other. Checked from
#: the bottom up because the first one to fail explains the ones above it: the
#: API down with SurrealDB down is not a second problem, it is the same one.
#:
#: The addresses come from the configuration and are no longer written by hand.
#: Inside a container `127.0.0.1:5055` is not where the API is — it is in another
#: container with another name — and this accused a healthy service of being
#: down, which is exactly the failure this file exists not to make.
def _services() -> list[tuple[str, str, str]]:
    start = "./e-schooling/tools/dev-stack.sh start"
    out = [
        ("surrealdb", f"{surreal_config()[0]}/health", start),
        ("api", f"{API}/health", start),
        ("eschooling", f"http://127.0.0.1:{settings.PORT}/health", start),
    ]
    # Ollama only counts when the provider is local. With a hosted one there is
    # no Ollama to open, and saying “BAD” about something that is not meant to
    # be there is noise: a report that always complains is a report nobody reads.
    if models.LOCAL:
        out.append(("ollama", f"{settings.OLLAMA}/api/tags", "open Ollama"))
    return out


SERVICES = _services()


def reachable(url: str, timeout: int = 5) -> bool:
    """Whether that service is up, with the only answer there is to that.

    It had its own — any exception meant “not there” — and it accused an API
    that was up and **busy**, with complete confidence and with the command to
    start it underneath. It is the same failure `what_went_wrong` had already
    corrected, in another file, because the question had two answers.
    """
    from what_went_wrong import responds

    return responds(url, timeout)


def check_services() -> list[tuple[str, str, str, str]]:
    out = []
    for name, url, fix in SERVICES:
        up = reachable(url)
        out.append((OK if up else BAD, name, "answering" if up else "not answering", fix))
    return out


def _tagged(name: str) -> str:
    """Ollama lists an untagged model as `name:latest`."""
    return name if ":" in name else f"{name}:latest"


def install_hint(name: str) -> str:
    """The command that gets this model onto the machine.

    `ollama create` only for the model `Modelfile.eschooling` builds. Every
    other name is a library tag, and telling somebody to `create` a
    `gemma4:26b-a4b-it-qat` from the gpt-oss Modelfile would build the wrong
    model under the right name.
    """
    import context_window

    if _tagged(name) == _tagged(context_window.MODELFILE_MODEL):
        built = context_window.MODELFILE_MODEL.split(":")[0]
        modelfile = context_window.MODELFILE.relative_to(settings.CODE_ROOT).as_posix()
        return f"ollama create {built} -f {modelfile}"
    return f"ollama pull {name}"


def wanted_models() -> list[str]:
    """Every model this machine's prompts ask for, as `model_choice` resolves it."""
    import model_choice

    return sorted({c.model for c in model_choice.choices().values() if c.model})


def check_models() -> list[tuple[str, str, str, str]]:
    """The models the prompts ask for, and whether they are downloaded.

    Asked of `model_choice` and checked against Ollama, not against a list
    written here: the prompt headers and this machine's override file are the
    source of truth about which model each transformation wants.
    """
    if not models.LOCAL:
        return []
    if not reachable(f"{settings.OLLAMA}/api/tags"):
        return [(BAD, "models", "Ollama is not answering, so there is no way to tell", "open Ollama")]
    with urllib.request.urlopen(f"{settings.OLLAMA}/api/tags", timeout=10) as a:
        installed = {_tagged(m["name"]) for m in json.load(a).get("models", [])}

    out = []
    for name in wanted_models():
        if _tagged(name) in installed:
            out.append((OK, f"model {name}", "downloaded", ""))
        else:
            out.append((BAD, f"model {name}", "missing", install_hint(name)))
    # The anchoring model does not come from the prompts: `anchor_citations.py`
    # asks for it, and only of Ollama when no hosted embeddings endpoint is set.
    if not models.EMBED_URL:
        from anchor_citations import EMBED_MODEL

        out.append(
            (OK, f"model {EMBED_MODEL}", "downloaded", "")
            if _tagged(EMBED_MODEL) in installed
            else (BAD, f"model {EMBED_MODEL}", "missing", install_hint(EMBED_MODEL))
        )
    return out


def check_context_window() -> list[tuple[str, str, str, str]]:
    """The context window, asked of the loaded model.

    The check this file exists for. It is asked of `/api/ps`, not of the
    Modelfile or of the database: esperanto sends its own `num_ctx` on every
    request, and it wins.
    """
    import context_window

    if not models.LOCAL:
        return []
    if not reachable(f"{settings.OLLAMA}/api/tags"):
        return []
    configured = context_window.window()
    fix = "uv run python e-schooling/tools/context_window.py"
    if configured < context_window.WANTED:
        return [(
            BAD, "context window",
            f"{configured} tokens; a long source would be cut at the front "
            "and the guide would come back without citations",
            fix,
        )]
    out = [(OK, "context window", f"{configured} tokens", "")]
    # The credential's window only reaches the models linked to it. A library
    # tag somebody set in the override file and never linked gets esperanto's
    # 8,192, whatever the credential says.
    for name in wanted_models():
        own = context_window.model_window(name)
        if own is not None and own < configured:
            out.append((
                BAD, f"context window {name}",
                f"{own} tokens: not linked to the Ollama credential",
                fix,
            ))
    return out


def check_gpu() -> list[tuple[str, str, str, str]]:
    """Where each loaded model sits, read from Ollama's `/api/ps`.

    Over HTTP and not with `ollama ps`, so it works from a container, where
    there is no `ollama` command and Ollama runs on the host. On the Mac a split
    is a fault with a fix; on a machine whose GPU is smaller than the model it
    is how that model runs, so it is a warning there and not a failure.
    """
    import gpu

    if not models.LOCAL:
        return []
    if not reachable(f"{settings.OLLAMA}/api/tags"):
        return []
    found = gpu.placements()
    if not found:
        return [(WARN, "GPU", "no model is loaded right now, so where it sits cannot be read", "")]
    out = []
    for where in sorted(found, key=lambda p: -p.size):
        if where.on_gpu >= gpu.ENOUGH:
            out.append((OK, f"GPU {where.name}", where.describe(), ""))
        elif gpu.can_restart():
            out.append((
                BAD, f"GPU {where.name}",
                f"{where.describe()} — it has fallen back to the CPU and everything takes ~8x",
                "./e-schooling/tools/dev-stack.sh gpu",
            ))
        else:
            out.append((
                WARN, f"GPU {where.name}",
                f"{where.describe()} — split between GPU and CPU, so it runs slower "
                "than a model that fits",
                "",
            ))
    return out


#: The command that sets a tier up, which is also the fix for most of what a
#: fresh database is missing.
FIX_TIER = "uv run python e-schooling/tools/provider.py --tier free"


def check_tier() -> list[tuple[str, str, str, str]]:
    """Which tier this machine runs, read from the override file `model_choice` reads.

    No tier is a warning and not a failure: the prompt headers name the free
    tier's model, so material still comes out, only with the product's default
    parameters instead of the tier's (no reasoning, 8,192 tokens everywhere).
    """
    import model_choice

    path = model_choice.overrides_path()
    try:
        overrides = model_choice.load(path, known=model_choice.stems())
    except SystemExit as e:
        return [(BAD, "tier", f"the override file cannot be read: {e}"[:160],
                 f"fix or delete {path}, then {FIX_TIER}")]
    if overrides.tier:
        tier = overrides.tier
        return [(OK, "tier", f"{tier.name} ({tier.provider}), {path}", "")]
    if path.exists():
        return [(WARN, "tier", f"none: {path} is a hand-written override file", FIX_TIER)]
    return [(WARN, "tier", "none: the prompt headers' models with the product's "
             "default parameters", FIX_TIER)]


def check_embedding_default() -> list[tuple[str, str, str, str]]:
    """The inherited API's default embedding model, without which vector search
    answers nothing and Ask finds no passages, with no error anywhere."""
    import onclient

    defaults = onclient.get("/api/models/defaults")
    chosen = defaults.get("default_embedding_model")
    if not chosen:
        return [(BAD, "default embedding model",
                 "not set: vector search finds nothing, so Ask answers from no passages",
                 FIX_TIER)]
    named = {str(m["id"]): m.get("name") for m in onclient.get("/api/models")}
    return [(OK, "default embedding model", str(named.get(str(chosen)) or chosen), "")]


def check_ollama_credential() -> list[tuple[str, str, str, str]]:
    """Whether the Ollama credential's address answers from where this runs.

    The credential's `base_url` is where the API sends every local generation,
    registration and discovery. `localhost` in it, seen from a container, is the
    container, and the failure it causes is quiet: discovery finds nothing and
    nothing says why.
    """
    import context_window
    import onclient

    if not models.LOCAL:
        return []
    credentials = onclient.get("/api/credentials?provider=ollama")
    if not credentials:
        return [(BAD, "Ollama credential", "none: models cannot be registered or linked",
                 FIX_TIER)]
    out = []
    for credential in credentials:
        base = credential.get("base_url")
        label = f"Ollama credential {credential.get('name')}"
        if context_window.answers(base):
            out.append((OK, label, f"{base} answers", ""))
        else:
            out.append((
                BAD, label, f"{base or '(no base_url)'} does not answer from here",
                f"{FIX_TIER}   (points it at ESCHOOLING_OLLAMA_URL)",
            ))
    return out


def check_schema() -> list[tuple[str, str, str, str]]:
    from migrate import SCHEMA_DIR, applied

    done = applied()
    missing = [f.name for f in sorted(SCHEMA_DIR.glob("*.surql")) if f.name not in done]
    if missing:
        return [(
            BAD, "schema", f"{len(missing)} migrations not applied",
            "uv run python e-schooling/tools/migrate.py",
        )]
    return [(OK, "schema", "up to date", "")]


def check_transformations() -> list[tuple[str, str, str, str]]:
    """The repository's prompts: installed, and installed on the chosen model.

    A transformation stores the model it was installed with. Switching tier
    without reinstalling, or a sync that skipped a model nobody registered,
    leaves it on another model, and the tier's parameters are then not sent
    (`models.task_parameters`). Both are a failure with the same fix.
    """
    import model_choice
    import onclient

    fix = "uv run python e-schooling/tools/transformations.py"
    try:
        installed = {t["name"]: t for t in onclient.get("/api/transformations")}
    except Exception as e:  # noqa: BLE001
        return [(BAD, "transformations", f"cannot be read: {type(e).__name__}",
                 "./e-schooling/tools/dev-stack.sh start")]
    # The file name will not do: the name lives in the prompt's header.
    wanted = model_choice.names()
    missing = sorted(set(wanted.values()) - set(installed))
    if missing:
        return [(
            BAD, "transformations", f"{len(missing)} missing: {', '.join(missing)[:60]}", fix,
        )]

    chosen = model_choice.choices()
    named = {str(m["id"]): str(m.get("name") or "") for m in onclient.get("/api/models")}
    out = []
    for stem, choice in sorted(chosen.items()):
        row = installed.get(wanted.get(stem, ""))
        if not row or not choice.model:
            continue
        have = named.get(str(row.get("model_id") or ""), "")
        if _tagged(have) != _tagged(choice.model):
            out.append((
                BAD, f"transformation {stem}",
                f"installed on {have or 'no model'}; the model choice gives {choice.model}",
                fix,
            ))
    if out:
        return out
    return [(OK, "transformations", f"{len(wanted)} installed, on the chosen models", "")]


def check_index() -> list[tuple[str, str, str, str]]:
    """The widths of the vectors. Two at once is not a worse search: it is a broken one."""
    try:
        import reindex

        widths = reindex.widths()
    except Exception:  # noqa: BLE001
        return [(WARN, "index", "cannot be read", "")]
    if not widths:
        return [(WARN, "index", "empty: no material loaded yet", "")]
    if len(widths) > 1:
        return [(
            BAD, "index",
            f"mixes {', '.join(f'{n} at {w}' for w, n in sorted(widths.items()))}: "
            "search is broken until there is only one",
            "uv run python e-schooling/tools/reindex.py",
        )]
    width, count = next(iter(widths.items()))
    return [(OK, "index", f"{count} chunks at {width}", "")]


def check_backup() -> list[tuple[str, str, str, str]]:
    """Whether there is a backup, when it was made, and whether anybody has restored it.

    “You have no backup” is exactly what nobody finds out until the day it is
    needed. And a backup nobody has checked does not count as a backup: it is a
    big file.
    """
    import backup

    latest = backup.latest(backup.BACKUPS)
    if not latest:
        return [(WARN, "backup", "there is none",
                 "uv run python e-schooling/tools/backup.py")]
    data = json.loads((latest / "manifest.json").read_text())
    made = str(data.get("made") or "")[:16].replace("T", " ")
    days = 0
    try:
        from datetime import datetime, timezone

        days = (datetime.now(timezone.utc)
                - datetime.fromisoformat(data["made"])).days
    except Exception:  # noqa: BLE001
        pass
    if not data.get("checked"):
        return [(BAD, "backup", f"the latest ({made}) has not been checked",
                 "uv run python e-schooling/tools/backup.py --check")]
    if days > 30:
        return [(WARN, "backup", f"the latest is {days} days old ({made})",
                 "uv run python e-schooling/tools/backup.py")]
    return [(OK, "backup",
             f"{made}, checked, {sum((data.get('counts') or {}).values())} records", "")]


def check_tools() -> list[tuple[str, str, str, str]]:
    """What recordings need, and only recordings."""
    import transcribe

    out = []
    # Who transcribes is not decided here: `transcribe.available()` already knows
    # there are three paths and that one is enough. This file having its own idea
    # of that was having two sources of truth for a single answer — and the one
    # here went stale as soon as the third path appeared.
    missing = transcribe.available()
    if missing and "ffmpeg" not in missing:
        out.append((WARN, "transcription", missing.split("\n")[0], "see .env.example"))
    else:
        how = ("hosted" if transcribe.TRANSCRIBE_URL
               else "MLX, on the GPU" if shutil.which("mlx_whisper")
               else "here, on the GPU" if transcribe._cuda()
               else "here, on the CPU")
        out.append((OK, "transcription", how, ""))

    programs = [
        ("ffmpeg", "reading the audio from a file", "brew install ffmpeg"),
        ("yt-dlp", "downloading audio from YouTube", "brew install yt-dlp"),
    ]
    for program, purpose, how in programs:
        if shutil.which(program):
            out.append((OK, program, "installed", ""))
        else:
            out.append((WARN, program, f"missing; needed for {purpose}", how))
    return out


def check_environment() -> list[tuple[str, str, str, str]]:
    out = []
    if os.environ.get("OPEN_NOTEBOOK_ENCRYPTION_KEY"):
        out.append((OK, "OPEN_NOTEBOOK_ENCRYPTION_KEY", "set", ""))
    else:
        out.append((BAD, "OPEN_NOTEBOOK_ENCRYPTION_KEY", "not set: the credentials "
                    "cannot be decrypted", "copy it from .env.example and give it a value"))
    root = os.environ.get("ESCHOOLING_MATERIAL_ROOT", "")
    if not root:
        out.append((WARN, "ESCHOOLING_MATERIAL_ROOT", "not set: reading a folder "
                    "from the product is switched off", "optional; see .env.example"))
    elif not Path(root).expanduser().is_dir():
        out.append((BAD, "ESCHOOLING_MATERIAL_ROOT", f"{root} does not exist",
                    "point it at a folder that exists, or remove it"))
    else:
        out.append((OK, "ESCHOOLING_MATERIAL_ROOT", root, ""))
    return out


def check_all() -> list[tuple[str, str, str, str]]:
    """Everything, in dependency order. Each block shielded from the one before."""
    out: list[tuple[str, str, str, str]] = []
    out += check_services()
    for block in (check_environment, check_schema, check_tier, check_transformations,
                  check_embedding_default, check_ollama_credential, check_models,
                  check_context_window, check_gpu, check_index, check_backup,
                  check_tools):
        try:
            out += block()
        except SystemExit as e:
            # A tool refusing (a broken override file, most likely) is a finding,
            # and it must not end the report before the other checks.
            out.append((BAD, block.__name__, f"refused: {e}"[:160], ""))
        except Exception as e:  # noqa: BLE001 - one broken check does not hide the others
            out.append((WARN, block.__name__, f"could not check: {type(e).__name__}: {e}"[:110], ""))
    return out


def main() -> int:
    marks = {OK: "ok  ", WARN: "?   ", BAD: "BAD "}
    results = check_all()
    for state, name, detail, fix in results:
        print(f"  {marks[state]}{name:34} {detail}")
        if fix and state != OK:
            print(f"        -> {fix}")
    failing = sum(1 for e, *_ in results if e == BAD)
    print(f"\n{len(results)} checks, {failing} failing")
    return 1 if failing else 0


if __name__ == "__main__":
    sys.exit(main())
