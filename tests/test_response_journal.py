from __future__ import annotations

import json
from pathlib import Path

from occsift.config import LLMConfig
from occsift.llm.clients import MockLLMClient, create_llm_client


def test_response_journal_redacts_prompts_by_default(tmp_path: Path) -> None:
    journal = tmp_path / "journal"
    client = MockLLMClient(response_journal_dir=str(journal))
    client.complete_json("system-secret", "user-secret")
    entries = [json.loads(line) for line in (journal / "responses.jsonl").read_text(encoding="utf-8").splitlines()]
    assert len(entries) == 1
    entry = entries[0]
    assert entry["status"] == "ok"
    assert entry["provider"] == "mock"
    assert "raw_response" in entry
    assert "response_sha256" in entry
    assert "system_prompt" not in entry
    assert "user_prompt" not in entry
    assert "system-secret" not in json.dumps(entry)
    assert "user-secret" not in json.dumps(entry)


def test_openai_compatible_factory_passes_journal_options(tmp_path: Path) -> None:
    config = LLMConfig(
        provider="custom",
        model="test-model",
        base_url="https://example.invalid/v1",
        api_key="test-key",
        response_journal_dir=str(tmp_path / "journal"),
        response_journal_include_prompts=True,
    )
    client = create_llm_client(config)
    assert client.response_journal_dir == tmp_path / "journal"
    assert client.response_journal_include_prompts is True


def test_response_journal_can_include_prompts(tmp_path: Path) -> None:
    journal = tmp_path / "journal"
    client = MockLLMClient(response_journal_dir=str(journal), response_journal_include_prompts=True)
    client.complete_json("system-text", "user-text")
    entry = json.loads((journal / "responses.jsonl").read_text(encoding="utf-8").splitlines()[0])
    assert entry["system_prompt"] == "system-text"
    assert entry["user_prompt"] == "user-text"
