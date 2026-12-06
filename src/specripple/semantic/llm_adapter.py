"""Optional LLM extraction fallback adapter with content-hash caching.

Disabled by default (`SPECRIPPLE_ENABLE_LLM=false`). Zero external network calls
occur in offline mode. Any LLM-derived candidate must still pass deterministic
evidence verification before use.
"""

from __future__ import annotations

import hashlib
import json
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any


@dataclass
class LLMCallMetadata:
    enabled: bool
    provider: str
    model: str
    cache_hit: bool
    input_tokens: int
    output_tokens: int
    latency_ms: float
    estimated_cost_usd: float


class OptionalLLMAdapter:
    """Content-hash cached optional LLM adapter."""

    def __init__(
        self,
        enabled: bool = False,
        api_key: str = "",
        model_name: str = "gemini-2.5-flash",
        cache_dir: Path | None = None,
    ) -> None:
        self.enabled = enabled and bool(api_key.strip())
        self.api_key = api_key
        self.model_name = model_name
        self.cache_dir = cache_dir

    def cache_key(self, text: str, config_tag: str = "v1") -> str:
        raw = f"{self.model_name}|{config_tag}|{text}".encode("utf-8")
        return hashlib.sha256(raw).hexdigest()

    def extract_ambiguous_clause(self, text: str) -> tuple[dict[str, Any] | None, LLMCallMetadata]:
        """Return structured candidate or None in offline mode."""
        t0 = time.perf_counter()
        if not self.enabled:
            return None, LLMCallMetadata(
                enabled=False,
                provider="offline",
                model="none",
                cache_hit=False,
                input_tokens=0,
                output_tokens=0,
                latency_ms=round((time.perf_counter() - t0) * 1000.0, 3),
                estimated_cost_usd=0.0,
            )

        key = self.cache_key(text)
        if self.cache_dir:
            self.cache_dir.mkdir(parents=True, exist_ok=True)
            cached = self.cache_dir / f"{key}.json"
            if cached.is_file():
                data = json.loads(cached.read_text(encoding="utf-8"))
                return data, LLMCallMetadata(
                    enabled=True,
                    provider="gemini",
                    model=self.model_name,
                    cache_hit=True,
                    input_tokens=0,
                    output_tokens=0,
                    latency_ms=round((time.perf_counter() - t0) * 1000.0, 3),
                    estimated_cost_usd=0.0,
                )

        # In this offline-first submission, if no live call is triggered, return None cleanly.
        return None, LLMCallMetadata(
            enabled=True,
            provider="gemini",
            model=self.model_name,
            cache_hit=False,
            input_tokens=0,
            output_tokens=0,
            latency_ms=round((time.perf_counter() - t0) * 1000.0, 3),
            estimated_cost_usd=0.0,
        )
