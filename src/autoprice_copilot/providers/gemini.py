"""Google Gemini adapter (Gemini Developer API, free tier).

The only module that imports ``langchain_google_genai``.
"""

from langchain_google_genai import ChatGoogleGenerativeAI

from autoprice_copilot.config import Settings
from autoprice_copilot.providers.factory import required_setting

PROVIDER = "gemini"


def build_chat_model(settings: Settings) -> ChatGoogleGenerativeAI:
    """Build ``ChatGoogleGenerativeAI`` with the model, key and temperature from settings."""
    api_key = required_setting(settings.google_api_key, "GOOGLE_API_KEY", PROVIDER)
    model_id = required_setting(settings.gemini_model_id, "GEMINI_MODEL_ID", PROVIDER)
    return ChatGoogleGenerativeAI(
        model=model_id,
        google_api_key=api_key.get_secret_value(),
        temperature=settings.llm_temperature,
    )
