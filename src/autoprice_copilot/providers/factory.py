"""The provider port: ``get_chat_model`` returns a LangChain ``BaseChatModel``.

Each provider is an adapter module with a ``build_chat_model(settings)`` function. The
module is imported only when its provider is requested, so a missing or broken SDK of
one provider never affects the others. Adding a provider = a new adapter module and
one line in ``_ADAPTER_MODULES``.
"""

import importlib
from typing import TypeVar

from langchain_core.language_models import BaseChatModel

from autoprice_copilot.config import ProviderName, Settings

T = TypeVar("T")

_ADAPTER_MODULES: dict[str, str] = {
    "nvidia_nim": "autoprice_copilot.providers.nvidia_nim",
    "gemini": "autoprice_copilot.providers.gemini",
    "openai": "autoprice_copilot.providers.openai",
    "anthropic": "autoprice_copilot.providers.anthropic",
    "bedrock": "autoprice_copilot.providers.bedrock",
    "vertex": "autoprice_copilot.providers.vertex",
    "azure_foundry": "autoprice_copilot.providers.azure_foundry",
}


class ProviderNotConfiguredError(RuntimeError):
    """Raised when a provider is requested but its key or model ID is not set."""


def get_chat_model(provider: ProviderName, settings: Settings) -> BaseChatModel:
    """Build the chat model of ``provider`` from ``settings``.

    Raises ``ProviderNotConfiguredError`` if the provider's key or model ID is missing,
    and ``ValueError`` if ``provider`` is not a known provider.
    """
    module_name = _ADAPTER_MODULES.get(provider)
    if module_name is None:
        raise ValueError(f"Unsupported provider: {provider!r}")
    adapter = importlib.import_module(module_name)
    return adapter.build_chat_model(settings)


def required_setting(value: T | None, variable: str, provider: ProviderName) -> T:
    """Return ``value`` or fail naming the environment variable the user must set."""
    if value is None:
        raise ProviderNotConfiguredError(
            f"Provider {provider!r} needs {variable}. Set it in your environment or .env file "
            "(see .env.example) and run with: uv run --env-file .env ..."
        )
    return value
