"""Candidate-block completeness auditing for document extraction."""

from __future__ import annotations

import re

from occsift.parsers.document import ensure_document_blocks
from occsift.schemas import (
    BlockCoverage,
    DocumentBlock,
    DocumentCoverageReport,
    OccurrenceRecord,
    ParsedDocument,
)

_TAXON_RE = re.compile(
    r"(?<![A-Za-z])[A-Z][a-z]+ [a-z][a-z-]+|(?<![A-Za-z])[A-Z]\.\s+[a-z][a-z-]+|"
    r"物种|学名|分类|标本|taxon|species",
    re.IGNORECASE,
)
_PLACE_RE = re.compile(
    r"locality|station|sampling site|coordinates?|material examined|type locality|distribution|"
    r"recorded|collected|observed|specimen|产地|地点|坐标|采样点|样点|采集|分布|记录",
    re.IGNORECASE,
)


def _normalize(text: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[^\w\u4e00-\u9fff]+", " ", text.lower())).strip()


def _is_candidate(block: DocumentBlock) -> bool:
    if block.block_type in {"table", "caption", "figure"}:
        return True
    if block.block_type == "heading":
        return False
    return bool(_TAXON_RE.search(block.text) and _PLACE_RE.search(block.text))


def _record_matches_block(record: OccurrenceRecord, block: DocumentBlock) -> bool:
    if block.block_id in record.source_block_ids:
        return True
    if record.page_end < block.page_start or record.page_start > block.page_end:
        return False
    normalized_block = _normalize(block.text)
    normalized_name = _normalize(record.scientific_name)
    if normalized_name and normalized_name in normalized_block:
        return True
    quote = _normalize(record.verbatim_quote or "")
    return bool(quote and quote in normalized_block)


def audit_document_coverage(
    doc: ParsedDocument,
    records: list[OccurrenceRecord],
    parser_name: str,
) -> DocumentCoverageReport:
    ensure_document_blocks(doc)
    coverage: list[BlockCoverage] = []
    for block in doc.blocks:
        candidate = _is_candidate(block)
        matched = [record for record in records if _record_matches_block(record, block)] if candidate else []
        if not candidate:
            status = "no_occurrence"
        elif matched:
            status = "extracted"
        else:
            status = "needs_review"
        coverage.append(
            BlockCoverage(
                block_id=block.block_id,
                page_start=block.page_start,
                page_end=block.page_end,
                block_type=block.block_type,
                candidate=candidate,
                status=status,
                n_records=len(matched),
                parser=parser_name,
            )
        )
    candidate_blocks = sum(item.candidate for item in coverage)
    extracted_blocks = sum(item.status == "extracted" for item in coverage)
    needs_review_blocks = sum(item.status == "needs_review" for item in coverage)
    failed_blocks = sum(item.status == "failed" for item in coverage)
    return DocumentCoverageReport(
        total_blocks=len(coverage),
        candidate_blocks=candidate_blocks,
        extracted_blocks=extracted_blocks,
        needs_review_blocks=needs_review_blocks,
        failed_blocks=failed_blocks,
        coverage_rate=round(extracted_blocks / candidate_blocks, 4) if candidate_blocks else 1.0,
        blocks=coverage,
    )
