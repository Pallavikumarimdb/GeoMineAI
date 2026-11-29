"""Environment-driven configuration for the GeoMine AI analyst."""

from __future__ import annotations

import os
from dataclasses import dataclass
from urllib.parse import urlparse

_LOCAL_HOSTS = frozenset({"localhost", "127.0.0.1", "ollama", "host.docker.internal"})


@dataclass(frozen=True)
class AnalystConfig:
    llm_base_url: str = ""
    llm_api_key: str = ""
    llm_model: str = ""
    llm_timeout_s: float = 30.0
    llm_temperature: float = 0.0
    max_rounds: int = 6
    total_timeout_s: float = 60.0
    max_tool_calls: int = 8
    daily_cap: int = 300
    per_ip_per_min: int = 10

    @classmethod
    def from_env(cls) -> AnalystConfig:
        return cls(
            llm_base_url=os.environ.get("LLM_BASE_URL", "").strip(),
            llm_api_key=os.environ.get("LLM_API_KEY", "").strip(),
            llm_model=os.environ.get("LLM_MODEL", "").strip(),
            llm_timeout_s=float(os.environ.get("LLM_TIMEOUT_S", "30")),
            llm_temperature=float(os.environ.get("LLM_TEMPERATURE", "0")),
            max_rounds=int(os.environ.get("ANALYST_MAX_ROUNDS", "6")),
            total_timeout_s=float(os.environ.get("ANALYST_TOTAL_TIMEOUT_S", "60")),
            max_tool_calls=int(os.environ.get("ANALYST_MAX_TOOL_CALLS", "8")),
            daily_cap=int(os.environ.get("ANALYST_DAILY_CAP", "300")),
            per_ip_per_min=int(os.environ.get("ANALYST_PER_IP_PER_MIN", "10")),
        )

    @property
    def is_local_url(self) -> bool:
        if not self.llm_base_url:
            return False
        host = (urlparse(self.llm_base_url).hostname or "").lower()
        return host in _LOCAL_HOSTS

    @property
    def is_configured(self) -> bool:
        return bool(self.llm_api_key) or self.is_local_url

    @property
    def resolved_base_url(self) -> str:
        return (self.llm_base_url or "https://api.openai.com/v1").rstrip("/")

    @property
    def resolved_model(self) -> str:
        return self.llm_model or "gpt-4o-mini"
