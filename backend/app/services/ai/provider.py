"""Provider-independent local LLM interface (optional, disabled by default)."""

from abc import ABC, abstractmethod


class LocalLLMProvider(ABC):
    """Abstract interface for future local-only inference (e.g., Ollama / llama.cpp)."""

    @property
    @abstractmethod
    def provider_name(self) -> str:
        ...

    @abstractmethod
    def is_available(self) -> bool:
        ...

    @abstractmethod
    def format_explanation(self, structured_summary: str, language: str = "en") -> str | None:
        ...


class NullLocalLLMProvider(LocalLLMProvider):
    """Default deterministic-only provider: requires no GPU, no model download, no internet."""

    @property
    def provider_name(self) -> str:
        return "DETERMINISTIC_TEMPLATE_MODE"

    def is_available(self) -> bool:
        return False

    def format_explanation(self, structured_summary: str, language: str = "en") -> str | None:
        return None


def get_llm_provider() -> LocalLLMProvider:
    """Return configured local provider (defaults to NullLocalLLMProvider)."""
    return NullLocalLLMProvider()
