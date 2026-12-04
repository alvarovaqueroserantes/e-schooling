"""Which model each eSchooling prompt uses, and with which parameters, decided in one place.

Every prompt in `e-schooling/prompts/` names a model in its `model:` header, and
that header is the committed default: the free tier's model, the one a fresh
clone runs. Which model *this machine* uses is a different question, and it used
to be answered by rewriting those headers. Every provider switch dirtied twelve
tracked files and mixed one machine's configuration into the source.

So the answer is layered, and this module is the only place that layers it. For
each prompt, the first of these that says something wins:

  1. its entry under `prompts` in the override file,
  2. the override file's `default`,
  3. its own `model:` header.

The parameters a prompt runs with (`max_tokens`, `temperature`, `reasoning`)
come only from the override file: its `params`, then the prompt entry's own
`params` on top, key by key. The headers carry none, so a clone with no override
file runs the product's defaults.

The override file is local, gitignored and optional. In its plain form:

    {"default": "openai/gpt-oss-20b", "prompts": {"teaching-guide": "<model>"}}

A prompt entry is a model name, or an object with `model`, `params` or both:

    {"default": "gemma4:26b-a4b-it-qat",
     "params": {"reasoning": "off", "max_tokens": 8192},
     "prompts": {"levelled-quiz": {"params": {"reasoning": "on", "max_tokens": 16384}}}}

Every key is optional in a plain file. Prompts are keyed by file stem, not by
their `name:` header, because that name is what keys the transformation rows.
The file lives at `e-schooling/model-overrides.local.json` in the checkout, or
wherever `ESCHOOLING_MODEL_OVERRIDES` points.

**A tier is the same file with its metadata filled in** (ADR 037). The committed
presets in `e-schooling/tiers/` are read with this schema, and `provider.py
--tier` copies one into the override file: `tier`, `description`, `provider`
(`local` or `hosted`), `credential` (what the provider switch needs to create or
check it), `embedding` (local tiers), `evidence` (the document behind it) and
`data_leaves_the_machine` (hosted tiers). A value that only the owner can know,
such as an Azure deployment name, is written as a placeholder between angle
brackets. A preset with one loads, so it can be read and tested, and it is
refused wherever it would be used.

A file that cannot be trusted stops the tool with a message instead of being
skipped: a misspelt prompt stem that silently did nothing would leave material
coming from a model nobody chose, and nothing would say so.

Nothing in this module writes to a prompt file.
"""

from __future__ import annotations

import functools
import json
import os
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).parent))
import models  # noqa: E402
import settings  # noqa: E402

PROMPTS = Path(__file__).parent.parent / "prompts"

#: The committed tier presets, one JSON file per tier.
TIERS = Path(__file__).parent.parent / "tiers"

#: The presets `--tier` accepts by name. Anything else is a path to a copy.
TIER_NAMES = ("free", "medium", "pro")

#: Moves the override file. Read on every call rather than at import, so a tool
#: and the test that drives it always look at the same file.
ENV_VAR = "ESCHOOLING_MODEL_OVERRIDES"

#: Where the override file is when the variable is not set. Gitignored.
CHECKOUT_FILE = settings.CODE_ROOT / "e-schooling" / "model-overrides.local.json"

#: Where a prompt's model came from, in precedence order: the first one wins.
FROM_PROMPT = "override file prompt entry"
FROM_DEFAULT = "override file default"
FROM_HEADER = "prompt header"
SOURCES = (FROM_PROMPT, FROM_DEFAULT, FROM_HEADER)

#: Where a tier's models run.
LOCAL = "local"
HOSTED = "hosted"

#: Every key the file may have. Anything else is a misspelling.
ROUTING_KEYS = ("default", "params", "prompts")
TIER_KEYS = (
    "tier", "description", "provider", "credential", "embedding", "evidence",
    "data_leaves_the_machine",
)
#: What a file needs to be a tier and not a plain override file.
TIER_REQUIRED = ("tier", "description", "provider", "credential", "evidence", "default")

CREDENTIAL_KEYS = ("provider", "base_url", "endpoint", "api_version", "key_env", "where")
ENTRY_KEYS = ("model", "params")
PARAM_KEYS = ("max_tokens", "temperature", "reasoning")

#: The provider names a credential may carry, as `open_notebook/ai/provider_registry.py`
#: declares them. Written out because the tools never import `open_notebook`; a
#: test keeps the two lists equal.
PROVIDERS = (
    "openai", "anthropic", "google", "groq", "mistral", "deepseek", "xai",
    "openrouter", "dashscope", "minimax", "novita", "ppq", "cohere", "voyage",
    "elevenlabs", "deepgram", "ollama", "omlx", "azure", "vertex",
    "openai_compatible", "anthropic_compatible",
)

#: Stage 3A's reasoning rules (`open_notebook/ai/generation.py`, document 23 §1.1).
#: Ollama takes a switch or a level. The OpenAI-style providers and Groq take a
#: level and refuse `on`. Every other provider path refuses the control, so a
#: tier on one of them sets no `reasoning` at all.
THINKING_SWITCH = frozenset({"ollama"})
EFFORT_LEVELS = frozenset(
    {"openai", "azure", "openai_compatible", "deepseek", "xai", "openrouter", "groq"}
)

#: A value the owner has to fill in: text between angle brackets.
PLACEHOLDER = re.compile(r"^<[^<>]+>$")

TIER_NAME = re.compile(r"^[a-z][a-z0-9-]{0,39}$")
ENV_NAME = re.compile(r"^[A-Z][A-Z0-9_]*$")
URL = re.compile(r"^https?://[^\s/]+\S*$")


@dataclass(frozen=True)
class Choice:
    """The model one prompt uses, where that answer came from, and its parameters.

    `params` holds only what the override file sets; empty means the product's
    defaults (8,192 output tokens, the model's temperature, no reasoning control).
    """

    model: str | None
    source: str
    params: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class Credential:
    """What a tier needs from a credential. The key itself is never here: only
    the name of the variable that holds it."""

    provider: str
    base_url: str | None = None
    endpoint: str | None = None
    api_version: str | None = None
    key_env: str | None = None
    where: str | None = None


@dataclass(frozen=True)
class Tier:
    """The metadata that makes an override file a tier."""

    name: str
    description: str
    provider: str
    credential: Credential
    evidence: str
    embedding: str | None = None
    data_leaves_the_machine: tuple[str, ...] = ()

    @property
    def local(self) -> bool:
        return self.provider == LOCAL


@dataclass(frozen=True)
class Overrides:
    """What the override file (or a preset) says, already validated.

    `prompts` maps a stem to the model its entry names; `prompt_params` maps a
    stem to the parameters its entry sets. `placeholders` lists every value
    still to be filled in, as "where: text".
    """

    default: str | None
    prompts: dict[str, str]
    params: dict[str, Any] = field(default_factory=dict)
    prompt_params: dict[str, dict[str, Any]] = field(default_factory=dict)
    tier: Tier | None = None
    placeholders: tuple[str, ...] = ()

    def models(self) -> list[str]:
        """Every model this file names: its default and its prompt entries."""
        named = set(self.prompts.values())
        if self.default:
            named.add(self.default)
        return sorted(named)

    def params_for(self, stem: str) -> dict[str, Any]:
        """The file's parameters with the prompt entry's own on top."""
        return {**self.params, **self.prompt_params.get(stem, {})}


def overrides_path() -> Path:
    """The override file: `ESCHOOLING_MODEL_OVERRIDES` if set, else the checkout's."""
    raw = os.environ.get(ENV_VAR, "").strip()
    return Path(raw).expanduser() if raw else CHECKOUT_FILE


def stems(folder: Path | None = None) -> list[str]:
    """The prompt names the override file may use: the file stems in `folder`."""
    return sorted(p.stem for p in (folder or PROMPTS).glob("*.md"))


def preset_path(value: str | Path) -> Path:
    """A committed preset by name (`free`, `medium`, `pro`), or a path to a copy."""
    if isinstance(value, str) and value in TIER_NAMES:
        return TIERS / f"{value}.json"
    return Path(value).expanduser()


def describe(params: dict[str, Any]) -> str:
    """Parameters in words, in a fixed order: `reasoning on, max_tokens 16384`."""
    if not params:
        return "product defaults"
    order = ("reasoning", "max_tokens", "temperature")
    return ", ".join(f"{key} {params[key]}" for key in order if key in params)


def _model_name(value: object, where: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise SystemExit(
            f"{where} has to be a model name, as a non-empty string, and it is "
            f"{json.dumps(value)}."
        )
    return value.strip()


# --------------------------------------------------------------- validation


class _Reader:
    """Validates one file's content, collecting its placeholders on the way."""

    def __init__(self, where: str, allow_placeholders: bool) -> None:
        self.where = where
        self.allow = allow_placeholders
        self.found: list[str] = []

    def fail(self, message: str) -> SystemExit:
        return SystemExit(f"{self.where}: {message}")

    def placeholder(self, value: str, what: str) -> bool:
        """Whether `value` is a placeholder; refused here unless allowed."""
        if not PLACEHOLDER.match(value):
            return False
        if not self.allow:
            raise self.fail(
                f"{what} is still a placeholder: {value[1:-1]}. Fill it in before "
                "this file is used."
            )
        self.found.append(f"{what}: {value[1:-1]}")
        return True

    def text(self, value: object, what: str) -> str:
        if not isinstance(value, str) or not value.strip():
            raise self.fail(
                f"{what} has to be a non-empty string, and it is {json.dumps(value)}."
            )
        return value.strip()

    def model(self, value: object, what: str) -> str:
        name = _model_name(value, f"{self.where}: {what}")
        self.placeholder(name, what)
        return name

    def url(self, value: object, what: str) -> str:
        text = self.text(value, what)
        if not self.placeholder(text, what) and not URL.match(text):
            raise self.fail(f"{what} has to be an http(s) URL, not “{text}”.")
        return text

    def params(self, value: object, what: str) -> dict[str, Any]:
        if not isinstance(value, dict):
            raise self.fail(
                f"{what} has to be an object of {', '.join(PARAM_KEYS)}, like "
                '{"reasoning": "off", "max_tokens": 8192}.'
            )
        unknown = sorted(set(value) - set(PARAM_KEYS))
        if unknown:
            raise self.fail(
                f"{what} has keys this does not read: {', '.join(unknown)}. Only "
                f"{', '.join(PARAM_KEYS)} mean anything."
            )
        for key in PARAM_KEYS:
            if key in value and value[key] is None:
                raise self.fail(f"{what}: {key} cannot be null; leave it out instead.")
        reasoning = value.get("reasoning")
        if reasoning is not None and not isinstance(reasoning, str):
            raise self.fail(f'{what}: reasoning has to be a string, like "off".')
        try:
            checked = models._checked_parameters(
                value.get("max_tokens"), value.get("temperature"), reasoning
            )
        except SystemExit as e:
            raise self.fail(f"{what}: {e}") from e
        return {k: v for k, v in checked.items() if k in value}


def _read(path: Path) -> object:
    try:
        # `utf-8-sig` because Windows PowerShell 5 writes a byte-order mark, and
        # `json` refuses a file that starts with one.
        return json.loads(path.read_text(encoding="utf-8-sig"))
    except (UnicodeDecodeError, json.JSONDecodeError) as e:
        raise SystemExit(
            f"{path} is not valid JSON in UTF-8 ({e}). Fix it, or delete it to "
            "go back to the models the prompt headers name."
        ) from e


def _credential(reader: _Reader, value: object) -> Credential:
    if not isinstance(value, dict):
        raise reader.fail(
            '"credential" has to be an object, like {"provider": "ollama"}.'
        )
    unknown = sorted(set(value) - set(CREDENTIAL_KEYS))
    if unknown:
        raise reader.fail(
            f'"credential" has keys this does not read: {", ".join(unknown)}. Only '
            f"{', '.join(CREDENTIAL_KEYS)} mean anything."
        )
    provider = reader.text(value.get("provider"), '"credential.provider"')
    if provider not in PROVIDERS:
        raise reader.fail(
            f'"credential.provider" “{provider}” is not a provider the inherited API '
            f"knows: {', '.join(PROVIDERS)}."
        )
    found: dict[str, str | None] = {}
    for key in ("base_url", "endpoint"):
        if key in value:
            found[key] = reader.url(value[key], f'"credential.{key}"')
    if "api_version" in value:
        text = reader.text(value["api_version"], '"credential.api_version"')
        reader.placeholder(text, '"credential.api_version"')
        found["api_version"] = text
    if "key_env" in value:
        name = reader.text(value["key_env"], '"credential.key_env"')
        if not ENV_NAME.match(name):
            raise reader.fail(
                f'"credential.key_env" names the variable that holds the key, like '
                f"FIREWORKS_API_KEY, not “{name}”. The key itself never goes in a file."
            )
        found["key_env"] = name
    if "where" in value:
        where = reader.text(value["where"], '"credential.where"')
        if not where.startswith("https://"):
            raise reader.fail(f'"credential.where" has to be an https URL, not “{where}”.')
        found["where"] = where
    return Credential(provider=provider, **found)


def _tier(reader: _Reader, data: dict) -> Tier | None:
    present = [key for key in TIER_KEYS if key in data]
    if not present:
        return None
    missing = [key for key in TIER_REQUIRED if key not in data]
    if missing:
        raise reader.fail(
            f"it has tier metadata ({', '.join(present)}) but not "
            f"{', '.join(missing)}. A tier names every one of "
            f"{', '.join(TIER_REQUIRED)}; a plain override file has none of them."
        )
    name = reader.text(data["tier"], '"tier"')
    if not TIER_NAME.match(name):
        raise reader.fail(f'"tier" has to be a lowercase name like "free", not “{name}”.')
    description = reader.text(data["description"], '"description"')
    where = reader.text(data["provider"], '"provider"')
    if where not in (LOCAL, HOSTED):
        raise reader.fail(f'"provider" is "{LOCAL}" or "{HOSTED}", not “{where}”.')
    credential = _credential(reader, data["credential"])
    evidence = reader.text(data["evidence"], '"evidence"')
    if evidence.startswith(("/", "\\")) or ".." in Path(evidence).parts:
        raise reader.fail(f'"evidence" is a path inside the repository, not “{evidence}”.')

    leaving = data.get("data_leaves_the_machine", [])
    if not isinstance(leaving, list):
        raise reader.fail('"data_leaves_the_machine" has to be a list of sentences.')
    sentences = tuple(
        reader.text(item, f'"data_leaves_the_machine" item {i}')
        for i, item in enumerate(leaving, 1)
    )
    embedding = None
    if where == LOCAL:
        if credential.provider != "ollama":
            raise reader.fail(
                f'a local tier runs on Ollama, so "credential.provider" is "ollama", '
                f"not “{credential.provider}”."
            )
        if credential.key_env:
            raise reader.fail('a local tier has no key, so "credential.key_env" does not belong.')
        if sentences:
            raise reader.fail(
                'a local tier sends nothing out, so "data_leaves_the_machine" is empty.'
            )
        if "embedding" not in data:
            raise reader.fail(
                'a local tier names its "embedding" model, which vector search needs.'
            )
        embedding = reader.model(data["embedding"], '"embedding"')
    else:
        if credential.provider == "ollama":
            raise reader.fail('a hosted tier cannot run on the "ollama" provider.')
        if not credential.key_env or not credential.where:
            raise reader.fail(
                'a hosted tier names "credential.key_env" (the variable that holds '
                'the key) and "credential.where" (where to get one).'
            )
        if not sentences:
            raise reader.fail(
                'a hosted tier says in "data_leaves_the_machine" what it sends out, '
                "in plain words, so the switch can show it before anything changes."
            )
        if "embedding" in data:
            raise reader.fail(
                'a hosted tier does not move the embeddings: where they go is '
                "ESCHOOLING_EMBED_URL's decision, so \"embedding\" does not belong."
            )
    return Tier(
        name=name, description=description, provider=where, credential=credential,
        evidence=evidence, embedding=embedding, data_leaves_the_machine=sentences,
    )


def _check_reasoning(reader: _Reader, tier: Tier, params: dict[str, Any], what: str) -> None:
    """Stage 3A's rules, checked where the provider is known."""
    reasoning = params.get("reasoning")
    if reasoning is None:
        return
    provider = tier.credential.provider
    if provider in THINKING_SWITCH:
        return
    if provider in EFFORT_LEVELS:
        if reasoning == "on":
            raise reader.fail(
                f"{what}: {provider} takes a reasoning level (off, low, medium, high…), "
                "not “on”."
            )
        return
    raise reader.fail(
        f"{what}: the {provider} path refuses any reasoning control, so leave "
        "“reasoning” out for this tier."
    )


def parse(data: object, where: str, known: list[str] | None = None,
          allow_placeholders: bool = False) -> Overrides:
    """Validates the content of an override file or a preset. `where` names it."""
    reader = _Reader(where, allow_placeholders)
    if not isinstance(data, dict):
        raise reader.fail('it has to be a JSON object, like {"default": "<model>"}.')
    unknown = sorted(set(data) - set(ROUTING_KEYS) - set(TIER_KEYS))
    if unknown:
        raise SystemExit(
            f'{where} has keys this does not read: {", ".join(unknown)}. Only '
            f"{', '.join(ROUTING_KEYS + TIER_KEYS)} mean anything, and a misspelt "
            "key would otherwise be ignored in silence."
        )

    default = None
    if "default" in data:
        default = reader.model(data["default"], '"default"')
    params = reader.params(data["params"], '"params"') if "params" in data else {}

    entries = data.get("prompts", {})
    if not isinstance(entries, dict):
        raise reader.fail(
            '"prompts" has to be an object from prompt file stem to a model name or '
            'to {"model": ..., "params": ...}, like {"teaching-guide": "<model>"}.'
        )
    prompts: dict[str, str] = {}
    prompt_params: dict[str, dict[str, Any]] = {}
    for stem, entry in entries.items():
        what = f'the "prompts" entry "{stem}"'
        if isinstance(entry, dict):
            extra = sorted(set(entry) - set(ENTRY_KEYS))
            if extra or not entry:
                raise reader.fail(
                    f"{what} has to name a model, parameters or both "
                    f'({", ".join(ENTRY_KEYS)})'
                    + (f", and it has {', '.join(extra)}." if extra else ".")
                )
            if "model" in entry:
                prompts[stem] = reader.model(entry["model"], what)
            if "params" in entry:
                prompt_params[stem] = reader.params(entry["params"], f"{what} params")
        else:
            prompts[stem] = reader.model(entry, what)
    if known is not None:
        stray = sorted(set(entries) - set(known))
        if stray:
            raise SystemExit(
                f"{where} names prompts that do not exist: {', '.join(stray)}. "
                f"Entries are file stems without `.md`: {', '.join(known)}."
            )

    tier = _tier(reader, data)
    if tier:
        _check_reasoning(reader, tier, params, '"params"')
        for stem, own in prompt_params.items():
            _check_reasoning(reader, tier, own, f'the "prompts" entry "{stem}" params')
    return Overrides(default, prompts, params, prompt_params, tier, tuple(reader.found))


def load(path: Path | None = None, known: list[str] | None = None,
         allow_placeholders: bool = False) -> Overrides:
    """The override file, validated. A file that does not exist overrides nothing.

    `known` is the list of prompt stems an entry may name; without it the entries
    are not checked against any folder. A placeholder is refused unless
    `allow_placeholders`, because a model called “<fill in…>” can never run.
    """
    path = path or overrides_path()
    if not path.exists():
        return Overrides(None, {})
    return parse(_read(path), str(path), known, allow_placeholders)


def load_preset(value: str | Path, folder: Path | None = None) -> tuple[Path, Overrides]:
    """A tier preset, validated, placeholders allowed. Refused if it is not a tier."""
    path = preset_path(value)
    if not path.exists():
        raise SystemExit(
            f"there is no preset {path}. The committed ones are "
            f"{', '.join(TIER_NAMES)}; anything else is the path of a copy of one."
        )
    preset = load(path, known=stems(folder), allow_placeholders=True)
    if preset.tier is None:
        raise SystemExit(
            f"{path} is a plain override file, not a tier: it has no "
            f"{', '.join(TIER_REQUIRED[:-1])}."
        )
    return path, preset


def refuse_placeholders(preset: Overrides, path: Path) -> None:
    """Stops a switch to a preset that still has values only the owner can know."""
    if not preset.placeholders:
        return
    listed = "\n".join(f"  - {item}" for item in preset.placeholders)
    raise SystemExit(
        f"{path} is not ready: fill in\n{listed}\n"
        "Copy it to a file outside git (next to the override file, for example), "
        "fill those in, and pass that file's path to --tier. Nothing was changed."
    )


def header(path: Path) -> str | None:
    """The committed default for one prompt: its `model:` header, if it has one."""
    # Imported here and not at the top because `transformations` imports this
    # module. It is still the one reader of the prompt format, on purpose.
    from transformations import read_prompt

    model = read_prompt(path).get("model")
    if model is not None and not isinstance(model, str):
        raise SystemExit(f"{path.name}: the model: header has to be a string.")
    return model or None


@functools.lru_cache(maxsize=8)
def _names(folder: Path) -> dict[str, str]:
    from transformations import read_prompt

    return {str(read_prompt(p)["name"]): p.stem for p in sorted(folder.glob("*.md"))}


def stem_for_name(name: str, folder: Path | None = None) -> str | None:
    """The file stem of the prompt whose `name:` header is `name`, if any.

    Cached per folder: the prompts only change with the code, and this runs on
    every generation.
    """
    return _names(folder or PROMPTS).get(name)


def names(folder: Path | None = None) -> dict[str, str]:
    """Every prompt's `name:` header, keyed by file stem."""
    return {stem: name for name, stem in _names(folder or PROMPTS).items()}


def choices(folder: Path | None = None, path: Path | None = None) -> dict[str, Choice]:
    """The model and parameters every prompt in `folder` uses, keyed by file stem."""
    files = sorted((folder or PROMPTS).glob("*.md"))
    overrides = load(path, known=stems(folder))
    found = {}
    for file in files:
        # Read even when overridden, so a broken prompt file is reported the same
        # way whatever this machine happens to override.
        committed = header(file)
        params = overrides.params_for(file.stem)
        if file.stem in overrides.prompts:
            found[file.stem] = Choice(overrides.prompts[file.stem], FROM_PROMPT, params)
        elif overrides.default:
            found[file.stem] = Choice(overrides.default, FROM_DEFAULT, params)
        else:
            found[file.stem] = Choice(committed, FROM_HEADER, params)
    return found


def _write(content: dict[str, Any], path: Path) -> None:
    text = json.dumps(content, indent=2, ensure_ascii=False) + "\n"
    path.write_text(text, encoding="utf-8")


def set_default(
    model: str | None, path: Path | None = None, folder: Path | None = None
) -> Path:
    """Sets this machine's default model, or removes it with None. Returns the file.

    Per-prompt entries and parameters written by hand are kept: a provider switch
    has no business deleting them. A tier is different: its entries and
    parameters belong to that tier, so setting a default outside it leaves the
    tier altogether. When nothing is left the file itself goes, so going back to
    the headers leaves nothing behind.

    The current file is validated before anything is written, so a malformed one
    is reported rather than replaced.
    """
    path = path or overrides_path()
    current = load(path, known=stems(folder))
    raw = _read(path) if path.exists() else {}
    content: dict[str, Any] = {}
    if model is not None:
        content["default"] = _model_name(model, "The default model")
    if current.tier is None and isinstance(raw, dict):
        for key in ("params", "prompts"):
            if raw.get(key):
                content[key] = raw[key]
    if content:
        _write(content, path)
    elif path.exists():
        path.unlink()
    return path


def write_tier(preset: Path, path: Path | None = None, folder: Path | None = None) -> Path:
    """Makes a preset this machine's override file, as it is. Returns the file.

    Validated twice over before anything is written: the preset must be a tier
    with no placeholder left, and the file being replaced must be readable, so a
    malformed one is reported rather than overwritten.
    """
    path = path or overrides_path()
    data = _read(preset)
    parsed = parse(data, str(preset), known=stems(folder))
    if parsed.tier is None:
        raise SystemExit(f"{preset} is not a tier, so it is not written as one.")
    load(path, known=stems(folder), allow_placeholders=True)
    assert isinstance(data, dict)
    _write(data, path)
    return path
