"""Per-request generation controls, and what a response says about itself.

The transformation path provisions a LangChain chat model through Esperanto and
invokes it once. Two things it needs are not covered by provisioning:

- **A reasoning control.** Esperanto 2.25.1 builds the LangChain model in
  `to_langchain()` and passes no reasoning or thinking setting for any
  provider, and its own `chat_complete()` has none either. The LangChain
  wrappers do have one, under a different name per provider, so
  `reasoning_kwargs()` maps one provider-neutral value onto the keyword the
  wrapper understands, to be bound to a single request.
- **What happened.** LangChain attaches the model name, token usage, finish
  reason and (for Ollama) timings to the response. `generation_info()` reads
  them without assuming any of them is present.

A reasoning control that a provider path cannot honour is refused rather than
ignored: a run recorded as "reasoning off" that reasoned anyway would make any
comparison built on it wrong without anything saying so.
"""

from typing import Any, Dict, Optional

from open_notebook.exceptions import ConfigurationError, InvalidInputError
from open_notebook.utils.text_utils import parse_thinking_content

#: The output token budget every transformation used before it could be set per
#: request, and still the default.
DEFAULT_MAX_TOKENS = 8192

#: The provider-neutral reasoning control. `off` and `on` switch thinking off or
#: on; the rest are effort levels, passed through as they are.
REASONING_CHOICES = ("off", "on", "minimal", "low", "medium", "high", "xhigh", "max")

#: Ollama reports durations in nanoseconds under these keys.
OLLAMA_DURATIONS = (
    "total_duration",
    "load_duration",
    "prompt_eval_duration",
    "eval_duration",
)


def _family(chat_model: Any) -> Optional[str]:
    """Which reasoning vocabulary a LangChain chat model speaks, by class.

    Matched by class name along the MRO so no provider package has to be
    imported here, and so subclasses (AzureChatOpenAI) are recognised.
    """
    for cls in type(chat_model).__mro__:
        if cls.__name__ == "ChatOllama":
            return "ollama"
        if cls.__name__ in ("BaseChatOpenAI", "ChatGroq"):
            return "effort"
    return None


def reasoning_kwargs(chat_model: Any, reasoning: Optional[str]) -> Dict[str, Any]:
    """The keyword arguments that apply `reasoning` to one request on this model.

    - None: nothing, so the model and provider defaults apply as before.
    - ChatOllama (`reasoning`, sent as Ollama's `think`): `off` is False, `on`
      is True, a level is passed as a string. Some models ignore True/False
      (gpt-oss only takes a level).
    - ChatOpenAI, AzureChatOpenAI and ChatGroq (`reasoning_effort`, which also
      covers Esperanto's openai-compatible, deepseek, xai and openrouter
      providers): `off` is `none`, a level is passed through, and `on` is
      refused because these APIs take a level, not a switch.
    - Any other chat model: refused.

    The provider still decides whether it accepts a given level; an unknown one
    comes back as the provider's own error.
    """
    if reasoning is None:
        return {}
    if reasoning not in REASONING_CHOICES:
        raise InvalidInputError(
            f"Unknown reasoning control {reasoning!r}. Use one of: "
            f"{', '.join(REASONING_CHOICES)}."
        )
    family = _family(chat_model)
    if family == "ollama":
        if reasoning == "off":
            return {"reasoning": False}
        if reasoning == "on":
            return {"reasoning": True}
        return {"reasoning": reasoning}
    if family == "effort":
        if reasoning == "on":
            raise ConfigurationError(
                f"{type(chat_model).__name__} takes a reasoning effort level "
                "(for example low, medium or high), not 'on'."
            )
        return {"reasoning_effort": "none" if reasoning == "off" else reasoning}
    raise ConfigurationError(
        f"The reasoning control is not supported for {type(chat_model).__name__} "
        f"on this path, so reasoning={reasoning!r} cannot be honoured. Leave it "
        "unset for this model."
    )


def generation_info(response: Any, raw_text: str) -> Dict[str, Any]:
    """What the response says about how it was produced. Only what is present.

    `raw_text` is the content before `<think>` blocks were removed, so the
    number of characters removed can be reported: a provider that leaves its
    reasoning inside the content is spending the output budget on it.
    """
    info: Dict[str, Any] = {}

    metadata = getattr(response, "response_metadata", None)
    if isinstance(metadata, dict):
        name = metadata.get("model_name") or metadata.get("model")
        if isinstance(name, str) and name:
            info["model_name"] = name
        finish = (
            metadata.get("finish_reason")
            or metadata.get("done_reason")
            or metadata.get("stop_reason")
        )
        if isinstance(finish, str) and finish:
            info["finish_reason"] = finish
        timings = {
            key.removesuffix("_duration") + "_seconds": round(metadata[key] / 1e9, 3)
            for key in OLLAMA_DURATIONS
            if isinstance(metadata.get(key), (int, float))
            and not isinstance(metadata.get(key), bool)
        }
        if timings:
            info["timings"] = timings

    usage = getattr(response, "usage_metadata", None)
    if isinstance(usage, dict):
        counts = {
            key: usage[key]
            for key in ("input_tokens", "output_tokens", "total_tokens")
            if isinstance(usage.get(key), int)
        }
        details = usage.get("output_token_details")
        if isinstance(details, dict) and isinstance(details.get("reasoning"), int):
            counts["reasoning_tokens"] = details["reasoning"]
        if counts:
            info["usage"] = counts

    extra = getattr(response, "additional_kwargs", None)
    if isinstance(extra, dict):
        reasoning_text = extra.get("reasoning_content")
        if isinstance(reasoning_text, str) and reasoning_text:
            info["reasoning_chars"] = len(reasoning_text)

    thinking, _ = parse_thinking_content(raw_text)
    if thinking:
        info["thinking_chars_removed"] = len(thinking)
    return info
