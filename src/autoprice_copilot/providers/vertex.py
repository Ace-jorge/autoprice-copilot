"""Google Vertex AI adapter (mock-only in this project: see docs/PROVIDERS.md).

Uses ``ChatGoogleGenerativeAI`` from ``langchain_google_genai``, shared with ``gemini.py``,
on its Vertex AI backend (Google Cloud project, IAM, regional endpoint). LangChain's own
``ChatVertexAI`` is deprecated, and its package cannot be installed next to our Gemini SDK.
Credentials come from Application Default Credentials (``gcloud auth application-default
login`` or ``GOOGLE_APPLICATION_CREDENTIALS``), so missing credentials show up on the first call.
"""

from langchain_google_genai import ChatGoogleGenerativeAI

from autoprice_copilot.config import Settings
from autoprice_copilot.providers.factory import required_setting

PROVIDER = "vertex"
# Same SDK as Gemini: google-genai reads this as one attempt, no retries (the agent retries).
SDK_MAX_ATTEMPTS = 1


def build_chat_model(settings: Settings) -> ChatGoogleGenerativeAI:
    """Build ``ChatGoogleGenerativeAI`` on the Vertex AI backend from settings."""
    model_id = required_setting(settings.vertex_model_id, "VERTEX_MODEL_ID", PROVIDER)
    project = required_setting(settings.google_cloud_project, "GOOGLE_CLOUD_PROJECT", PROVIDER)
    location = required_setting(settings.google_cloud_location, "GOOGLE_CLOUD_LOCATION", PROVIDER)
    return ChatGoogleGenerativeAI(
        model=model_id,
        vertexai=True,
        project=project,
        location=location,
        # Explicit on purpose: otherwise the SDK takes GOOGLE_API_KEY (the Gemini key) from
        # the environment and sends it to Vertex instead of using the cloud credentials.
        google_api_key=None,
        temperature=settings.llm_temperature,
        timeout=settings.llm_timeout_seconds,
        max_retries=SDK_MAX_ATTEMPTS,
    )
