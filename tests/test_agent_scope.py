"""Tests for the lean scope-aware extraction agent."""
from __future__ import annotations

import json

from occsift.agent import filtered_document, plan_scope, plan_scope_with_llm
from occsift.schemas import DocumentBlock, PageContent, ParsedDocument


def _doc() -> ParsedDocument:
    pages = [PageContent(page_number=1, text="Material examined. Example species 10.0N, 20.0E")]
    return ParsedDocument(
        doc_id="doc",
        source_path="doc.pdf",
        title="Test paper",
        pages=pages,
        blocks=[
            DocumentBlock(
                block_id="h1",
                page_start=1,
                page_end=1,
                block_type="heading",
                heading_level=2,
                text="Material examined",
                section_header="Material examined",
            ),
            DocumentBlock(
                block_id="b1",
                page_start=1,
                page_end=1,
                block_type="text",
                text="Material examined. Exemplar species, 10.0N, 20.0E.",
                section_header="Material examined",
                context_block_ids=["h1"],
            ),
            DocumentBlock(
                block_id="b2",
                page_start=1,
                page_end=1,
                block_type="text",
                text="Checklist of all species, including exemplar species.",
                section_header="Checklist",
            ),
            DocumentBlock(
                block_id="b3",
                page_start=1,
                page_end=1,
                block_type="text",
                text="Discussion of the species and its distribution.",
                section_header="Discussion",
            ),
        ],
    )


def test_plan_scope_selects_target_material_and_heading_context() -> None:
    plan = plan_scope(_doc())
    assert plan.target_block_ids == ["b1"]
    assert "h1" in plan.heading_block_ids
    assert plan.target_blocks == 1
    assert plan.target_chars == len("Material examined. Exemplar species, 10.0N, 20.0E.")
    assert plan.excluded_blocks == 2


def test_filtered_document_keeps_only_target_and_context() -> None:
    doc = _doc()
    filtered = filtered_document(doc, plan_scope(doc))
    assert [block.block_id for block in filtered.blocks] == ["h1", "b1"]
    assert filtered.pages == doc.pages
    assert doc.blocks != filtered.blocks  # original document is not mutated


def test_no_target_blocks_produces_empty_scope() -> None:
    doc = _doc()
    doc.blocks = [block for block in doc.blocks if block.block_id not in {"b1", "h1"}]
    plan = plan_scope(doc)
    assert plan.target_block_ids == []
    filtered = filtered_document(doc, plan)
    assert len(filtered.blocks) == len(doc.blocks)


def test_spanish_material_labels_and_section_exclusions() -> None:
    pages = [PageContent(page_number=1, text="Material tipo y Holotipo")]
    doc = ParsedDocument(
        doc_id="doc",
        source_path="doc.pdf",
        title="Artículo de prueba",
        pages=pages,
        blocks=[
            DocumentBlock(
                block_id="h1",
                page_start=1,
                page_end=1,
                block_type="heading",
                heading_level=2,
                text="RESULTADOS",
                section_header="RESULTADOS",
            ),
            DocumentBlock(
                block_id="b1",
                page_start=1,
                page_end=1,
                block_type="text",
                text="Género Ejemplo. Material tipo: México: Zacatecas: Holotipo ♂ (CNAN-T01621), 21.663°N, 102.999°W.",
                section_header="RESULTADOS",
                context_block_ids=["h1"],
            ),
            DocumentBlock(
                block_id="b2",
                page_start=1,
                page_end=1,
                block_type="text",
                text="Holotipo: se describe la localidad tipo en el texto.",
                section_header="RESULTADOS",
                context_block_ids=["h1"],
            ),
            DocumentBlock(
                block_id="b3",
                page_start=1,
                page_end=1,
                block_type="text",
                text="Resumen: se redescribe la especie y se menciona el holotipo.",
                section_header="Artículo de prueba",
            ),
            DocumentBlock(
                block_id="b4",
                page_start=1,
                page_end=1,
                block_type="text",
                text="Holotipo: entrada bibliográfica de una especie histórica.",
                section_header="REFERENCIAS",
            ),
        ],
    )
    plan = plan_scope(doc)
    assert plan.target_block_ids == ["b1", "b2"]
    assert "h1" in plan.heading_block_ids
    assert "b3" not in plan.target_block_ids  # abstract
    assert "b4" not in plan.target_block_ids  # references


class _FakePlanner:
    def __init__(self, response: dict) -> None:
        self.response = response

    def complete_json(self, system_prompt: str, user_prompt: str) -> str:
        return json.dumps(self.response)


def test_llm_planner_can_narrow_candidates() -> None:
    doc = _doc()
    plan = plan_scope_with_llm(doc, _FakePlanner({"target_block_ids": ["b1"], "reason": "target material"}))
    assert plan.method == "llm-planner"
    assert plan.target_block_ids == ["b1"]


def test_llm_planner_falls_back_on_invalid_selection() -> None:
    doc = _doc()
    plan = plan_scope_with_llm(doc, _FakePlanner({"target_block_ids": ["not-a-block"]}))
    assert plan.method == "llm-planner-fallback-deterministic"
    assert plan.target_block_ids == ["b1"]
