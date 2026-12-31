"""OpenAI adapter (OpenAI API; docs/PROVIDERS.md says what was tested live and what was not).

The only module that imports ``langchain_openai``.
"""

from langchain_openai import ChatOpenAI

from autoprice_copilot.config import NO_REASONING, Settings
from autoprice_copilot.providers.factory import required_setting

PROVIDER = "openai"
# The agent retries, waits and counts every rate-limit error itself (agent/resilience.py),
# so the SDK must not retry on its own. The openai SDK counts retries, not attempts.
SDK_MAX_RETRIES = 0
# These models reason by default and then reject ``temperature`` with a 400 (issue #36). The SDK
# drops it by itself only for ``gpt-5*``. Used only while OPENAI_REASONING_EFFORT is unset.
REASONING_BY_DEFAULT_PREFIX = "gpt-6"


def build_chat_model(settings: Settings) -> ChatOpenAI:
    """Build ``ChatOpenAI`` with the model, key, effort, temperature and timeout from settings."""
    api_key = required_setting(settings.openai_api_key, "OPENAI_API_KEY", PROVIDER)
    model_id = required_setting(settings.openai_model_id, "OPENAI_MODEL_ID", PROVIDER)
    return ChatOpenAI(
        model=model_id,
        api_key=api_key,
        reasoning_effort=settings.openai_reasoning_effort,
        temperature=_temperature(settings, model_id),
        timeout=settings.llm_timeout_seconds,
        max_retries=SDK_MAX_RETRIES,
    )


def _temperature(settings: Settings, model_id: str) -> float | None:
    """The configured temperature, or ``None`` (not sent) if the model is going to reason."""
    effort = settings.openai_reasoning_effort
    if effort is None:
        reasons = model_id.lower().startswith(REASONING_BY_DEFAULT_PREFIX)
    else:
        reasons = effort != NO_REASONING
    return None if reasons else settings.llm_temperature
