"""Model configuration from environment variables (see .env.example)."""

import os
from typing import Any
from urllib.parse import urlsplit

from agent_framework.openai import OpenAIChatCompletionClient


class ConfigError(Exception):
    pass


def _env(*names: str) -> str | None:
    return next((v for n in names if (v := os.getenv(n))), None)


def client_for(role: str) -> Any:
    """Build the chat client for a role. SCRUM_MODEL_<ROLE> overrides the default model."""
    model = _env(f"SCRUM_MODEL_{role.upper()}", "AZURE_OPENAI_MODEL", "OPENAI_MODEL", "MODEL_NAME")
    if not model:
        raise ConfigError("Set AZURE_OPENAI_MODEL (or OPENAI_MODEL) to your deployment or model name.")

    if endpoint := _env("AZURE_OPENAI_ENDPOINT"):
        key = _env("AZURE_OPENAI_API_KEY", "AZURE_OPENAI_KEY")
        if not key:
            raise ConfigError("Set AZURE_OPENAI_API_KEY for the Azure OpenAI endpoint.")
        url = urlsplit(endpoint)  # the Semantic Kernel version used the full deployment URL
        return OpenAIChatCompletionClient(
            model, azure_endpoint=f"{url.scheme}://{url.netloc}", api_key=key,
            api_version=_env("AZURE_OPENAI_API_VERSION"),
        )  # fmt: skip

    if key := _env("OPENAI_API_KEY"):
        return OpenAIChatCompletionClient(model, api_key=key, base_url=_env("OPENAI_BASE_URL"))
    raise ConfigError("Set AZURE_OPENAI_ENDPOINT and AZURE_OPENAI_API_KEY, or OPENAI_API_KEY.")
