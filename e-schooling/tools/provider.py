"""Switching tier or provider, and switching back, with one command.

Switching is not a code change: it is a credential, some model rows, and this
machine's model override file, untracked by git.

Doing it by hand is a dozen steps in four different places, and the last one —
going back — gets done exactly when something is going wrong and nobody has the
head for a dozen steps.

**That is why this exists, and why going back is one command:** `--tier free`.

A tier is a preset in `e-schooling/tiers/` (ADR 037): the model and the
parameters of every prompt, plus what a switch needs to set it up. `--tier`
does, in this order, and checks everything it can before it changes anything:

  1. **Local tier:** Ollama has to answer and have every model the tier names,
     and the default embedding model has to be unset or already the tier's.
     Then the Ollama credential (created through the API if missing, or pointed
     at `ESCHOOLING_OLLAMA_URL` when its address does not answer from here), the
     models registered through that credential, linked to it with the 32,768
     window, and the default embedding model set if none was. That is the whole
     setup a fresh database such as LIVE needs.
  2. **Hosted tier:** what leaves the machine is printed first, from the preset.
     The key has to be in the environment and `--confirm-hosted` given, or
     nothing changes. Then the credential and the model rows, through the API.
  3. The override file, written from the preset (`model_choice.write_tier`).
     The tracked prompt headers are never written, so a switch leaves
     `git status` clean.
  4. Reinstalling the transformations, which is what makes generation use it.
  5. `ESCHOOLING_LLM_PROVIDER` in the `.env`, because with it at “local” on a
     hosted tier `gpu.make_sure()` and `context_window.fits()` would run against
     a machine that has no Ollama. It is the step that gets forgotten, so the
     tool does it rather than a note in a document.

`--to local` is `--tier free`. `--to hosted` is still the P3 switch, the same
gpt-oss-20b weights on Groq or DeepInfra rather than a tier, and it asks for
`--confirm-hosted` too: every path that sends a family's material out asks.

**The key is never passed as an argument.** An argument stays in the shell
history; an environment variable does not. And it is never printed, not even
truncated.

Usage:
    provider.py --show
    provider.py --tier free
    provider.py --tier medium --confirm-hosted
    provider.py --tier /app/data/pro.local.json --confirm-hosted
    provider.py --to local
    provider.py --to hosted --provider groq --confirm-hosted
"""

from __future__ import annotations

import argparse
import os
import sys
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import context_window  # noqa: E402
import model_choice  # noqa: E402
import onclient  # noqa: E402
import settings  # noqa: E402
import transformations  # noqa: E402
from migrate import rows  # noqa: E402

ENV = settings.CODE_ROOT / ".env"

#: The free tier's model. The committed prompt headers name it, so a clone with
#: no override file runs it; a test keeps the headers, the free preset and this
#: in agreement.
LOCAL_MODEL = "gemma4:26b-a4b-it-qat"

#: How a prompt whose header names no model, and that nothing overrides, is shown.
NO_MODEL = "(no model named)"

#: The credential this tool creates for Ollama, and the one it prefers when a
#: database has more than one.
OLLAMA_CREDENTIAL = "eSchooling (ollama)"

GO_BACK = "uv run --env-file .env python e-schooling/tools/provider.py --tier free"

#: The hosted providers of the P3 switch (`--to hosted`). `groq` is first-class
#: in the inherited registry; `openai_compatible` serves any other provider that
#: speaks OpenAI — DeepInfra, Together — and only needs its `base_url`.
#:
#: Each one's model is **gpt-oss-20b, the weights P3 ran locally**, not a better
#: one. That was the whole idea of that step: same weights, so the quality should
#: not move and `quality.py` can prove it. Moving to a better model is a tier.
HOSTED: dict[str, dict[str, str | None]] = {
    "groq": {
        "key_env": "GROQ_API_KEY",
        "model": "openai/gpt-oss-20b",
        "base_url": None,
        "where": "https://console.groq.com/keys",
    },
    "deepinfra": {
        "key_env": "DEEPINFRA_API_KEY",
        "model": "openai/gpt-oss-20b",
        "base_url": "https://api.deepinfra.com/v1/openai",
        "provider": "openai_compatible",
        "where": "https://deepinfra.com/dash/api_keys",
    },
}


def _tagged(name: str) -> str:
    """Ollama lists an untagged model as `name:latest`."""
    return name if ":" in name else f"{name}:latest"


# ------------------------------------------------------------------- showing


def tier_line() -> str:
    """Which tier this machine runs, in one line."""
    path = model_choice.overrides_path()
    overrides = model_choice.load(path, known=model_choice.stems())
    if overrides.tier:
        tier = overrides.tier
        return f"{tier.name} ({tier.provider}; evidence: {tier.evidence})"
    if path.exists():
        return "none: a hand-written override file"
    return "none: the prompt headers' models, with the product's default parameters"


def show_models(chosen: dict[str, model_choice.Choice]) -> None:
    """The tier, the model the prompts ask for, where it comes from, the
    parameters of each prompt, and a loud warning when they do not all ask for
    the same model."""
    models = sorted({c.model or NO_MODEL for c in chosen.values()})
    counts = Counter(c.source for c in chosen.values())
    sources = ", ".join(
        f"{source}: {counts[source]}" for source in model_choice.SOURCES if counts[source]
    )
    path = model_choice.overrides_path()
    print(f"tier                    = {tier_line()}")
    print(f"prompts                 = {len(chosen)}, asking for {', '.join(models)}")
    print(f"models from             = {sources}")
    print(f"override file           = {path}{'' if path.exists() else ' (absent)'}")
    if any(c.params for c in chosen.values()):
        print("parameters              = per prompt:")
        for stem, choice in chosen.items():
            print(f"  {stem:22}= {model_choice.describe(choice.params)}")
    if len(models) > 1:
        # The half-and-half state: some prompts on one model and some on another.
        # Said loudly, because the material would come from two different models
        # and nothing downstream would show it.
        for stem, choice in chosen.items():
            print(f"  {stem:22}= {choice.model or NO_MODEL} ({choice.source})")
        print("\n  WARNING: the prompts do not all ask for the same model. The material")
        print("  would come from different models and nothing would say so. Unless that")
        print("  is on purpose, check the override file and `git diff e-schooling/prompts`.")


def show() -> int:
    print(f"ESCHOOLING_LLM_PROVIDER = {os.environ.get('ESCHOOLING_LLM_PROVIDER') or 'local (not set)'}")
    show_models(model_choice.choices())
    for c in rows("SELECT name, provider FROM credential;"):
        print(f"credential              = {c['name']} ({c['provider']})")
    installed = {t["name"]: t.get("model_id") for t in onclient.get("/api/transformations")}
    names = {str(m["id"]): m["name"] for m in rows("SELECT id, name FROM model;")}
    using = sorted({names.get(str(v), "?") for v in installed.values() if v})
    print(f"transformations         = {len(installed)} installed, using {', '.join(using)}")
    return 0


# ----------------------------------------------------- the P3 switch (--to)


def credential_for(name: str, spec: dict[str, str | None]) -> str:
    """This provider's credential, created if it is not there. Idempotent."""
    provider = str(spec.get("provider") or name)
    for c in rows("SELECT id, name, provider FROM credential;"):
        if c["provider"] == provider and c["name"] == f"eSchooling ({name})":
            return str(c["id"])

    key = os.environ.get(str(spec["key_env"]), "").strip()
    if not key:
        raise SystemExit(
            f"{spec['key_env']} is missing. Get it at {spec['where']} and put it in\n"
            f"  this repository's .env, not here:\n"
            f"      echo '{spec['key_env']}=…' >> .env\n"
            "  Passed as an argument, it stays in the shell history,\n"
            "  and it never leaves."
        )

    body: dict = {
        "name": f"eSchooling ({name})",
        "provider": provider,
        "modalities": ["language"],
        "api_key": key,
    }
    if spec.get("base_url"):
        body["base_url"] = spec["base_url"]
    created = onclient.post("/api/credentials", body)
    print(f"  credential created: {created['name']}")
    return str(created["id"])


def model_for(model_name: str, provider: str, credential: str) -> None:
    for m in rows("SELECT name FROM model;"):
        if m["name"] == model_name:
            return
    onclient.post("/api/models", {
        "name": model_name, "provider": provider,
        "type": "language", "credential": credential,
    })
    print(f"  model registered: {model_name}")


def write_env(value: str, path: Path | None = None) -> None:
    """`ESCHOOLING_LLM_PROVIDER` in the `.env`, with a copy of what was there.

    The tool edits the `.env` rather than telling somebody to edit it because it
    is the step that gets forgotten, and forgetting it leaves the Ollama checks
    running against a provider that is not Ollama.
    """
    env = path or ENV
    if not env.exists():
        print("  warning: there is no .env; set ESCHOOLING_LLM_PROVIDER by hand")
        return
    lines = env.read_text(encoding="utf-8").split("\n")
    replaced = False
    for i, line in enumerate(lines):
        if line.startswith("ESCHOOLING_LLM_PROVIDER="):
            lines[i] = f"ESCHOOLING_LLM_PROVIDER={value}"
            replaced = True
    if not replaced:
        lines.append(f"ESCHOOLING_LLM_PROVIDER={value}")
    # `with_name`, not `with_suffix`: for a file called `.env` pathlib considers
    # that there is no suffix, and `with_suffix(".env.bak")` would have written
    # `.env.env.bak` — a file with every secret inside and a name the
    # `.gitignore` does not cover. Its own test caught it.
    saved = env.with_name(env.name + ".bak")
    saved.write_text(env.read_text(encoding="utf-8"), encoding="utf-8")
    # It ends in a newline, exactly one. Without it, the next thing somebody
    # appends to the file gets welded onto this line and the resulting variable
    # stops existing without anything saying so: on Windows `Add-Content` pastes
    # the text as it is. It happened — `ESCHOOLING_LLM_PROVIDER=hostedESCHOOLING_EMBED_URL=…`
    # — and the symptom was a tool complaining that something was missing that
    # had just been set.
    env.write_text("\n".join(lines).rstrip("\n") + "\n", encoding="utf-8")
    print(f"  .env: ESCHOOLING_LLM_PROVIDER={value} (copy in .env.bak)")


def switch(target: str, provider: str, confirm_hosted: bool = False) -> int:
    """`--to`: `local` is the free tier; `hosted` is the P3 same-weights switch."""
    if target == "local":
        return apply_tier("free")
    spec = HOSTED.get(provider)
    if not spec:
        raise SystemExit(f"provider “{provider}”; the ones available are: {', '.join(HOSTED)}")
    print(f"\n  This sends the family's material out of the machine, to {provider}:")
    print("    - the input of every document, the student profile block (never a")
    print("      name or access link), the questions typed in Ask, and every")
    print("      document the model writes back.")
    if not confirm_hosted:
        raise SystemExit(
            "nothing was changed. To go ahead, run it again with --confirm-hosted."
        )
    credential = credential_for(provider, spec)
    model_name = str(spec["model"])
    model_for(model_name, str(spec.get("provider") or provider), credential)

    # This machine's choice goes to its override file, never to the tracked
    # prompt headers. Setting a default outside a tier leaves the tier.
    path = model_choice.set_default(model_name)
    print(f"  override file: default = {model_name} ({path})")

    # Reinstalling is what makes the above count: the transformations store the
    # resolved `model_id`, not the name.
    transformations.sync()
    write_env("hosted")

    print()
    show_models(model_choice.choices())
    print()
    print("Done. To check that the material did not get worse:")
    print("  uv run --env-file .env python e-schooling/tools/check_material.py")
    print("and to go back:")
    print(f"  {GO_BACK}")
    return 0


# ------------------------------------------------------------------ tiers


@dataclass(frozen=True)
class LocalPlan:
    """What the checks of a local tier found, before anything is changed."""

    credential: dict | None
    base_url: str
    embedding_set: bool


def ollama_credentials() -> list[dict]:
    """The Ollama credentials, the one this tool creates first."""
    found = onclient.get("/api/credentials?provider=ollama")
    # Filtered here as well as by the API: this list decides which credential
    # gets its address rewritten, and a Groq row slipping in would be repointed
    # at Ollama without anything saying so.
    ollama = [c for c in found if str(c.get("provider") or "").lower() == "ollama"]
    return sorted(ollama, key=lambda c: c.get("name") != OLLAMA_CREDENTIAL)


def model_rows() -> list[dict]:
    listing = onclient.get("/api/models")
    return listing if isinstance(listing, list) else listing.get("models", [])


def check_local(preset: model_choice.Overrides) -> LocalPlan:
    """Everything a local tier needs that can be checked without changing anything."""
    tier = preset.tier
    assert tier is not None and tier.embedding
    credentials = ollama_credentials()
    current = credentials[0] if credentials else None
    base = str(current.get("base_url") or "") if current else ""
    tags = context_window.ollama_tags(base) if base else None
    if tags is None:
        tags = context_window.ollama_tags(settings.OLLAMA)
        if tags is None:
            credential_says = f" at {base}, which the credential names, nor" if base else ""
            raise SystemExit(
                f"Ollama does not answer{credential_says} at {settings.OLLAMA} "
                "(ESCHOOLING_OLLAMA_URL), from here. Start Ollama, or point "
                "ESCHOOLING_OLLAMA_URL at an address this container reaches: from "
                "Docker on this PC that is http://host.docker.internal:11434. "
                "Nothing was changed."
            )
        base = settings.OLLAMA

    wanted = [*preset.models(), tier.embedding]
    missing = [name for name in wanted if _tagged(name) not in tags]
    if missing:
        pulls = "\n".join(f"  ollama pull {name}" for name in missing)
        raise SystemExit(
            f"Ollama at {base} does not have {', '.join(missing)}. Pull them where "
            f"Ollama runs, then run this again:\n{pulls}\nNothing was changed."
        )

    defaults = onclient.get("/api/models/defaults")
    embedding = defaults.get("default_embedding_model")
    if embedding:
        named = {str(m["id"]): str(m.get("name") or "") for m in model_rows()}
        current_name = named.get(str(embedding), "")
        if _tagged(current_name) != _tagged(tier.embedding):
            raise SystemExit(
                f"the default embedding model is {current_name or embedding}, and the "
                f"{tier.name} tier uses {tier.embedding}. It is not changed from here: "
                "every vector in the index was made by the current one, and search "
                "compares a question's vector with those, so a new model finds "
                "nothing until the whole index is rebuilt with it and the thresholds "
                "are calibrated again (reindex.py, document 21 section 5). Nothing "
                "was changed."
            )
    return LocalPlan(current, base, bool(embedding))


def ensure_ollama_credential(plan: LocalPlan) -> tuple[str, bool]:
    """The Ollama credential at an address that answers. (id, whether it changed)."""
    current = plan.credential
    if current is None:
        created = onclient.post("/api/credentials", {
            "name": OLLAMA_CREDENTIAL, "provider": "ollama",
            "modalities": ["language", "embedding"],
            "base_url": plan.base_url, "num_ctx": context_window.WANTED,
        })
        print(f"  credential created: {created['name']} at {plan.base_url}")
        return str(created["id"]), True
    before = current.get("base_url") or "(none)"
    if before != plan.base_url:
        onclient.put(f"/api/credentials/{current['id']}", {"base_url": plan.base_url})
        print(f"  credential {current['name']}: its address does not answer from here")
        print(f"    before: base_url {before}")
        print(f"    after:  base_url {plan.base_url}")
        return str(current["id"]), True
    print(f"  credential {current['name']} at {plan.base_url}: answers")
    return str(current["id"]), False


def register(credential: str, provider: str, names: list[str], model_type: str) -> None:
    """Registers `names` through the credential, which links the new rows to it."""
    if not names:
        return
    answer = onclient.post(f"/api/credentials/{credential}/register-models", {
        "models": [
            {"name": name, "provider": provider, "model_type": model_type} for name in names
        ],
    })
    print(
        f"  {model_type} models {', '.join(names)}: {answer.get('created', 0)} "
        f"registered, {answer.get('existing', 0)} already there"
    )


def set_embedding_default(name: str) -> None:
    found = sorted(
        str(m["id"]) for m in model_rows()
        if m.get("type") == "embedding" and m.get("provider") == "ollama"
        and _tagged(str(m.get("name") or "")) == _tagged(name)
    )
    if not found:
        raise SystemExit(
            f"{name} was registered but no embedding row by that name is listed; set "
            "the default embedding model in the technical panel (port 3000)."
        )
    onclient.put("/api/models/defaults", {"default_embedding_model": found[0]})
    print(f"  default embedding model: {name} (none was set, so vector search found nothing)")


def setup_local(preset: model_choice.Overrides, plan: LocalPlan) -> None:
    tier = preset.tier
    assert tier is not None and tier.embedding
    credential, changed = ensure_ollama_credential(plan)
    wanted = [*preset.models(), tier.embedding]

    # Asked of the API and not of Ollama directly: this is the proof that the
    # api container reaches the credential's address, which is the trap
    # `POST /api/models/sync/ollama` fell into with an unset OLLAMA_API_BASE.
    answer = onclient.post(f"/api/credentials/{credential}/discover", {})
    seen = {_tagged(str(d.get("name") or "")) for d in answer.get("discovered", [])}
    unseen = [name for name in wanted if _tagged(name) not in seen]
    if unseen:
        raise SystemExit(
            f"the API does not see {', '.join(unseen)} through the Ollama credential at "
            f"{plan.base_url}, although this container does. The api container has "
            "to reach that address too; fix that and run this again."
        )
    register(credential, "ollama", preset.models(), "language")
    register(credential, "ollama", [tier.embedding], "embedding")

    done = context_window.set_window(credential, context_window.WANTED, wanted)
    print(f"  window: num_ctx {done['window']} on {credential}")
    for name in done["linked"]:
        print(f"  linked {name} to it")
    if plan.embedding_set:
        print(f"  default embedding model: {tier.embedding}, already set")
    else:
        set_embedding_default(tier.embedding)
    if changed or done["linked"]:
        # Said rather than done: restarting the API from here would take the
        # caller's own service down under them.
        print("  restart the api service so esperanto reads the credential again")


def disclose(tier: model_choice.Tier) -> None:
    """What a hosted tier sends out, printed before anything changes."""
    credential = tier.credential
    print(f"\n  The {tier.name} tier sends this out of the machine, "
          f"through the {credential.provider} provider:")
    for sentence in tier.data_leaves_the_machine:
        print(f"    - {sentence}")
    print(f"  Evidence and cost: {tier.evidence}. Going back is one command:")
    print(f"    {GO_BACK}\n")


def check_hosted(tier: model_choice.Tier, confirm_hosted: bool) -> None:
    key_env = str(tier.credential.key_env)
    if not os.environ.get(key_env, "").strip():
        raise SystemExit(
            f"{key_env} is missing. Get a key at {tier.credential.where} and put it in "
            "the environment this runs in (the .env, or the container's environment), "
            "never on the command line, where it stays in the shell history. "
            "Nothing was changed."
        )
    if not confirm_hosted:
        raise SystemExit(
            "this tier sends the family's material out of the machine, as listed "
            "above. Nothing was changed. To go ahead, run it again with --confirm-hosted."
        )


def setup_hosted(preset: model_choice.Overrides) -> None:
    tier = preset.tier
    assert tier is not None
    credential = tier.credential
    name = f"eSchooling ({tier.name} tier)"
    fields = {
        key: value for key in ("base_url", "endpoint", "api_version")
        if (value := getattr(credential, key))
    }
    listed = onclient.get(f"/api/credentials?provider={credential.provider}")
    existing = [c for c in listed if c.get("name") == name]
    if existing:
        current = existing[0]
        identifier = str(current["id"])
        changed = {k: v for k, v in fields.items() if current.get(k) != v}
        if changed:
            onclient.put(f"/api/credentials/{identifier}", changed)
            for key, value in changed.items():
                print(f"  credential {name}: {key} {current.get(key) or '(none)'} -> {value}")
        else:
            print(f"  credential {name}: already there; its key is kept (replace it in the panel)")
    else:
        created = onclient.post("/api/credentials", {
            "name": name, "provider": credential.provider, "modalities": ["language"],
            "api_key": os.environ[str(credential.key_env)].strip(), **fields,
        })
        identifier = str(created["id"])
        print(f"  credential created: {name}")
    names = preset.models()
    register(identifier, credential.provider, names, "language")
    for linked in context_window.link(identifier, names, provider=credential.provider):
        print(f"  linked {linked} to it")


def replaced(path: Path) -> str | None:
    """What the override file said before, in words, if anything."""
    if not path.exists():
        return None
    before = model_choice.load(path, known=model_choice.stems(), allow_placeholders=True)
    if before.tier:
        return f"tier {before.tier.name}"
    entries = len(before.prompts) + len(set(before.prompt_params) - set(before.prompts))
    return (
        f"a hand-written override file (default {before.default or 'none'}, "
        f"{entries} prompt entries)"
    )


def apply_tier(value: str, confirm_hosted: bool = False) -> int:
    """`--tier`: sets a tier up end to end, checking what it can before changing anything."""
    path, preset = model_choice.load_preset(value)
    tier = preset.tier
    assert tier is not None
    print(f"tier {tier.name} ({tier.provider}), from {path}")
    print(f"  {tier.description}")
    model_choice.refuse_placeholders(preset, path)
    # Read now, so an override file nobody can read stops the switch before the
    # credentials are touched rather than after.
    target = model_choice.overrides_path()
    before = replaced(target)

    if tier.local:
        plan = check_local(preset)
        setup_local(preset, plan)
    else:
        disclose(tier)
        check_hosted(tier, confirm_hosted)
        setup_hosted(preset)

    written = model_choice.write_tier(path, target)
    print(f"  override file: tier {tier.name} ({written})"
          + (f", replacing {before}" if before and before != f"tier {tier.name}" else ""))

    # Reinstalling is what makes the above count: the transformations store the
    # resolved `model_id`, not the name.
    transformations.sync()
    write_env(tier.provider)

    print()
    show()
    print()
    print("Done. To check the installation:")
    print("  uv run --env-file .env python e-schooling/tools/doctor.py")
    print("and to go back:")
    print(f"  {GO_BACK}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    ap.add_argument("--show", action="store_true", help="what is configured now")
    ap.add_argument(
        "--tier", metavar="free|medium|pro|PATH",
        help="a committed tier, or the path of a filled-in copy of one",
    )
    ap.add_argument(
        "--confirm-hosted", action="store_true",
        help="go ahead with a tier or provider that sends material out of the machine",
    )
    ap.add_argument(
        "--to", choices=["local", "hosted"],
        help="local is --tier free; hosted is the P3 switch to gpt-oss-20b elsewhere",
    )
    ap.add_argument("--provider", default="groq", choices=sorted(HOSTED),
                    help="with --to hosted")
    return ap


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.tier and args.to:
        raise SystemExit("--tier or --to, not both")
    if args.tier:
        return apply_tier(args.tier, confirm_hosted=args.confirm_hosted)
    if args.to:
        return switch(args.to, args.provider, confirm_hosted=args.confirm_hosted)
    return show()


if __name__ == "__main__":
    sys.exit(main())
