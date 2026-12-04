"""The tier presets, and the schema that makes an override file a tier.

A tier is data (ADR 037): the model and the parameters of every prompt, and
what a switch needs to set it up. Data nobody runs drifts from the evidence it
was written from, so these tests hold the presets to that evidence:

  * **the free tier is document 24 §6, exactly**, prompt by prompt;
  * **the committed default is the free tier's model**: the prompt headers, the
    free preset and `provider.LOCAL_MODEL` name the same one;
  * **the hosted tiers say what leaves the machine**, respect the reasoning
    rules of their provider path, and keep every value only the owner can know
    as a placeholder that loads and is refused wherever it would be used;
  * **the schema refuses what it does not understand**, with the file named.
"""

import json
import re
from pathlib import Path

import model_choice
import provider
import pytest
import settings
from model_choice import FROM_DEFAULT, Choice

GEMMA = "gemma4:26b-a4b-it-qat"
REAL_PROMPTS = model_choice.PROMPTS

#: Document 24 §6, the approved free-tier routing, transcribed by hand from the
#: table and not from the preset: the point is to compare the two.
DOCUMENT_24 = {
    "teaching-guide": ("on", 8192),
    "debate": ("on", 8192),
    "levelled-quiz": ("on", 16384),
    "family-lesson": ("on", 12288),
    "educational-story": ("off", 8192),
    "narration": ("off", 8192),
    "activity": ("off", 8192),
    "timeline": ("off", 8192),
    "curriculum-sequencer": ("off", 8192),
    "grounded-answer": ("off", 8192),
    "search-terms": ("off", 8192),
    "subject-namer": ("off", 8192),
    # Added after document 24 with the learning brief (ADR 038): short
    # structured answers, on the free tier's defaults.
    "learning-consultant": ("off", 8192),
    "learning-brief": ("off", 8192),
    # Source fit is new after the original twelve-task bake-off and uses the
    # free tier defaults until it has its own measured comparison.
    "source-fit": ("off", 8192),
}


# -------------------------------------------------------- the committed presets


@pytest.mark.parametrize("name", model_choice.TIER_NAMES)
def test_every_committed_preset_loads_as_the_tier_its_file_is_named_after(name):
    path, preset = model_choice.load_preset(name)
    assert path == model_choice.TIERS / f"{name}.json"
    assert preset.tier is not None and preset.tier.name == name
    assert (settings.CODE_ROOT / preset.tier.evidence).is_file()


def test_there_are_exactly_the_three_tiers_the_switch_knows():
    assert sorted(p.stem for p in model_choice.TIERS.glob("*.json")) == sorted(model_choice.TIER_NAMES)


def test_the_free_tier_is_document_24_section_6_exactly():
    chosen = model_choice.choices(path=model_choice.preset_path("free"))
    assert set(chosen) == set(DOCUMENT_24), "a prompt was added or removed: route it in document 24 and free.json"
    for stem, (reasoning, max_tokens) in DOCUMENT_24.items():
        assert chosen[stem] == Choice(GEMMA, FROM_DEFAULT, {"reasoning": reasoning, "max_tokens": max_tokens}), stem


def test_the_free_tier_is_local_with_its_embedding_model_and_nothing_leaves():
    _, preset = model_choice.load_preset("free")
    tier = preset.tier
    assert tier.local and tier.credential.provider == "ollama"
    assert tier.embedding == "bge-m3:latest"
    assert tier.data_leaves_the_machine == ()
    assert preset.placeholders == ()
    assert tier.evidence == "e-schooling/24-model-bakeoff-2026-09.md"


def test_the_committed_default_is_the_free_tiers_model():
    """A clone with no override file starts on the free tier's model."""
    _, free = model_choice.load_preset("free")
    assert free.default == provider.LOCAL_MODEL == GEMMA
    headers = {p.stem: model_choice.header(p) for p in sorted(REAL_PROMPTS.glob("*.md"))}
    assert set(headers.values()) == {GEMMA}, headers


@pytest.mark.parametrize(
    ("name", "provider_path", "key_env"),
    [("medium", "openai_compatible", "FIREWORKS_API_KEY"), ("pro", "azure", "AZURE_OPENAI_API_KEY")],
)
def test_the_hosted_presets_say_what_leaves_and_where_to_get_a_key(name, provider_path, key_env):
    _, preset = model_choice.load_preset(name)
    tier = preset.tier
    assert tier.provider == model_choice.HOSTED and not tier.local
    assert tier.credential.provider == provider_path
    assert tier.credential.key_env == key_env
    assert tier.credential.where.startswith("https://")
    assert tier.embedding is None
    assert len(tier.data_leaves_the_machine) >= 4
    said = " ".join(tier.data_leaves_the_machine)
    assert "profile" in said and "name" in said
    assert tier.evidence == "e-schooling/21-model-landscape-2026-09.md"
    # OpenAI-style paths take a level: never "on".
    assert preset.params.get("reasoning") != "on"


def test_every_value_only_the_owner_knows_is_a_placeholder_and_the_switch_refuses_it():
    medium_path, medium = model_choice.load_preset("medium")
    assert {item.split(":")[0] for item in medium.placeholders} == {'"default"', '"credential.base_url"'}
    pro_path, pro = model_choice.load_preset("pro")
    assert {item.split(":")[0] for item in pro.placeholders} == {
        '"default"', '"credential.endpoint"', '"credential.api_version"',
    }
    with pytest.raises(SystemExit) as why:
        model_choice.refuse_placeholders(pro, pro_path)
    message = str(why.value)
    assert "fill in your Azure deployment name" in message
    assert "Nothing was changed" in message


def test_a_preset_with_placeholders_cannot_be_run_or_written(tmp_path):
    with pytest.raises(SystemExit) as why:
        model_choice.choices(path=model_choice.preset_path("medium"))
    assert "placeholder" in str(why.value)
    with pytest.raises(SystemExit):
        model_choice.write_tier(model_choice.preset_path("pro"), tmp_path / "overrides.local.json")
    assert not (tmp_path / "overrides.local.json").exists()


def test_the_provider_names_are_the_inherited_registrys():
    registry = pytest.importorskip("open_notebook.ai.provider_registry")
    assert set(model_choice.PROVIDERS) == set(registry.PROVIDERS)


def test_the_anthropic_alternative_in_document_25_is_a_valid_tier():
    """The pro tier's documented alternative, checked so the document cannot rot."""
    doc = (settings.CODE_ROOT / "e-schooling" / "25-model-tiers.md").read_text(encoding="utf-8")
    block = re.search(r"<!-- pro-anthropic -->\s*```json\n(.*?)```", doc, re.DOTALL)
    assert block, "document 25 lost the Claude Opus 5 preset"
    preset = model_choice.parse(
        json.loads(block.group(1)), "document 25", known=model_choice.stems(), allow_placeholders=True
    )
    assert preset.tier.credential.provider == "anthropic"
    assert "reasoning" not in preset.params
    assert preset.placeholders


# ------------------------------------------------------------ the tier schema


def tier(**changes) -> dict:
    """A valid hosted tier, with `changes` applied (None removes a key)."""
    content = {
        "tier": "medium",
        "description": "A hosted tier for the tests.",
        "provider": "hosted",
        "credential": {
            "provider": "openai_compatible", "base_url": "https://api.example/v1",
            "key_env": "EXAMPLE_API_KEY", "where": "https://example.com/keys",
        },
        "evidence": "e-schooling/21-model-landscape-2026-09.md",
        "data_leaves_the_machine": ["The material."],
        "default": "example/model",
        "params": {"reasoning": "low", "max_tokens": 8192},
    }
    for key, value in changes.items():
        if value is None:
            content.pop(key, None)
        else:
            content[key] = value
    return content


def local(**changes) -> dict:
    content = tier(provider="local", credential={"provider": "ollama"},
                   embedding="bge-m3:latest", data_leaves_the_machine=[],
                   default=GEMMA, params={"reasoning": "on"})
    content.update({k: v for k, v in changes.items() if v is not None})
    for key in [k for k, v in changes.items() if v is None]:
        content.pop(key, None)
    return content


def parse(content, placeholders=False):
    return model_choice.parse(content, "the-tier.json", known=model_choice.stems(), allow_placeholders=placeholders)


def test_a_valid_hosted_and_a_valid_local_tier_parse():
    assert parse(tier()).tier.credential.key_env == "EXAMPLE_API_KEY"
    assert parse(local()).tier.embedding == "bge-m3:latest"


@pytest.mark.parametrize(
    ("content", "said"),
    [
        (tier(description=None), "not description"),
        (tier(default=None), "not default"),
        (tier(tier="Medium Tier"), '"tier" has to be a lowercase name'),
        (tier(provider="cloud"), '"provider" is "local" or "hosted"'),
        (tier(evidence="/etc/passwd"), '"evidence" is a path inside the repository'),
        (tier(credential={"provider": "openai_compatible", "key_env": "K", "where": "https://x", "api_key": "sk-1"}), "api_key"),
        (tier(credential={"provider": "fireworks", "key_env": "K", "where": "https://x"}), "not a provider"),
        (tier(credential={"provider": "openai_compatible", "key_env": "sk-live-123", "where": "https://x"}), "names the variable"),
        (tier(credential={"provider": "openai_compatible", "key_env": "K", "where": "http://x"}), "https URL"),
        (tier(credential={"provider": "openai_compatible", "key_env": "K", "where": "https://x", "base_url": "ftp://x"}), "http(s) URL"),
        (tier(credential={"provider": "openai_compatible", "where": "https://x"}), "key_env"),
        (tier(data_leaves_the_machine=[]), "data_leaves_the_machine"),
        (tier(data_leaves_the_machine="everything"), "list of sentences"),
        (tier(embedding="bge-m3:latest"), "does not move the embeddings"),
        (tier(credential={"provider": "ollama", "key_env": "K", "where": "https://x"}), "cannot run on"),
        (tier(params={"reasoning": "on"}), "not “on”"),
        (tier(prompts={"debate": {"params": {"reasoning": "on"}}}), "not “on”"),
        (tier(credential={"provider": "anthropic", "key_env": "K", "where": "https://x"}), "refuses any reasoning control"),
        (local(credential={"provider": "openai"}), '"credential.provider" is "ollama"'),
        (local(credential={"provider": "ollama", "key_env": "OLLAMA_KEY"}), "has no key"),
        (local(embedding=None), '"embedding"'),
        (local(data_leaves_the_machine=["The material."]), "sends nothing out"),
        (tier(tiers="medium"), "keys this does not read: tiers"),
    ],
)
def test_a_tier_that_does_not_hold_together_is_refused_with_the_file_named(content, said):
    with pytest.raises(SystemExit) as why:
        parse(content)
    assert "the-tier.json" in str(why.value)
    assert said in str(why.value)


def test_a_file_with_only_part_of_the_metadata_is_neither_a_tier_nor_an_override():
    """A misspelt or forgotten key would otherwise make a tier a plain file in silence."""
    with pytest.raises(SystemExit) as why:
        parse({"tier": "free", "default": GEMMA})
    assert "not description" in str(why.value)


def test_a_placeholder_is_recognised_wherever_a_value_is_only_the_owners():
    content = tier(
        default="<fill in your deployment name>",
        credential={"provider": "azure", "endpoint": "<fill in your endpoint>",
                    "api_version": "<fill in the API version>",
                    "key_env": "AZURE_OPENAI_API_KEY", "where": "https://portal.azure.com"},
        prompts={"debate": "<fill in a second deployment>"},
    )
    found = parse(content, placeholders=True)
    assert len(found.placeholders) == 4
    assert any("fill in your deployment name" in p for p in found.placeholders)
    with pytest.raises(SystemExit) as why:
        parse(content)
    assert "still a placeholder" in str(why.value)


def test_a_preset_that_is_not_a_tier_is_not_taken_for_one(tmp_path):
    plain = tmp_path / "plain.json"
    plain.write_text(json.dumps({"default": GEMMA}), encoding="utf-8")
    with pytest.raises(SystemExit) as why:
        model_choice.load_preset(str(plain))
    assert "not a tier" in str(why.value)
    with pytest.raises(SystemExit) as why:
        model_choice.load_preset("platinum")
    assert "free, medium, pro" in str(why.value)


def test_a_filled_in_copy_is_a_tier_by_path(tmp_path):
    copy = tmp_path / "pro.local.json"
    copy.write_text(json.dumps(tier(tier="pro")), encoding="utf-8")
    path, preset = model_choice.load_preset(str(copy))
    assert path == Path(copy) and preset.tier.name == "pro" and preset.placeholders == ()
