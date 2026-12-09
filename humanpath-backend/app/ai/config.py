"""Settings for the AI layer (Member 3). Everything comes from environment variables or humanpath-backend/.env."""
from __future__ import annotations

import os
from dataclasses import dataclass, field

try:  # .env next to the backend: GEMINI_API_KEY=...
    from dotenv import load_dotenv

    load_dotenv()
except ImportError:  # python-dotenv is optional
    pass


def _bool(name: str, default: bool) -> bool:
    v = os.getenv(name)
    return default if v is None else v.strip().lower() in {"1", "true", "yes", "on"}


@dataclass
class AISettings:
    # HUMANPATH_AI: "auto" = use Gemini when GEMINI_API_KEY is set, "off" = rule-based agents only
    mode: str = field(default_factory=lambda: os.getenv("HUMANPATH_AI", "auto").strip().lower())
    gemini_api_key: str = field(default_factory=lambda: os.getenv("GEMINI_API_KEY", "").strip())
    # persona agents make many small calls -> cheapest model; the analyst makes 1-2 calls -> stronger model
    agent_model: str = field(default_factory=lambda: os.getenv("AGENT_MODEL", "gemini-flash-lite-latest"))
    analyst_model: str = field(default_factory=lambda: os.getenv("ANALYST_MODEL", "gemini-flash-latest"))
    fallback_models: list[str] = field(default_factory=lambda: [m.strip() for m in os.getenv(
        "FALLBACK_MODELS", "gemini-flash-lite-latest,gemini-flash-latest,gemini-2.5-flash-lite,gemini-2.5-flash"
    ).split(",") if m.strip()])
    rpm: int = field(default_factory=lambda: int(os.getenv("LLM_RPM", "12")))       # stay under the free tier
    max_retries: int = field(default_factory=lambda: int(os.getenv("LLM_MAX_RETRIES", "4")))
    timeout_s: float = field(default_factory=lambda: float(os.getenv("LLM_TIMEOUT", "40")))
    temperature: float = field(default_factory=lambda: float(os.getenv("LLM_TEMPERATURE", "0.3")))
    # after this many failed LLM decisions in a row an agent continues with the rule-based planner
    max_llm_failures: int = field(default_factory=lambda: int(os.getenv("AI_MAX_FAILURES", "3")))
    # LLM calls are slow; give each agent enough wall-clock time (Kareem's default is 120 s)
    agent_timeout_s: float = field(default_factory=lambda: float(os.getenv("AI_AGENT_TIMEOUT", "480")))
    analyst_enabled: bool = field(default_factory=lambda: _bool("AI_ANALYST", True))

    @property
    def enabled(self) -> bool:
        return self.mode != "off" and bool(self.gemini_api_key)


settings = AISettings()
