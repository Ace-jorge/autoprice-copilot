"""NVIDIA NIM adapter (build.nvidia.com free endpoint, OpenAI-compatible API).

The only module that imports ``langchain_nvidia_ai_endpoints``.
"""

from langchain_nvidia_ai_endpoints import ChatNVIDIA

from autoprice_copilot.config import Settings
from autoprice_copilot.providers.factory import required_setting

PROVIDER = "nvidia_nim"
# Nemotron "thinks" before answering unless told not to. It is off by default because it
# multiplies latency; NVIDIA_ENABLE_THINKING turns it on to measure the trade-off. Documented
# in the model's API reference:
# https://build.nvidia.com/nvidia/nemotron-3.5-lightning-30b-a3b/apireference
# Chat templates ignore keys they do not know, so other NIM models are not affected.
THINKING_TEMPLATE_KEY = "enable_thinking"
# ChatNVIDIA sends usage telemetry to NVIDIA by default; this project does not opt in.
USAGE_TELEMETRY_ENABLED = False


def build_chat_model(settings: Settings) -> ChatNVIDIA:
    """Build ``ChatNVIDIA`` with the model, key, base URL and temperature from settings."""
    api_key = required_setting(settings.nvidia_api_key, "NVIDIA_API_KEY", PROVIDER)
    model_id = required_setting(settings.nvidia_model_id, "NVIDIA_MODEL_ID", PROVIDER)
    return ChatNVIDIA(
        model=model_id,
        api_key=api_key.get_secret_value(),
        base_url=settings.nvidia_base_url,
        temperature=settings.llm_temperature,
        model_kwargs=_thinking_kwargs(settings.nvidia_enable_thinking),
        usage_telemetry_enabled=USAGE_TELEMETRY_ENABLED,
    )


def _thinking_kwargs(enabled: bool) -> dict[str, dict[str, bool]]:
    return {"chat_template_kwargs": {THINKING_TEMPLATE_KEY: enabled}}
