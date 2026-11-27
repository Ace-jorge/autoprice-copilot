"""Google Gemini adapter (Gemini Developer API, free tier).

Shares ``langchain_google_genai`` with ``vertex.py`` (the Vertex AI backend of the same SDK).
"""

from langchain_google_genai import ChatGoogleGenerativeAI

from autoprice_copilot.config import Settings
from autoprice_copilot.providers.factory import required_setting

PROVIDER = "gemini"
# The agent retries, waits and counts every rate-limit error itself (agent/resilience.py).
# Retries inside the SDK would hide those errors and inflate latency. google-genai reads this
# as HttpRetryOptions(attempts=1): a single attempt, no retries.
SDK_MAX_ATTEMPTS = 1


def build_chat_model(settings: Settings) -> ChatGoogleGenerativeAI:
    """Build ``ChatGoogleGenerativeAI`` with the model, key and temperature from settings."""
    api_key = required_setting(settings.google_api_key, "GOOGLE_API_KEY", PROVIDER)
    model_id = required_setting(settings.gemini_model_id, "GEMINI_MODEL_ID", PROVIDER)
    return ChatGoogleGenerativeAI(
        model=model_id,
        google_api_key=api_key.get_secret_value(),
        temperature=settings.llm_temperature,
        timeout=settings.llm_timeout_seconds,
        max_retries=SDK_MAX_ATTEMPTS,
    )
