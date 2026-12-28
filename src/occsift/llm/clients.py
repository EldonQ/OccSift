"""Cloud, local, and deterministic mock LLM client implementations."""

from __future__ import annotations

import json
import re
import time
from collections.abc import Callable
from typing import Optional

import httpx

from occsift.config import LLMConfig
from occsift.llm.base import BaseLLMClient


def strip_json_fences(raw: str) -> str:
    """Remove thinking blocks and markdown code fences, trimming to outermost JSON object."""
    cleaned = re.sub(r"<think>.*?</think>", "", raw, flags=re.DOTALL | re.IGNORECASE).strip()
    fence_match = re.search(r"```(?:json)?\s*\n?(.*?)\n?```", cleaned, re.DOTALL | re.IGNORECASE)
    if fence_match:
        cleaned = fence_match.group(1).strip()
    start = cleaned.find("{")
    end = cleaned.rfind("}")
    if start != -1 and end > start:
        cleaned = cleaned[start : end + 1]
    return cleaned


_strip_json_fences = strip_json_fences


def _post_with_retry(
    client: httpx.Client,
    url: str,
    headers: dict[str, str],
    payload: dict[str, object],
    max_retries: int,
) -> httpx.Response:
    for attempt in range(max_retries + 1):
        try:
            response = client.post(url, headers=headers, json=payload)
        except httpx.RequestError:
            if attempt >= max_retries:
                raise
            time.sleep(min(30.0, 2 ** attempt))
            continue
        if response.status_code == 429 or response.status_code >= 500:
            if attempt >= max_retries:
                return response
            retry_after = response.headers.get("retry-after")
            delay = min(30.0, float(retry_after)) if retry_after and retry_after.isdigit() else min(30.0, 2 ** attempt)
            time.sleep(delay)
            continue
        return response
    raise RuntimeError("unreachable")


class OpenAICompatibleClient(BaseLLMClient):
    """Client for OpenAI and OpenAI-compatible cloud/local endpoints (DeepSeek, Qwen, Gemini, Ollama, vLLM, LM Studio)."""

    def __init__(
        self,
        base_url: str,
        model: str,
        api_key: Optional[str] = None,
        temperature: float = 0.0,
        reasoning_effort: Optional[str] = None,
        max_tokens: int = 4096,
        timeout_s: float = 120.0,
        max_retries: int = 2,
        response_journal_dir: Optional[str] = None,
        response_journal_include_prompts: bool = False,
        on_token: Optional[Callable[[str], None]] = None,
    ) -> None:
        super().__init__(response_journal_dir, response_journal_include_prompts)
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.api_key = api_key or "local-no-key"
        self.temperature = temperature
        self.reasoning_effort = reasoning_effort
        self.max_tokens = max_tokens
        self.timeout_s = timeout_s
        self.max_retries = max(0, max_retries)
        self.on_token = on_token

    def _headers(self) -> dict[str, str]:
        return {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }

    def complete_json(self, system_prompt: str, user_prompt: str) -> str:
        url = f"{self.base_url}/chat/completions"
        payload: dict[str, object] = {
            "model": self.model,
            "temperature": self.temperature,
            "max_tokens": self.max_tokens,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            "response_format": {"type": "json_object"},
        }
        if self.reasoning_effort is not None:
            payload["reasoning_effort"] = self.reasoning_effort
        if self.on_token is not None:
            return self._complete_json_streaming(url, payload, system_prompt, user_prompt)
        try:
            with httpx.Client(timeout=self.timeout_s) as client:
                resp = _post_with_retry(client, url, self._headers(), payload, self.max_retries)
                if self.max_retries and resp.status_code == 400 and "response_format" in resp.text.lower():
                    # Some local OpenAI-compatible servers reject response_format=json_object
                    payload.pop("response_format", None)
                    resp = _post_with_retry(client, url, self._headers(), payload, self.max_retries)
                resp.raise_for_status()
                data = resp.json()
            usage = data.get("usage") or {}
            self.last_usage = {
                "prompt_tokens": int(usage.get("prompt_tokens", 0) or 0),
                "completion_tokens": int(usage.get("completion_tokens", 0) or 0),
                "total_tokens": int(usage.get("total_tokens", 0) or 0),
            }
            content = data["choices"][0]["message"]["content"]
            self._journal_response(
                {
                    "provider": "openai_compatible",
                    "model": data.get("model", self.model),
                    "response_id": data.get("id"),
                    "status": "ok",
                    "raw_response": content,
                    "usage": self.last_usage,
                    "system_prompt": system_prompt,
                    "user_prompt": user_prompt,
                }
            )
            return content
        except Exception as exc:
            self._journal_response(
                {
                    "provider": "openai_compatible",
                    "model": self.model,
                    "status": "error",
                    "error": f"{type(exc).__name__}: {exc}",
                    "system_prompt": system_prompt,
                    "user_prompt": user_prompt,
                }
            )
            raise

    def _complete_json_streaming(
        self,
        url: str,
        base_payload: dict[str, object],
        system_prompt: str,
        user_prompt: str,
    ) -> str:
        payload = dict(base_payload)
        payload["stream"] = True
        payload["stream_options"] = {"include_usage": True}
        try:
            content_parts: list[str] = []
            response_model = self.model
            response_id: Optional[str] = None
            usage: dict[str, object] = {}

            with httpx.Client(timeout=self.timeout_s) as client:
                dropped_compat = False
                for attempt in range(self.max_retries + 1):
                    try:
                        with client.stream("POST", url, headers=self._headers(), json=payload) as resp:
                            if resp.status_code == 400 and not dropped_compat:
                                body_low = resp.read().decode("utf-8", errors="replace").lower()
                                modified = False
                                if "stream_options" in body_low and "stream_options" in payload:
                                    payload.pop("stream_options", None)
                                    modified = True
                                if "response_format" in body_low and "response_format" in payload:
                                    payload.pop("response_format", None)
                                    modified = True
                                if modified:
                                    dropped_compat = True
                                    continue
                            if resp.status_code == 429 or resp.status_code >= 500:
                                if attempt < self.max_retries:
                                    retry_after = resp.headers.get("retry-after")
                                    delay = (
                                        min(30.0, float(retry_after))
                                        if retry_after and retry_after.isdigit()
                                        else min(30.0, 2 ** attempt)
                                    )
                                    time.sleep(delay)
                                    continue
                            resp.raise_for_status()
                            ctype = (resp.headers.get("content-type") or "").lower()
                            if "text/event-stream" not in ctype:
                                data = json.loads(resp.read().decode("utf-8"))
                                response_model = data.get("model", self.model)
                                response_id = data.get("id")
                                usage = data.get("usage") or {}
                                text = data["choices"][0]["message"]["content"] or ""
                                if text and self.on_token is not None:
                                    self.on_token(text)
                                content_parts.append(text)
                            else:
                                for raw_line in resp.iter_lines():
                                    line = raw_line.strip()
                                    if not line or not line.startswith("data:"):
                                        continue
                                    data_str = line[5:].strip()
                                    if data_str == "[DONE]":
                                        break
                                    try:
                                        chunk = json.loads(data_str)
                                    except json.JSONDecodeError:
                                        continue
                                    if chunk.get("model"):
                                        response_model = chunk["model"]
                                    if chunk.get("id"):
                                        response_id = chunk["id"]
                                    if chunk.get("usage"):
                                        usage = chunk["usage"]
                                    for choice in chunk.get("choices") or []:
                                        delta = choice.get("delta") or {}
                                        piece = delta.get("content")
                                        if piece:
                                            content_parts.append(piece)
                                            if self.on_token is not None:
                                                self.on_token(piece)
                            break
                    except httpx.RequestError:
                        if attempt >= self.max_retries:
                            raise
                        time.sleep(min(30.0, 2 ** attempt))
                        content_parts.clear()

            content = "".join(content_parts)
            self.last_usage = {
                "prompt_tokens": int(usage.get("prompt_tokens", 0) or 0),
                "completion_tokens": int(usage.get("completion_tokens", 0) or 0),
                "total_tokens": int(usage.get("total_tokens", 0) or 0),
            }
            self._journal_response(
                {
                    "provider": "openai_compatible",
                    "model": response_model,
                    "response_id": response_id,
                    "status": "ok",
                    "raw_response": content,
                    "usage": self.last_usage,
                    "system_prompt": system_prompt,
                    "user_prompt": user_prompt,
                }
            )
            return content
        except Exception as exc:
            self._journal_response(
                {
                    "provider": "openai_compatible",
                    "model": self.model,
                    "status": "error",
                    "error": f"{type(exc).__name__}: {exc}",
                    "system_prompt": system_prompt,
                    "user_prompt": user_prompt,
                }
            )
            raise

    def test_connection(self) -> tuple[bool, str]:
        try:
            with httpx.Client(timeout=min(self.timeout_s, 15.0)) as client:
                try:
                    models_resp = client.get(f"{self.base_url}/models", headers=self._headers())
                except httpx.RequestError:
                    models_resp = None
                if models_resp is not None and models_resp.status_code < 400:
                    return True, f"Connected to {self.base_url} (model={self.model})"
                # Fallback ping via tiny chat completion for servers without /models
                ping_payload = {
                    "model": self.model,
                    "max_tokens": 8,
                    "temperature": 0.0,
                    "messages": [{"role": "user", "content": "Reply with OK"}],
                }
                chat_resp = _post_with_retry(
                    client,
                    f"{self.base_url}/chat/completions",
                    self._headers(),
                    ping_payload,
                    self.max_retries,
                )
                if chat_resp.status_code < 400:
                    return True, f"Connected to {self.base_url} (model={self.model})"
                return False, f"HTTP {chat_resp.status_code}: {chat_resp.text[:240]}"
        except Exception as exc:
            return False, f"Connection failed: {exc}"


class AnthropicClient(BaseLLMClient):
    """Client for Anthropic Messages API."""

    def __init__(
        self,
        base_url: str,
        model: str,
        api_key: str,
        temperature: float = 0.0,
        max_tokens: int = 4096,
        timeout_s: float = 120.0,
        max_retries: int = 2,
        response_journal_dir: Optional[str] = None,
        response_journal_include_prompts: bool = False,
    ) -> None:
        super().__init__(response_journal_dir, response_journal_include_prompts)
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.api_key = api_key
        self.temperature = temperature
        self.max_tokens = max_tokens
        self.timeout_s = timeout_s
        self.max_retries = max(0, max_retries)

    def _headers(self) -> dict[str, str]:
        return {
            "x-api-key": self.api_key,
            "anthropic-version": "2023-06-01",
            "Content-Type": "application/json",
        }

    def complete_json(self, system_prompt: str, user_prompt: str) -> str:
        url = f"{self.base_url}/messages"
        payload = {
            "model": self.model,
            "max_tokens": self.max_tokens,
            "temperature": self.temperature,
            "system": system_prompt,
            "messages": [{"role": "user", "content": user_prompt}],
        }
        try:
            with httpx.Client(timeout=self.timeout_s) as client:
                resp = _post_with_retry(client, url, self._headers(), payload, self.max_retries)
                resp.raise_for_status()
                data = resp.json()
            usage = data.get("usage") or {}
            in_tok = int(usage.get("input_tokens", 0) or 0)
            out_tok = int(usage.get("output_tokens", 0) or 0)
            self.last_usage = {
                "prompt_tokens": in_tok,
                "completion_tokens": out_tok,
                "total_tokens": in_tok + out_tok,
            }
            blocks = data.get("content", [])
            text_parts = [b.get("text", "") for b in blocks if b.get("type") == "text"]
            content = "\n".join(text_parts)
            self._journal_response(
                {
                    "provider": "anthropic",
                    "model": data.get("model", self.model),
                    "response_id": data.get("id"),
                    "status": "ok",
                    "raw_response": content,
                    "usage": self.last_usage,
                    "system_prompt": system_prompt,
                    "user_prompt": user_prompt,
                }
            )
            return content
        except Exception as exc:
            self._journal_response(
                {
                    "provider": "anthropic",
                    "model": self.model,
                    "status": "error",
                    "error": f"{type(exc).__name__}: {exc}",
                    "system_prompt": system_prompt,
                    "user_prompt": user_prompt,
                }
            )
            raise

    def test_connection(self) -> tuple[bool, str]:
        try:
            with httpx.Client(timeout=min(self.timeout_s, 15.0)) as client:
                payload = {
                    "model": self.model,
                    "max_tokens": 8,
                    "temperature": 0.0,
                    "messages": [{"role": "user", "content": "OK"}],
                }
                resp = _post_with_retry(
                    client,
                    f"{self.base_url}/messages",
                    self._headers(),
                    payload,
                    self.max_retries,
                )
                if resp.status_code < 400:
                    return True, f"Connected to {self.base_url} (model={self.model})"
                return False, f"HTTP {resp.status_code}: {resp.text[:240]}"
        except Exception as exc:
            return False, f"Connection failed: {exc}"


class MockLLMClient(BaseLLMClient):
    """Deterministic offline extractor for tests, CI, and zero-cost pipeline demos."""

    def __init__(
        self,
        response_journal_dir: Optional[str] = None,
        response_journal_include_prompts: bool = False,
    ) -> None:
        super().__init__(response_journal_dir, response_journal_include_prompts)

    _BINOMIAL_RE = re.compile(r"\b([A-Z][a-z]{2,}\s+[a-z]{3,})\b")
    _ABBREV_RE = re.compile(r"\b([A-Z])\.\s+([a-z]{3,})\b")
    _NON_TAXA = {
        "Methods in",
        "Materials and",
        "Study Area",
        "Results and",
        "Document Title",
        "Section Header",
        "Mount Tianmu",
        "Nature Reserve",
        "National Park",
        "Field Survey",
        "South China",
        "East China",
        "North America",
        "Costa Rica",
        "New Zealand",
    }
    _NON_EPITHET_WORDS = {
        "the", "and", "for", "with", "from", "near", "that", "this", "were", "was",
        "are", "have", "has", "been", "into", "onto", "over", "under", "about",
        "individuals", "populations", "specimens", "detections", "records",
        "observations", "survey", "samples", "habitats", "juveniles", "adults",
        "vocal", "isolated", "second", "camera", "trap",
    }
    _NON_GENUS_WORDS = {
        "Additional", "Wild", "Adult", "Juvenile", "Second", "First", "Some",
        "Many", "Several", "These", "Those", "During", "Between", "Among",
        "However", "Although", "Specimens", "Individuals", "Populations",
    }
    _COORD_SNIPPET_RE = re.compile(
        r"(?:"
        r"(?:北纬|南纬|东经|西经)\s*\d+(?:\.\d+)?[°度](?:\s*\d+(?:\.\d+)?[′'分])?(?:\s*\d+(?:\.\d+)?[″\"秒])?"
        r"[\s,，;；]*"
        r"(?:北纬|南纬|东经|西经)\s*\d+(?:\.\d+)?[°度](?:\s*\d+(?:\.\d+)?[′'分])?(?:\s*\d+(?:\.\d+)?[″\"秒])?"
        r"|"
        r"[+-]?\d{1,3}(?:\.\d+)?\s*°\s*(?:\d+(?:\.\d+)?\s*[′']\s*)?(?:\d+(?:\.\d+)?\s*[″\"]\s*)?[NSns]"
        r"[\s,;]+"
        r"[+-]?\d{1,3}(?:\.\d+)?\s*°\s*(?:\d+(?:\.\d+)?\s*[′']\s*)?(?:\d+(?:\.\d+)?\s*[″\"]\s*)?[EWew]"
        r"|"
        r"[+-]?\d{1,2}\.\d{2,}\s*,\s*[+-]?\d{1,3}\.\d{2,}"
        r")"
    )
    _ELEV_RE = re.compile(r"(\d{1,4}(?:\.\d+)?)\s*(?:m\s*(?:a\.s\.l\.|asl|elevation)|米|海拔\s*(\d{1,4}(?:\.\d+)?)\s*m?)", re.I)
    _DATE_RE = re.compile(r"\b(\d{4}(?:[-/]\d{1,2}(?:[-/]\d{1,2})?)?)\b|(\d{4}\s*年\s*\d{1,2}\s*月(?:\s*\d{1,2}\s*日)?)")
    _LOC_EN_RE = re.compile(
        r"\b(?:collected\s+(?:at|in|from)|at|in|near|from)\s+((?:the\s+)?[A-Z][A-Za-z0-9\s,\-]{3,60}?)(?=\s*\(|\s*[.;]|\s+on\s+\d|\s+at\s+\d|\s+without\b|$)"
    )
    _LOC_ZH_RE = re.compile(r"(?:采集于|发现于|分布于|记录于|位于)([^，。；（）()]{2,35})")

    def complete_json(self, system_prompt: str, user_prompt: str) -> str:
        section_header = ""
        header_match = re.search(r"Section Header:\s*(.+)", user_prompt)
        if header_match:
            section_header = header_match.group(1).strip()

        body_match = re.search(r'Text:\s*\n"""\n(.*?)\n"""', user_prompt, re.DOTALL)
        body = body_match.group(1) if body_match else user_prompt

        # Track known full genera from section header and chunk body
        def _is_valid_binomial(cand: str) -> bool:
            if cand in self._NON_TAXA:
                return False
            parts = cand.split()
            if len(parts) < 2:
                return False
            if parts[0] in self._NON_GENUS_WORDS or parts[1] in self._NON_EPITHET_WORDS:
                return False
            return True

        known_genera: dict[str, str] = {}
        for source in (section_header, body):
            for m in self._BINOMIAL_RE.finditer(source):
                cand = m.group(1).strip()
                if _is_valid_binomial(cand):
                    genus = cand.split()[0]
                    known_genera.setdefault(genus[0], genus)

        default_species: Optional[str] = None
        for m in self._BINOMIAL_RE.finditer(section_header):
            cand = m.group(1).strip()
            if _is_valid_binomial(cand):
                default_species = cand
                break

        sentences = [
            s.strip()
            for s in re.split(r"(?:(?<=[!?。；\n])|(?<![A-Z]\.)(?<=\.)(?=\s|$))\s*", body)
            if s.strip() and not s.strip().startswith("#")
        ]
        records: list[dict[str, object]] = []
        current_species = default_species

        for sent in sentences:
            species_in_sent: Optional[str] = None
            for m in self._BINOMIAL_RE.finditer(sent):
                cand = m.group(1).strip()
                if _is_valid_binomial(cand):
                    species_in_sent = cand
                    current_species = cand
                    genus = cand.split()[0]
                    known_genera.setdefault(genus[0], genus)
                    break

            if species_in_sent is None:
                abbrev = self._ABBREV_RE.search(sent)
                if abbrev:
                    init, epithet = abbrev.group(1), abbrev.group(2)
                    if init in known_genera:
                        species_in_sent = f"{known_genera[init]} {epithet}"
                        current_species = species_in_sent

            coord_match = self._COORD_SNIPPET_RE.search(sent)
            loc_en = self._LOC_EN_RE.search(sent)
            loc_zh = self._LOC_ZH_RE.search(sent)
            has_occurrence_clue = bool(
                coord_match
                or loc_en
                or loc_zh
                or re.search(r"\b(collected|recorded|observed|sampled|specimen|found)\b", sent, re.I)
                or re.search(r"(采集|记录|发现|标本|样地)", sent)
            )
            target_species = species_in_sent or current_species
            if not target_species or not has_occurrence_clue:
                continue

            verbatim_coords = coord_match.group(0).strip() if coord_match else None
            locality = None
            if loc_zh:
                locality = loc_zh.group(1).strip()
            elif loc_en:
                locality = loc_en.group(1).strip(" ,")

            elev_m = None
            elev_match = self._ELEV_RE.search(sent)
            if elev_match:
                val = elev_match.group(1) or elev_match.group(2)
                if val:
                    elev_m = float(val)

            date_val = None
            date_match = self._DATE_RE.search(sent)
            if date_match:
                date_val = (date_match.group(1) or date_match.group(2)).strip()

            records.append(
                {
                    "scientific_name": target_species,
                    "vernacular_name": None,
                    "verbatim_locality": locality,
                    "country": None,
                    "state_province": None,
                    "verbatim_coordinates": verbatim_coords,
                    "decimal_latitude": None,
                    "decimal_longitude": None,
                    "event_date": date_val,
                    "elevation_m": elev_m,
                    "depth_m": None,
                    "verbatim_quote": sent,
                    "notes": "mock_extracted",
                }
            )

        response = json.dumps({"records": records}, ensure_ascii=False)
        self._journal_response(
            {
                "provider": "mock",
                "model": "mock-v1",
                "status": "ok",
                "raw_response": response,
                "usage": self.last_usage,
                "system_prompt": system_prompt,
                "user_prompt": user_prompt,
            }
        )
        return response

    def test_connection(self) -> tuple[bool, str]:
        return True, "MockLLMClient ready (offline deterministic mode)"


def create_llm_client(
    config: LLMConfig,
    on_token: Optional[Callable[[str], None]] = None,
) -> BaseLLMClient:
    """Instantiate the appropriate LLM client from unified LLMConfig."""
    protocol = config.resolve_protocol()
    if protocol == "mock":
        return MockLLMClient(
            response_journal_dir=config.response_journal_dir,
            response_journal_include_prompts=config.response_journal_include_prompts,
        )

    base_url = config.resolve_base_url()
    model = config.resolve_model()
    api_key = config.resolve_api_key()

    if not base_url:
        raise ValueError(
            f"Provider '{config.provider}' requires `base_url` to be configured."
        )

    if protocol == "anthropic":
        if not api_key:
            raise ValueError(
                "Anthropic provider requires an API key (set `llm.api_key` or ANTHROPIC_API_KEY)."
            )
        return AnthropicClient(
            base_url=base_url,
            model=model,
            api_key=api_key,
            temperature=config.temperature,
            max_tokens=config.max_tokens,
            timeout_s=config.timeout_s,
            max_retries=config.max_retries,
            response_journal_dir=config.response_journal_dir,
            response_journal_include_prompts=config.response_journal_include_prompts,
        )

    preset = config.get_preset()
    if preset.requires_api_key and not api_key:
        raise ValueError(
            f"Provider '{config.provider}' requires an API key "
            f"(set `llm.api_key` or environment variable {preset.env_key})."
        )

    return OpenAICompatibleClient(
        base_url=base_url,
        model=model,
        api_key=api_key,
        temperature=config.temperature,
        reasoning_effort=config.reasoning_effort,
        max_tokens=config.max_tokens,
        timeout_s=config.timeout_s,
        max_retries=config.max_retries,
        response_journal_dir=config.response_journal_dir,
        response_journal_include_prompts=config.response_journal_include_prompts,
        on_token=on_token,
    )
