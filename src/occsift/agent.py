"""Lean scope-aware extraction agent.

This module is deliberately small. It adds a scope-planner layer on top of the
existing extraction pipeline: identify target-study occurrence material,
exclude checklist/background/reference blocks, and let the existing pipeline
extract and audit only that target slice. The secondary evidence/relation
machinery is reused, not reimplemented.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from occsift.config import OccSiftConfig
from occsift.ingest import parse_document
from occsift.pipeline import ExtractionPipeline
from occsift.schemas import DocumentBlock, OccurrenceRecord, ParsedDocument

# Target-study material headings/paragraph starts. These are deliberately
# conservative; when no target block is found the caller can fall back to the
# fixed pipeline and record that fallback.
TARGET_RE = re.compile(
    r"(?:material\s+(?:examined|tipo|examinad[oa]s?|revisad[oa]s?|estudiad[oa]s?)|"
    r"type\s+material|specimens\s+examined|additional\s+material|ejemplares\s+examinad[oa]s|"
    r"localidad\s+tipo|type\s+locality|"
    r"\b(?:holotype|holotipo|paratypes?|paratipos?|syntypes?|sintipos?|lectotype|lectotipo)\s*[:：]|"
    r"检视标本|检查标本|研究标本|标本检查|模式标本|正模标本|副模标本|正模|副模|模式产地|采集地|产地)"
    ,
    re.IGNORECASE,
)
TARGET_SECTION_RE = re.compile(
    r"(material examined|type material|specimens examined|material tipo|material examinado|"
    r"material revisado|ejemplares examinados|type locality|localidad tipo|holotype|holotipo|paratypes|paratipos)",
    re.IGNORECASE,
)
EXCLUDE_SECTION_RE = re.compile(
    r"\b(references?|bibliograf[ií]a|referencias|literature cited|acknowledg\w*|agradec\w*|"
    r"conflict\w*|conflicto\w*|data availability|disponibilidad de datos|author contributions|"
    r"contribuciones|funding|financiamiento|ethics|ética|introduction|introducción|"
    r"materials? and methods?|materiales? y métodos?|abstract|resumen|summary)\b|"
    r"参考文献|致谢|引言|摘要|材料与方法|方法|讨论|结论",
    re.IGNORECASE,
)
BLOCK_EXCLUDE_RE = re.compile(r"^\s*(?:abstract|summary|resumen|摘要)\s*[:：]", re.IGNORECASE)
COORDINATE_RE = re.compile(
    r"\d+\s*[°º]\s*\d+|"
    r"\d+(?:\.\d+)?\s*[°º]\s*[NSEW]|"
    r"\d+\s*[°º]\s*\d+\s*['′]\s*\d+|"
    r"\d+(?:\.\d+)?\s*[NS]\s*[,;]?\s*\d+(?:\.\d+)?\s*[EW]",
    re.IGNORECASE,
)

SCOPE_PLANNER_SYSTEM = """You are the scope planner of a controlled species-occurrence extraction agent.
You receive candidate blocks from one paper. Select only blocks that contain target-study
occurrence evidence: the study's own examined specimens/collecting events, or type material
of species newly described or redescribed in this paper. Exclude checklists, keys, historic
type material of previously described species, comparative material, host/associated taxa,
distribution statements, bibliography and background. Return JSON only:
{"target_block_ids": ["..."], "reason": "..."}. Use only IDs present in the candidates."""


@dataclass
class ScopePlan:
    target_block_ids: list[str]
    heading_block_ids: list[str]
    target_blocks: int
    target_chars: int
    excluded_blocks: int
    method: str = "deterministic-target-prefix"
    target_page_range: tuple[int, int] | None = None


def _target_blocks(doc: ParsedDocument, include_coordinate_candidates: bool = False) -> list[DocumentBlock]:
    targets: list[DocumentBlock] = []
    for block in doc.blocks:
        if block.block_type == "heading":
            continue
        if EXCLUDE_SECTION_RE.search(block.section_header):
            continue
        if BLOCK_EXCLUDE_RE.search(block.text):
            continue
        if TARGET_RE.search(block.text) or (
            include_coordinate_candidates and COORDINATE_RE.search(block.text)
        ):
            targets.append(block)
    return targets


def plan_scope(doc: ParsedDocument, include_coordinate_candidates: bool = False) -> ScopePlan:
    """Select target material blocks and the heading context that scopes them."""
    targets = _target_blocks(doc, include_coordinate_candidates=include_coordinate_candidates)
    heading_ids: set[str] = set()
    for block in targets:
        heading_ids.update(block.context_block_ids)
    heading_ids.update(
        block.block_id
        for block in doc.blocks
        if block.block_type == "heading"
        and TARGET_SECTION_RE.search(block.text)
        and not EXCLUDE_SECTION_RE.search(block.text)
    )
    target_ids = {block.block_id for block in targets}
    target_ids.update(heading_ids)
    pages = [block.page_start for block in targets if block.block_type != "heading"]
    return ScopePlan(
        target_block_ids=[block.block_id for block in targets],
        heading_block_ids=sorted(heading_ids),
        target_blocks=len(targets),
        target_chars=sum(len(block.text) for block in targets),
        excluded_blocks=max(0, len(doc.blocks) - len(target_ids)),
        target_page_range=(min(pages), max(pages)) if pages else None,
    )


def plan_scope_with_llm(
    doc: ParsedDocument,
    planner_client,
    include_coordinate_candidates: bool = False,
) -> ScopePlan:
    """Use the deterministic candidates plus one LLM scope decision.

    The LLM sees only unlabelled block snippets, not reference labels or model
    predictions. Invalid/empty selections fall back to the deterministic plan.
    """
    deterministic = plan_scope(doc, include_coordinate_candidates=include_coordinate_candidates)
    candidates = _target_blocks(doc, include_coordinate_candidates=include_coordinate_candidates)
    if not candidates:
        return ScopePlan(**{**deterministic.__dict__, "method": "deterministic-target-prefix"})
    user_payload = {
        "paper_title": doc.title,
        "target_unit": "explicit species-locality-coordinate target-study occurrence",
        "candidates": [
            {
                "block_id": block.block_id,
                "page": block.page_start,
                "section": block.section_header,
                "text": " ".join(block.text.split())[:700],
            }
            for block in candidates
        ],
    }
    try:
        raw = planner_client.complete_json(SCOPE_PLANNER_SYSTEM, json.dumps(user_payload, ensure_ascii=False))
        payload = json.loads(raw)
        candidate_ids = {block.block_id for block in candidates}
        selected = [str(item) for item in payload.get("target_block_ids", []) if str(item) in candidate_ids]
        if not selected:
            return ScopePlan(**{**deterministic.__dict__, "method": "llm-planner-fallback-deterministic"})
        block_map = {block.block_id: block for block in doc.blocks}
        selected_blocks = [block_map[item] for item in selected if item in block_map]
        heading_ids: set[str] = set()
        for block in selected_blocks:
            heading_ids.update(block.context_block_ids)
        target_ids = {block.block_id for block in selected_blocks}
        total_kept = len(target_ids | heading_ids)
        pages = [block.page_start for block in selected_blocks]
        return ScopePlan(
            target_block_ids=[block.block_id for block in selected_blocks],
            heading_block_ids=sorted(heading_ids),
            target_blocks=len(selected_blocks),
            target_chars=sum(len(block.text) for block in selected_blocks),
            excluded_blocks=max(0, len(doc.blocks) - total_kept),
            method="llm-planner",
            target_page_range=(min(pages), max(pages)) if pages else None,
        )
    except Exception:
        return ScopePlan(**{**deterministic.__dict__, "method": "llm-planner-fallback-error"})


def filtered_document(doc: ParsedDocument, plan: ScopePlan) -> ParsedDocument:
    """Return a document containing only target material plus heading context."""
    keep = set(plan.target_block_ids) | set(plan.heading_block_ids)
    if not keep:
        return doc
    filtered = doc.model_copy(deep=True)
    filtered.blocks = [block for block in doc.blocks if block.block_id in keep]
    return filtered


class AgenticExtractor:
    """Scope-first extraction orchestration around the existing pipeline."""

    def __init__(
        self,
        config: Optional[OccSiftConfig] = None,
        use_llm_planner: bool = True,
        use_coverage_review: bool = True,
        use_coordinate_candidates: bool = False,
    ) -> None:
        self.config = config or OccSiftConfig()
        self.pipeline = ExtractionPipeline(self.config)
        self.use_llm_planner = use_llm_planner
        self.use_coverage_review = use_coverage_review
        self.use_coordinate_candidates = use_coordinate_candidates
        self.last_scope_plan: Optional[ScopePlan] = None
        self.last_filtered_document: Optional[ParsedDocument] = None
        self.last_coverage_report = None
        self.last_review_coverage_report = None
        self.review_target_blocks: list[str] = []
        self.review_records = 0
        self.last_mode: str = "agent-target-scope"
        self.last_document: Optional[ParsedDocument] = None

    def extract_file(self, path: str | Path, doc_id: Optional[str] = None) -> list[OccurrenceRecord]:
        """Plan a target scope, then extract only that slice with the existing pipeline.

        If no plausible target material is found, fall back to the fixed pipeline
        and record the fallback in ``last_mode``. This keeps the method usable on
        documents whose headings differ while making the scope decision visible.
        """
        file_path = Path(path)
        doc = parse_document(
            file_path,
            doc_id=doc_id,
            mineru_config=self.config.mineru,
            mineru_client=self.pipeline.mineru_client,
        )
        self.last_document = doc
        plan = (
            plan_scope_with_llm(
                doc,
                self.pipeline.llm_client,
                include_coordinate_candidates=self.use_coordinate_candidates,
            )
            if self.use_llm_planner
            else plan_scope(doc, include_coordinate_candidates=self.use_coordinate_candidates)
        )
        self.last_scope_plan = plan
        if not plan.target_block_ids:
            self.last_mode = "fallback-fixed-pipeline-no-target-blocks"
            return self.pipeline.extract_file(file_path, doc_id=doc_id)
        scoped = filtered_document(doc, plan)
        self.last_filtered_document = scoped
        self.last_mode = "agent-target-scope"
        records = self.pipeline.extract_document(scoped)
        self.last_coverage_report = self.pipeline.last_coverage_report

        # One coverage-loop pass: unresolved target blocks are re-read in
        # isolation with their heading context. This is the agent's explicit
        # "inspect coverage, then retry the gap" action; it is not a broad
        # second extraction of the whole paper.
        if self.last_coverage_report is not None:
            target_ids = set(plan.target_block_ids)
            unresolved = [
                item.block_id
                for item in self.last_coverage_report.blocks
                if item.block_id in target_ids and item.status in {"needs_review", "failed"}
            ]
        else:
            unresolved = []
        self.review_target_blocks = unresolved
        if unresolved and self.use_coverage_review:
            block_map = {block.block_id: block for block in scoped.blocks}
            keep_ids = set(unresolved)
            for block_id in unresolved:
                block = block_map.get(block_id)
                if block is not None:
                    keep_ids.update(block.context_block_ids)
            review = scoped.model_copy(deep=True)
            review.doc_id = f"{scoped.doc_id}_coverage_review"
            review.blocks = [block for block in scoped.blocks if block.block_id in keep_ids]
            review_records = self.pipeline.extract_document(review)
            self.last_review_coverage_report = self.pipeline.last_coverage_report
            self.review_records = len(review_records)
            records.extend(review_records)
            self.last_mode = "agent-target-scope-coverage-review"
        return records

    def scope_summary(self) -> dict[str, object]:
        plan = self.last_scope_plan
        return {
            "mode": self.last_mode,
            "target_blocks": plan.target_blocks if plan else 0,
            "target_chars": plan.target_chars if plan else 0,
            "target_page_range": list(plan.target_page_range) if plan and plan.target_page_range else None,
            "excluded_blocks": plan.excluded_blocks if plan else 0,
            "planner": plan.method if plan else None,
            "coverage_review_blocks": len(self.review_target_blocks),
            "coverage_review_records": self.review_records,
        }
