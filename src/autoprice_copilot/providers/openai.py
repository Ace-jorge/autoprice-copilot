"""OpenAI adapter (OpenAI API, mock-only in this project: see docs/PROVIDERS.md).

The only module that imports ``langchain_openai``.
"""

from langchain_openai import ChatOpenAI

from autoprice_copilot.config import Settings
from autoprice_copilot.providers.factory import required_setting

PROVIDER = "openai"
# The agent retries, waits and counts every rate-limit error itself (agent/resilience.py),
# so the SDK must not retry on its own. The openai SDK counts retries, not attempts.
SDK_MAX_RETRIES = 0


def build_chat_model(settings: Settings) -> ChatOpenAI:
    """Build ``ChatOpenAI`` with the model, key, temperature and timeout from settings."""
    api_key = required_setting(settings.openai_api_key, "OPENAI_API_KEY", PROVIDER)
    model_id = required_setting(settings.openai_model_id, "OPENAI_MODEL_ID", PROVIDER)
    return ChatOpenAI(
        model=model_id,
        api_key=api_key,
        temperature=settings.llm_temperature,
        timeout=settings.llm_timeout_seconds,
        max_retries=SDK_MAX_RETRIES,
    )
