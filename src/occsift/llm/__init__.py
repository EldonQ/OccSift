"""LLM client abstractions and provider factory."""

from occsift.llm.base import BaseLLMClient
from occsift.llm.clients import (
    AnthropicClient,
    MockLLMClient,
    OpenAICompatibleClient,
    _strip_json_fences,
    create_llm_client,
    strip_json_fences,
)

__all__ = [
    "BaseLLMClient",
    "OpenAICompatibleClient",
    "AnthropicClient",
    "MockLLMClient",
    "create_llm_client",
    "strip_json_fences",
    "_strip_json_fences",
]
