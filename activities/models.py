"""Request and response models for activities."""

from dataclasses import dataclass, field
from typing import Any


@dataclass
class LiteLLMRequest:
    """Request parameters for LiteLLM completion."""

    model: str
    messages: list[dict[str, str]]
    temperature: float = 0.7
    max_tokens: int | None = None
    response_format: dict[str, Any] | None = None

    def to_dict(self) -> dict[str, Any]:
        """Convert to dictionary for LiteLLM."""
        result = {
            "model": self.model,
            "messages": self.messages,
            "temperature": self.temperature,
        }
        if self.max_tokens is not None:
            result["max_tokens"] = self.max_tokens
        if self.response_format is not None:
            result["response_format"] = self.response_format
        return result


@dataclass
class LiteLLMResponse:
    """Response from LiteLLM completion."""

    content: str
    model: str
    usage: dict[str, int] = field(default_factory=dict)
    finish_reason: str = "stop"


@dataclass
class SearchRequest:
    """Request parameters for web search."""

    query: str
    max_results: int = 5


@dataclass
class SearchResult:
    """A single search result."""

    title: str
    url: str
    snippet: str


@dataclass
class SearchResponse:
    """Response from web search."""

    query: str
    results: list[SearchResult]
    error: str | None = None
