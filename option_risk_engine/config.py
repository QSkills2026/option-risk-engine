"""Configuration: AlertTemplates and LLMConfig."""
from dataclasses import dataclass, field
from typing import Optional, Protocol, runtime_checkable


@dataclass
class LLMConfig:
    """Controls LLM enrichment for alert suggestions.

    Disabled by default — no API calls, no SDK imports.
    Enable by setting enabled=True and providing api_key.
    """
    enabled: bool = False
    provider: str = "anthropic"          # "anthropic" | "openai"
    api_key: str = ""
    model: str = "claude-haiku-4-5-20251001"
    max_tokens: int = 250


@runtime_checkable
class BetaProvider(Protocol):
    """Interface for fetching stock beta values for stress testing.

    Implement this to use real market betas. Without it, all betas default
    to 1.0 (stress test still runs, slightly less precise).

    Example::

        class YFinanceBetaProvider:
            def get_beta(self, ticker: str) -> float:
                import yfinance as yf
                return float(yf.Ticker(ticker).info.get("beta") or 1.0)
    """
    def get_beta(self, ticker: str) -> float: ...


class AlertTemplates:
    """Controls the language of generated alert text.

    Built-in options::

        AlertTemplates.chinese()   # Simplified Chinese (default)
        AlertTemplates.english()   # English

    The language setting affects all alert titles, plain-language explanations,
    and action options. Custom subclasses can override individual rule texts.
    """

    def __init__(self, language: str = "zh"):
        if language not in ("zh", "en"):
            raise ValueError(f"language must be 'zh' or 'en', got {language!r}")
        self.language = language

    @classmethod
    def chinese(cls) -> "AlertTemplates":
        return cls(language="zh")

    @classmethod
    def english(cls) -> "AlertTemplates":
        return cls(language="en")
