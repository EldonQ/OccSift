"""Structured LLM extraction with JSON validation and retry."""

from __future__ import annotations

import json
import re
from typing import Optional

from pydantic import ValidationError

from occsift.pipeline.evidence_graph import EvidenceGraphBuilder
from occsift.llm.base import BaseLLMClient
from occsift.llm.prompts import SYSTEM_PROMPT, build_user_prompt
from occsift.pipeline.provenance import relation_excerpt
from occsift.schemas import DocumentBlock, RawExtractedRecord, TextChunk


def _normalized(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip().lower()


def _resolve_source_block(chunk: TextChunk, record: RawExtractedRecord) -> DocumentBlock | None:
    if record.source_block_id in chunk.block_ids:
        return next((block for block in chunk.source_blocks if block.block_id == record.source_block_id), None)
    quote = _normalized(record.verbatim_quote or record.verbatim_locality or "")
    candidates = []
    for block in chunk.source_blocks:
        if record.page_start is not None and record.page_end is not None:
            if block.page_end < record.page_start or block.page_start > record.page_end:
                continue
        excerpt = relation_excerpt(record.verbatim_quote or "", block.text) if record.verbatim_quote else None
        if excerpt:
            candidates.append((2 + len(excerpt), block))
        elif quote and quote in _normalized(block.text):
            candidates.append((2, block))
        elif record.page_start is not None and block.page_start <= record.page_start <= block.page_end:
            candidates.append((1, block))
    if not candidates:
        return None
    return max(candidates, key=lambda item: item[0])[1]


def _strip_json_fences(raw: str) -> str:
    # Remove reasoning blocks produced by thinking models (e.g., Qwen4, DeepSeek-R1)
    cleaned = re.sub(r"<think>.*?</think>", "", raw, flags=re.DOTALL | re.IGNORECASE).strip()
    fence_match = re.search(r"```(?:json)?\s*\n?(.*?)\n?```", cleaned, re.DOTALL | re.IGNORECASE)
    if fence_match:
        cleaned = fence_match.group(1).strip()
    start = cleaned.find("{")
    end = cleaned.rfind("}")
    if start != -1 and end > start:
        cleaned = cleaned[start : end + 1]
    return cleaned


def _salvage_record_objects(raw: str) -> list[dict[str, object]]:
    objects: list[dict[str, object]] = []
    for start, char in enumerate(raw):
        if char != "{":
            continue
        depth = 0
        in_string = False
        escaped = False
        for end in range(start, len(raw)):
            current = raw[end]
            if in_string:
                if escaped:
                    escaped = False
                elif current == "\\":
                    escaped = True
                elif current == '"':
                    in_string = False
                continue
            if current == '"':
                in_string = True
            elif current == "{":
                depth += 1
            elif current == "}":
                depth -= 1
                if depth == 0:
                    try:
                        candidate = json.loads(raw[start : end + 1])
                    except json.JSONDecodeError:
                        break
                    if isinstance(candidate, dict) and "scientific_name" in candidate:
                        objects.append(candidate)
                    break
    return objects


def extract_chunk_records(
    chunk: TextChunk,
    llm_client: BaseLLMClient,
    max_retries: int = 2,
    graph_builder: Optional[EvidenceGraphBuilder] = None,
) -> list[RawExtractedRecord]:
    """Extract and schema-validate raw occurrence records from one TextChunk."""
    base_user_prompt = build_user_prompt(chunk)
    user_prompt = base_user_prompt
    last_error: Exception | None = None

    for attempt in range(max_retries + 1):
        raw_response = llm_client.complete_json(SYSTEM_PROMPT, user_prompt)
        try:
            cleaned = _strip_json_fences(raw_response)
            try:
                payload = json.loads(cleaned)
            except json.JSONDecodeError:
                payload = {"records": _salvage_record_objects(raw_response)}
                if not payload["records"]:
                    raise
            if isinstance(payload, list):
                payload = {"records": payload}
            if not isinstance(payload, dict) or not isinstance(payload.get("records"), list):
                raise TypeError("Expected a JSON object with a records list")
            valid_records: list[RawExtractedRecord] = []
            invalid_count = 0
            first_error: Exception | None = None
            for item in payload["records"]:
                try:
                    valid_records.append(RawExtractedRecord.model_validate(item))
                except (ValidationError, TypeError) as exc:
                    invalid_count += 1
                    if first_error is None:
                        first_error = exc
            if payload["records"] and not valid_records:
                detail = f": {first_error}" if first_error is not None else ""
                raise ValueError(f"No valid records in model response ({invalid_count} invalid){detail}")
            for index, record in enumerate(valid_records, start=1):
                record.record_id = f"{chunk.doc_id}_{chunk.chunk_id}_r{index:04d}"
                source_block = _resolve_source_block(chunk, record)
                if source_block is not None and record.verbatim_quote:
                    excerpt = relation_excerpt(
                        record.verbatim_quote,
                        source_block.text,
                        record.scientific_name,
                        record.verbatim_locality,
                        record.verbatim_coordinates,
                    )
                    if excerpt:
                        record.verbatim_quote = excerpt
                record.source_block_id = source_block.block_id if source_block else chunk.chunk_id
                record.context_block_ids = list(
                    source_block.context_block_ids if source_block else chunk.context_block_ids
                )
                if graph_builder is not None:
                    graph_builder.add_record(
                        record,
                        record.record_id,
                        source_block.page_start if source_block else chunk.page_start,
                        source_block.page_end if source_block else chunk.page_end,
                        record.source_block_id,
                    )
            return valid_records
        except (json.JSONDecodeError, ValidationError, TypeError, ValueError) as exc:
            last_error = exc
            user_prompt = (
                f"{base_user_prompt}\n\n"
                f"Previous response failed JSON/schema validation ({exc}). "
                "Return strictly valid JSON matching {\"records\": [...]} with no markdown fences."
            )
            if attempt >= max_retries:
                break

    raise ValueError(f"Failed to parse valid ExtractionBatch after {max_retries + 1} attempts: {last_error}")
