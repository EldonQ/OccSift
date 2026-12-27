"""Abstract base interface for LLM backends."""

from __future__ import annotations

import hashlib
import json
from abc import ABC, abstractmethod
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional


class BaseLLMClient(ABC):
    """Unified interface for cloud, local, and mock LLM providers."""

    def __init__(
        self,
        response_journal_dir: Optional[str] = None,
        response_journal_include_prompts: bool = False,
    ) -> None:
        self.last_usage: dict[str, int] = {
            "prompt_tokens": 0,
            "completion_tokens": 0,
            "total_tokens": 0,
        }
        self.response_journal_dir = Path(response_journal_dir) if response_journal_dir else None
        self.response_journal_include_prompts = response_journal_include_prompts
        if self.response_journal_dir is not None:
            self.response_journal_dir.mkdir(parents=True, exist_ok=True)

    def _journal_response(self, entry: dict[str, object]) -> None:
        if self.response_journal_dir is None:
            return
        payload = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "system_prompt_sha256": hashlib.sha256(str(entry.get("system_prompt", "")).encode("utf-8")).hexdigest(),
            "user_prompt_sha256": hashlib.sha256(str(entry.get("user_prompt", "")).encode("utf-8")).hexdigest(),
            **{key: value for key, value in entry.items() if key not in {"system_prompt", "user_prompt"}},
        }
        if "raw_response" in payload:
            payload["response_sha256"] = hashlib.sha256(str(payload["raw_response"]).encode("utf-8")).hexdigest()
        if self.response_journal_include_prompts:
            payload["system_prompt"] = entry.get("system_prompt", "")
            payload["user_prompt"] = entry.get("user_prompt", "")
        with (self.response_journal_dir / "responses.jsonl").open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(payload, ensure_ascii=False) + "\n")

    @abstractmethod
    def complete_json(self, system_prompt: str, user_prompt: str) -> str:
        """Send a prompt pair and return a raw JSON string response."""

    @abstractmethod
    def test_connection(self) -> tuple[bool, str]:
        """Check whether the configured endpoint and credentials respond."""
