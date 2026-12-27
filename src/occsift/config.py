"""Unified configuration and cloud/local LLM provider presets."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from typing import Literal, Optional

import yaml
from pydantic import BaseModel, ConfigDict, Field


@dataclass(frozen=True)
class ProviderPreset:
    """Preset connection metadata for a cloud or local LLM backend."""

    name: str
    protocol: Literal["openai_compatible", "anthropic", "mock"]
    base_url: Optional[str]
    env_key: Optional[str]
    default_model: str
    requires_api_key: bool = True
    description: str = ""


PROVIDER_PRESETS: dict[str, ProviderPreset] = {
    "air-outer": ProviderPreset(
        name="air-outer",
        protocol="openai_compatible",
        base_url="https://co.air-outer.com/v1",
        env_key="AIR_OUTER_API_KEY",
        default_model="",
        description="OpenAI-compatible endpoint with a user-selected AIR_OUTER_MODEL",
    ),
    "openai": ProviderPreset(
        name="openai",
        protocol="openai_compatible",
        base_url="https://api.openai.com/v1",
        env_key="OPENAI_API_KEY",
        default_model="gpt-4o-mini",
        requires_api_key=True,
        description="OpenAI official API",
    ),
    "deepseek": ProviderPreset(
        name="deepseek",
        protocol="openai_compatible",
        base_url="https://api.deepseek.com/v1",
        env_key="DEEPSEEK_API_KEY",
        default_model="deepseek-chat",
        requires_api_key=True,
        description="DeepSeek Cloud API",
    ),
    "qwen": ProviderPreset(
        name="qwen",
        protocol="openai_compatible",
        base_url="https://dashscope.aliyuncs.com/compatible-mode/v1",
        env_key="DASHSCOPE_API_KEY",
        default_model="qwen-plus",
        requires_api_key=True,
        description="Alibaba DashScope Qwen OpenAI-compatible API",
    ),
    "qianwenai": ProviderPreset(
        name="qianwenai",
        protocol="openai_compatible",
        base_url="https://maas.qianwenaiapi.com/compatible-mode/v1",
        env_key="QIANWENAI_API_KEY",
        default_model="qwen4-35b-a3b",
        requires_api_key=True,
        description="Qianwen AI Platform (Pay-as-you-go, Qwen4-35B-A3B)",
    ),
    "qianwenai-plan": ProviderPreset(
        name="qianwenai-plan",
        protocol="openai_compatible",
        base_url="https://token-plan.maas.qianwenaiapi.com/compatible-mode/v1",
        env_key="QIANWENAI_API_KEY",
        default_model="qwen4-35b-a3b",
        requires_api_key=True,
        description="Qianwen AI Platform (Token Plan / Subscription, Qwen4-35B-A3B)",
    ),
    "gemini": ProviderPreset(
        name="gemini",
        protocol="openai_compatible",
        base_url="https://generativelanguage.googleapis.com/v1beta/openai",
        env_key="GEMINI_API_KEY",
        default_model="gemini-2.5-flash",
        requires_api_key=True,
        description="Google Gemini OpenAI-compatible endpoint",
    ),
    "openrouter": ProviderPreset(
        name="openrouter",
        protocol="openai_compatible",
        base_url="https://openrouter.ai/api/v1",
        env_key="OPENROUTER_API_KEY",
        default_model="openai/gpt-4o-mini",
        requires_api_key=True,
        description="OpenRouter multi-model gateway",
    ),
    "anthropic": ProviderPreset(
        name="anthropic",
        protocol="anthropic",
        base_url="https://api.anthropic.com/v1",
        env_key="ANTHROPIC_API_KEY",
        default_model="claude-3-5-sonnet-latest",
        requires_api_key=True,
        description="Anthropic Messages API",
    ),
    "ollama": ProviderPreset(
        name="ollama",
        protocol="openai_compatible",
        base_url="http://localhost:11434/v1",
        env_key=None,
        default_model="qwen2.5:14b",
        requires_api_key=False,
        description="Local Ollama server",
    ),
    "vllm": ProviderPreset(
        name="vllm",
        protocol="openai_compatible",
        base_url="http://localhost:8000/v1",
        env_key=None,
        default_model="Qwen/Qwen2.5-14B-Instruct",
        requires_api_key=False,
        description="Local vLLM OpenAI-compatible server",
    ),
    "lmstudio": ProviderPreset(
        name="lmstudio",
        protocol="openai_compatible",
        base_url="http://localhost:1234/v1",
        env_key=None,
        default_model="local-model",
        requires_api_key=False,
        description="Local LM Studio server",
    ),
    "custom": ProviderPreset(
        name="custom",
        protocol="openai_compatible",
        base_url=None,
        env_key="OCCSIFT_API_KEY",
        default_model="custom-model",
        requires_api_key=False,
        description="Custom OpenAI-compatible endpoint",
    ),
    "mock": ProviderPreset(
        name="mock",
        protocol="mock",
        base_url=None,
        env_key=None,
        default_model="mock-v1",
        requires_api_key=False,
        description="Deterministic offline extractor for testing and demos",
    ),
}


def load_dotenv_file(dotenv_path: str | Path = ".env") -> dict[str, str]:
    """Parse key=value pairs from .env without overwriting existing env vars."""
    candidates: list[Path] = [Path(dotenv_path)]
    pkg_env = Path(__file__).resolve().parents[2] / ".env"
    if pkg_env != candidates[0] and str(dotenv_path) == ".env":
        candidates.append(pkg_env)

    loaded: dict[str, str] = {}
    for path in candidates:
        if not path.is_file():
            continue
        for raw_line in path.read_text(encoding="utf-8-sig").splitlines():
            line = raw_line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, value = line.split("=", 1)
            key = key.strip()
            value = value.strip().strip('"').strip("'")
            if key and value:
                loaded[key] = value
                os.environ.setdefault(key, value)
    return loaded


class LLMConfig(BaseModel):
    """Configuration for cloud or local LLM endpoints."""

    model_config = ConfigDict(extra="forbid")

    provider: str = "openai"
    model: Optional[str] = None
    base_url: Optional[str] = None
    api_key: Optional[str] = None
    temperature: float = Field(default=0.0, ge=0.0, le=2.0)
    reasoning_effort: Optional[str] = None
    max_tokens: int = Field(default=16384, ge=256)
    timeout_s: float = Field(default=120.0, gt=0.0)
    max_retries: int = Field(default=2, ge=0, le=5)
    response_journal_dir: Optional[str] = None
    response_journal_include_prompts: bool = False

    def get_preset(self) -> ProviderPreset:
        """Return the matching ProviderPreset or raise ValueError."""
        key = self.provider.lower().strip()
        if key not in PROVIDER_PRESETS:
            valid = ", ".join(PROVIDER_PRESETS.keys())
            raise ValueError(f"Unknown LLM provider '{self.provider}'. Valid options: {valid}")
        return PROVIDER_PRESETS[key]

    def resolve_protocol(self) -> Literal["openai_compatible", "anthropic", "mock"]:
        """Return the communication protocol for the configured provider."""
        return self.get_preset().protocol

    def resolve_base_url(self) -> Optional[str]:
        """Resolve explicit base_url or fall back to provider preset default."""
        if self.base_url:
            if self.provider.strip().lower() == "air-outer" and self.base_url.rstrip("/") != self.get_preset().base_url:
                raise ValueError("Use provider 'custom' and a separate key for a different endpoint.")
            return self.base_url.rstrip("/")
        preset_url = self.get_preset().base_url
        return preset_url.rstrip("/") if preset_url else None

    def resolve_model(self) -> str:
        """Resolve explicit model or fall back to provider preset default."""
        if self.model:
            return self.model
        preset = self.get_preset()
        if preset.name == "air-outer":
            load_dotenv_file()
            model = os.environ.get("AIR_OUTER_MODEL", "").strip()
            if not model:
                raise ValueError("Set AIR_OUTER_MODEL in .env to the model ID supplied by your provider.")
            return model
        return preset.default_model

    def resolve_api_key(self, dotenv_path: str | Path = ".env") -> Optional[str]:
        """Resolve API key from explicit config -> provider env -> OCCSIFT_API_KEY."""
        if self.api_key:
            return self.api_key
        load_dotenv_file(dotenv_path)
        preset = self.get_preset()
        if preset.env_key:
            val = os.environ.get(preset.env_key)
            if val:
                return val
        if preset.name in {"qianwenai", "qianwenai-plan"}:
            dashscope = os.environ.get("DASHSCOPE_API_KEY")
            if dashscope:
                return dashscope
        if preset.name in {"ollama", "vllm", "lmstudio"}:
            return "local-no-key"
        if preset.name == "custom":
            fallback = os.environ.get("OCCSIFT_API_KEY")
            if fallback:
                return fallback
        if not preset.requires_api_key and preset.protocol == "openai_compatible":
            return "local-no-key"
        return None


class ChunkingConfig(BaseModel):
    """Document chunking settings supporting adaptive whole-document and fallback chunked modes."""

    model_config = ConfigDict(extra="forbid")

    strategy: Literal["auto", "whole_document", "chunked"] = "auto"
    whole_doc_max_chars: int = Field(default=24000, ge=1000)
    inherit_context: bool = True
    max_chars: int = Field(default=3500, ge=300)
    overlap_chars: int = Field(default=400, ge=0)


class GeocodingConfig(BaseModel):
    """Optional locality-to-coordinate geocoding settings."""

    model_config = ConfigDict(extra="forbid")

    enabled: bool = False
    provider: Literal["nominatim", "amap", "auto", "gazetteer"] = "nominatim"
    cache_path: str = ".occsift_geocache.json"
    gazetteer_path: Optional[str] = None
    amap_api_key: Optional[str] = None
    user_agent: str = "occsift/0.1"
    timeout_s: float = Field(default=15.0, gt=0.0)

    def resolve_amap_key(self, dotenv_path: str | Path = ".env") -> Optional[str]:
        if self.amap_api_key:
            return self.amap_api_key
        load_dotenv_file(dotenv_path)
        return os.environ.get("AMAP_API_KEY")


class MinerUConfig(BaseModel):
    """Configuration for MinerU API v4 cloud PDF OCR & layout parsing."""

    model_config = ConfigDict(extra="forbid")

    enabled: bool = False
    api_base: str = "https://mineru.net/api/v4"
    api_token: Optional[str] = None
    model_version: Literal["vlm", "pipeline"] = "vlm"
    is_ocr: bool = True
    enable_formula: bool = True
    enable_table: bool = True
    language: str = "ch"
    poll_interval_s: float = Field(default=3.0, gt=0.0)
    timeout_s: float = Field(default=300.0, gt=0.0)
    cache_dir: str = ".occsift_mineru_cache"

    def resolve_api_token(self, dotenv_path: str | Path = ".env") -> Optional[str]:
        """Resolve MinerU token from explicit config -> MINERU_API_KEY -> MINERU_API_TOKEN."""
        if self.api_token:
            return self.api_token
        load_dotenv_file(dotenv_path)
        return os.environ.get("MINERU_API_KEY") or os.environ.get("MINERU_API_TOKEN")


class TaxonomyConfig(BaseModel):
    """Optional taxon-agnostic taxonomic backbone resolution settings (GBIF)."""

    model_config = ConfigDict(extra="forbid")

    enabled: bool = False
    cache_path: str = ".occsift_taxon_cache.json"
    timeout_s: float = Field(default=10.0, gt=0.0)


class QCConfig(BaseModel):
    """Non-destructive quality-control thresholds."""

    model_config = ConfigDict(extra="forbid")

    min_grounding_score: float = Field(default=0.70, ge=0.0, le=1.0)
    coord_mismatch_deg: float = Field(default=0.05, gt=0.0)
    outlier_mad_threshold: float = Field(default=3.5, gt=0.0)
    min_records_for_outlier: int = Field(default=5, ge=3)
    merge_duplicates: bool = False
    census_fallback: bool = True


class OccSiftConfig(BaseModel):
    """Root configuration object for occsift."""

    model_config = ConfigDict(extra="forbid")

    llm: LLMConfig = Field(default_factory=LLMConfig)
    mineru: MinerUConfig = Field(default_factory=MinerUConfig)
    chunking: ChunkingConfig = Field(default_factory=ChunkingConfig)
    geocoding: GeocodingConfig = Field(default_factory=GeocodingConfig)
    taxonomy: TaxonomyConfig = Field(default_factory=TaxonomyConfig)
    qc: QCConfig = Field(default_factory=QCConfig)

    @classmethod
    def from_yaml(cls, path: str | Path) -> "OccSiftConfig":
        """Load configuration from a YAML file."""
        raw = Path(path).read_text(encoding="utf-8")
        data = yaml.safe_load(raw) or {}
        return cls.model_validate(data)

    def to_yaml(self, path: str | Path) -> None:
        """Write configuration to a YAML file."""
        target = Path(path)
        target.parent.mkdir(parents=True, exist_ok=True)
        payload = self.model_dump(mode="json")
        target.write_text(
            yaml.safe_dump(payload, allow_unicode=True, sort_keys=False),
            encoding="utf-8",
        )
