"""Azure AI Foundry adapter (OpenAI-compatible v1 API, mock-only: see docs/PROVIDERS.md).

The only module that imports ``langchain_azure_ai``. ``AzureAIOpenAIApiChatModel`` is a
``ChatOpenAI`` subclass; the older ``AzureAIChatCompletionsModel`` is deprecated.
"""

from langchain_azure_ai.chat_models import AzureAIOpenAIApiChatModel

from autoprice_copilot.config import Settings
from autoprice_copilot.providers.factory import required_setting

PROVIDER = "azure_foundry"
# The agent retries and counts every rate-limit error itself (agent/resilience.py), so the
# SDK must not retry on its own. It is the openai SDK underneath, which counts retries.
SDK_MAX_RETRIES = 0


def build_chat_model(settings: Settings) -> AzureAIOpenAIApiChatModel:
    """Build ``AzureAIOpenAIApiChatModel`` with the endpoint, key and deployment from settings.

    Every value is passed explicitly: constructor arguments win over the ``AZURE_*``
    endpoint variables the SDK would otherwise read from the environment.
    """
    endpoint = required_setting(settings.azure_foundry_endpoint, "AZURE_FOUNDRY_ENDPOINT", PROVIDER)
    api_key = required_setting(settings.azure_foundry_api_key, "AZURE_FOUNDRY_API_KEY", PROVIDER)
    model_id = required_setting(settings.azure_foundry_model_id, "AZURE_FOUNDRY_MODEL_ID", PROVIDER)
    return AzureAIOpenAIApiChatModel(
        endpoint=endpoint,
        credential=api_key.get_secret_value(),
        model=model_id,
        temperature=settings.llm_temperature,
        timeout=settings.llm_timeout_seconds,
        max_retries=SDK_MAX_RETRIES,
    )
