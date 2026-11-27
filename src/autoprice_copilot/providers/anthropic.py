"""Anthropic Claude adapter (Claude API, mock-only in this project: see docs/PROVIDERS.md).

The only module that imports ``langchain_anthropic``.
"""

from langchain_anthropic import ChatAnthropic

from autoprice_copilot.config import Settings
from autoprice_copilot.providers.factory import required_setting

PROVIDER = "anthropic"
# The agent retries and counts every rate-limit error itself (agent/resilience.py), so the
# SDK must not retry on its own. The anthropic SDK counts retries, not attempts.
SDK_MAX_RETRIES = 0


def build_chat_model(settings: Settings) -> ChatAnthropic:
    """Build ``ChatAnthropic`` with the model, key, temperature and timeout from settings.

    Some recent Claude models reject a temperature other than 1. langchain-anthropic raises
    that ``ValueError`` when the model is called, not here, so the agent classifies it as
    ``fatal`` and moves to the fallback (see docs/PROVIDERS.md).
    """
    api_key = required_setting(settings.anthropic_api_key, "ANTHROPIC_API_KEY", PROVIDER)
    model_id = required_setting(settings.anthropic_model_id, "ANTHROPIC_MODEL_ID", PROVIDER)
    return ChatAnthropic(
        model=model_id,
        api_key=api_key,
        temperature=settings.llm_temperature,
        timeout=settings.llm_timeout_seconds,
        max_retries=SDK_MAX_RETRIES,
    )
