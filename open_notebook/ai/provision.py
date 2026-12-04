import os
from typing import Optional

from esperanto import LanguageModel
from langchain_core.language_models.chat_models import BaseChatModel
from loguru import logger

from open_notebook.ai.models import model_manager
from open_notebook.exceptions import ConfigurationError
from open_notebook.utils import token_count

#: Above this many tokens of content a request goes to the large-context model.
LARGE_CONTEXT_TOKENS = 105_000

#: Set to a true value (1, true, yes, on) to let the large-context model replace
#: the model a request would otherwise run on. Unset, that switch is refused.
ALLOW_LARGE_CONTEXT_SWITCH_ENV = "OPEN_NOTEBOOK_ALLOW_LARGE_CONTEXT_SWITCH"


def large_context_switch_allowed(allow: Optional[bool] = None) -> bool:
    """Whether the large-context model may replace the planned one.

    An explicit argument wins; otherwise the environment variable decides.
    """
    if allow is not None:
        return allow
    value = os.environ.get(ALLOW_LARGE_CONTEXT_SWITCH_ENV, "")
    return value.strip().lower() in {"1", "true", "yes", "on"}


async def provision_langchain_model(
    content,
    model_id,
    default_type,
    *,
    allow_large_context_switch: Optional[bool] = None,
    selection: Optional[dict] = None,
    **kwargs,
) -> BaseChatModel:
    """
    Returns the model to use based on the context size and on whether a specific
    model is requested.

    - If model_id is given, returns that model.
    - Otherwise, returns the default model for default_type.
    - If the content has more than LARGE_CONTEXT_TOKENS tokens, the
      large_context model is used instead.

    That last switch used to happen silently. It now logs a warning, and when
    the large_context model differs from the model the request would otherwise
    run on, it is refused with a ConfigurationError unless
    `allow_large_context_switch=True` is passed or
    OPEN_NOTEBOOK_ALLOW_LARGE_CONTEXT_SWITCH is set. A transformation tuned for
    one model, or a comparison between models, must not quietly run on another.

    `selection`, when a dict is passed, is filled with what was chosen and why:
    `model_id`, `reason`, `tokens` and `switched` (whether the large_context
    model replaced the planned one).
    """
    tokens = token_count(content)
    model = None
    selection_reason = ""
    chosen_id: Optional[str] = None
    switched = False

    if tokens > LARGE_CONTEXT_TOKENS:
        large_id = await model_manager.get_default_model_id("large_context")
        planned_id = model_id or await model_manager.get_default_model_id(default_type)
        if large_id and planned_id and str(large_id) != str(planned_id):
            switched = True
            what = (
                f"The content has {tokens:,} tokens, over the "
                f"{LARGE_CONTEXT_TOKENS:,}-token threshold, so it would run on the "
                f"large_context model {large_id} instead of {planned_id}."
            )
            if not large_context_switch_allowed(allow_large_context_switch):
                logger.error(f"Model switch refused. {what}")
                raise ConfigurationError(
                    f"{what} That switch is refused so a request never runs on a "
                    "model nobody chose for it. Shorten the content, send it to a "
                    "model with a large enough window, or set "
                    f"{ALLOW_LARGE_CONTEXT_SWITCH_ENV}=true to allow the switch."
                )
            logger.warning(f"Model switch allowed. {what}")
        else:
            logger.warning(
                f"The content has {tokens:,} tokens, over the "
                f"{LARGE_CONTEXT_TOKENS:,}-token threshold: using the large_context "
                f"model {large_id or '(none configured)'}."
            )
        selection_reason = f"large_context (content has {tokens} tokens)"
        chosen_id = large_id
        model = await model_manager.get_default_model("large_context", **kwargs)
    elif model_id:
        selection_reason = f"explicit model_id={model_id}"
        chosen_id = model_id
        model = await model_manager.get_model(model_id, **kwargs)
    else:
        selection_reason = f"default for type={default_type}"
        if selection is not None:
            chosen_id = await model_manager.get_default_model_id(default_type)
        model = await model_manager.get_default_model(default_type, **kwargs)

    logger.debug(f"Using model: {model}")

    if model is None:
        logger.error(
            f"Model provisioning failed: No model found. "
            f"Selection reason: {selection_reason}. "
            f"model_id={model_id}, default_type={default_type}. "
            f"Please check Settings → Models and ensure a default model is configured for '{default_type}'."
        )
        raise ConfigurationError(
            f"No model configured for {selection_reason}. "
            f"Please go to Settings → Models and configure a default model for '{default_type}'."
        )

    if not isinstance(model, LanguageModel):
        logger.error(
            f"Model type mismatch: Expected LanguageModel but got {type(model).__name__}. "
            f"Selection reason: {selection_reason}. "
            f"model_id={model_id}, default_type={default_type}."
        )
        raise ConfigurationError(
            f"Model is not a LanguageModel: {model}. "
            f"Please check that the model configured for '{default_type}' is a language model, not an embedding or speech model."
        )

    if selection is not None:
        selection.update(
            {
                "model_id": str(chosen_id) if chosen_id else None,
                "reason": selection_reason,
                "tokens": tokens,
                "switched": switched,
            }
        )

    return model.to_langchain()
