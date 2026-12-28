"""Tests for unified configuration and cloud/local LLM presets."""

from __future__ import annotations

from pathlib import Path

import pytest

from occsift.config import LLMConfig, MinerUConfig, OccSiftConfig, PROVIDER_PRESETS
from occsift.llm.clients import (
    AnthropicClient,
    MockLLMClient,
    OpenAICompatibleClient,
    _strip_json_fences,
    create_llm_client,
)


def test_all_expected_presets_present() -> None:
    expected = {
        "qianwenai",
        "qianwenai-plan",
        "openai",
        "deepseek",
        "qwen",
        "gemini",
        "openrouter",
        "anthropic",
        "ollama",
        "vllm",
        "lmstudio",
        "custom",
        "mock",
    }
    assert expected.issubset(set(PROVIDER_PRESETS.keys()))


def test_yaml_round_trip(tmp_path: Path) -> None:
    cfg = OccSiftConfig()
    cfg.llm.provider = "ollama"
    cfg.llm.model = "qwen2.5:14b"
    cfg.llm.reasoning_effort = "low"
    cfg.geocoding.enabled = True
    cfg.mineru.bypass_proxy = True
    cfg.qc.min_grounding_score = 0.8

    yaml_path = tmp_path / "occsift.yaml"
    cfg.to_yaml(yaml_path)
    loaded = OccSiftConfig.from_yaml(yaml_path)

    assert loaded.llm.provider == "ollama"
    assert loaded.llm.model == "qwen2.5:14b"
    assert loaded.llm.reasoning_effort == "low"
    assert loaded.geocoding.enabled is True
    assert loaded.mineru.bypass_proxy is True
    assert loaded.qc.min_grounding_score == 0.8


def test_env_key_resolution(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv("DEEPSEEK_API_KEY", "sk-test-deepseek")
    llm_cfg = LLMConfig(provider="deepseek")
    assert llm_cfg.resolve_api_key(tmp_path / "missing.env") == "sk-test-deepseek"
    assert llm_cfg.resolve_base_url() == "https://api.deepseek.com/v1"
    assert llm_cfg.resolve_model() == "deepseek-chat"


def test_custom_provider_uses_occsift_env_key(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv("OCCSIFT_API_KEY", "sk-custom-test")
    cfg = LLMConfig(provider="custom", model="step-5", base_url="https://example.com/v1")
    assert cfg.resolve_api_key(tmp_path / "missing.env") == "sk-custom-test"
    assert create_llm_client(cfg).api_key == "sk-custom-test"


def test_custom_key_is_not_used_for_official_provider(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv("OCCSIFT_API_KEY", "sk-custom-test")
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    cfg = LLMConfig(provider="openai")
    assert cfg.resolve_api_key(tmp_path / "missing.env") is None


def test_local_provider_factory_without_api_key() -> None:
    for provider in ("ollama", "vllm", "lmstudio"):
        client = create_llm_client(LLMConfig(provider=provider))
        assert isinstance(client, OpenAICompatibleClient)
        assert client.api_key == "local-no-key"


def test_anthropic_and_mock_factory() -> None:
    anth = create_llm_client(LLMConfig(provider="anthropic", api_key="sk-ant-test"))
    assert isinstance(anth, AnthropicClient)

    mock = create_llm_client(LLMConfig(provider="mock"))
    assert isinstance(mock, MockLLMClient)
    ok, _ = mock.test_connection()
    assert ok is True


def test_unknown_provider_raises() -> None:
    with pytest.raises(ValueError, match="Unknown LLM provider"):
        create_llm_client(LLMConfig(provider="nonexistent_backend"))


def test_qianwenai_presets_and_mineru_config(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv("QIANWENAI_API_KEY", "sk-qw4-test")
    monkeypatch.setenv("MINERU_API_KEY", "mineru-tok-test")

    cfg_pay = LLMConfig(provider="qianwenai")
    assert cfg_pay.resolve_base_url() == "https://maas.qianwenaiapi.com/compatible-mode/v1"
    assert cfg_pay.resolve_model() == "qwen4-35b-a3b"
    assert cfg_pay.resolve_api_key(tmp_path / "missing.env") == "sk-qw4-test"

    cfg_plan = LLMConfig(provider="qianwenai-plan")
    assert cfg_plan.resolve_base_url() == "https://token-plan.maas.qianwenaiapi.com/compatible-mode/v1"
    assert cfg_plan.resolve_model() == "qwen4-35b-a3b"

    m_cfg = MinerUConfig(enabled=True)
    assert m_cfg.resolve_api_token(tmp_path / "missing.env") == "mineru-tok-test"


def test_strip_think_tags_before_json() -> None:
    raw = '<think>Analyzing occurrence records...</think>\n```json\n{"records": []}\n```'
    assert _strip_json_fences(raw) == '{"records": []}'
