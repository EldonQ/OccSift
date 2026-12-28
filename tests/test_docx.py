from __future__ import annotations

import zipfile
from pathlib import Path

import pytest

from occsift.config import LLMConfig, OccSiftConfig
from occsift.parsers.docx import docx_text
from occsift.pipeline.evidence_graph import EvidenceGraphBuilder
from occsift.pipeline.runner import ExtractionPipeline
from occsift.pipeline.table_extract import extract_docx_material_examined, extract_docx_occurrence_tables


def _write_docx(path: Path) -> None:
    document = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">
  <w:body>
    <w:p><w:r><w:t>Supplement table</w:t></w:r></w:p>
    <w:tbl>
      <w:tr><w:tc><w:r><w:t>Species</w:t></w:r></w:tc><w:tc><w:r><w:t>Voucher</w:t></w:r></w:tc><w:tc><w:r><w:t>Locality</w:t></w:r></w:tc><w:tc><w:r><w:t>Latitude / Longitude</w:t></w:r></w:tc></w:tr>
      <w:tr><w:tc><w:r><w:t>Trochus parvus</w:t></w:r></w:tc><w:tc><w:r><w:t>V1</w:t></w:r></w:tc><w:tc><w:r><w:t>Zhuquan, Hainan, China</w:t></w:r></w:tc><w:tc><w:r><w:t>114.59∘E, 9.98∘N</w:t></w:r></w:tc></w:tr>
    </w:tbl>
  </w:body>
</w:document>"""
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("word/document.xml", document)


def test_docx_text_preserves_table_rows(tmp_path: Path) -> None:
    path = tmp_path / "supplement.docx"
    _write_docx(path)
    text = docx_text(path)
    assert "Supplement table" in text
    assert "Trochus parvus" in text
    assert "114.59∘E, 9.98∘N" in text


def test_docx_occurrence_table_parses_coordinates_and_voucher(tmp_path: Path) -> None:
    path = tmp_path / "supplement.docx"
    _write_docx(path)
    records = extract_docx_occurrence_tables(path)
    assert len(records) == 1
    assert records[0].scientific_name == "Trochus parvus"
    assert records[0].verbatim_locality == "Zhuquan, Hainan, China"
    assert records[0].decimal_latitude == 9.98
    assert records[0].decimal_longitude == 114.59
    assert "V1" in records[0].notes
    assert records[0].table_id is not None
    assert records[0].row_id is not None
    assert records[0].field_cell_ids["scientific_name"].endswith("_r2_c1")


def test_pipeline_uses_deterministic_docx_table_without_llm(tmp_path: Path) -> None:
    path = tmp_path / "supplement.docx"
    _write_docx(path)
    pipeline = ExtractionPipeline(OccSiftConfig(llm=LLMConfig(provider="mock")))
    records = pipeline.extract_file(path)
    assert len(records) == 1
    assert records[0].decimal_latitude == 9.98
    assert records[0].decimal_longitude == 114.59
    assert pipeline._last_usage["total_tokens"] == 0
    assert records[0].row_id is not None
    assert any(span.role == "taxon" and span.cell_id for span in records[0].evidence_spans)
    assert any(span.role == "coordinate" and span.cell_id for span in records[0].evidence_spans)


def test_pipeline_census_fallback_extracts_residual_prose(tmp_path: Path) -> None:
    path = tmp_path / "mixed.docx"
    document = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">
  <w:body>
    <w:tbl>
      <w:tr><w:tc><w:r><w:t>Species</w:t></w:r></w:tc><w:tc><w:r><w:t>Locality</w:t></w:r></w:tc><w:tc><w:r><w:t>Coordinates</w:t></w:r></w:tc></w:tr>
      <w:tr><w:tc><w:r><w:t>Ginkgo biloba</w:t></w:r></w:tc><w:tc><w:r><w:t>Site A</w:t></w:r></w:tc><w:tc><w:r><w:t>30.0N, 120.0E</w:t></w:r></w:tc></w:tr>
    </w:tbl>
    <w:p><w:r><w:t>Pinus massoniana was recorded at Site B (31.0N, 121.0E).</w:t></w:r></w:p>
  </w:body>
</w:document>"""
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("word/document.xml", document)
    pipeline = ExtractionPipeline(OccSiftConfig(llm=LLMConfig(provider="mock")))
    records = pipeline.extract_file(path)
    assert {record.scientific_name for record in records} == {"Ginkgo biloba", "Pinus massoniana"}
    assert pipeline.last_coverage_report is not None
    assert pipeline.last_coverage_report.needs_review_blocks == 0
    path = tmp_path / "supplement.docx"
    _write_docx(path)
    builder = EvidenceGraphBuilder("doc")
    records = extract_docx_occurrence_tables(path, graph_builder=builder)
    graph = builder.build()
    record_id = records[0].record_id
    assert record_id is not None
    assert any(node.node_id == record_id and node.node_type == "record" for node in graph.nodes)
    assert any(node.node_type == "cell" for node in graph.nodes)
    assert any(edge.edge_type == "supports" for edge in graph.edges)
    assert any(edge.edge_type == "anchored_to" for edge in graph.edges)


def _write_prose_docx(path: Path) -> None:
    document = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">
  <w:body>
    <w:p><w:r><w:t>Supplementary file</w:t></w:r></w:p>
    <w:p><w:r><w:t>Other material examined</w:t></w:r></w:p>
    <w:p><w:r><w:t>Salsa fuliginata comb. nov.</w:t></w:r></w:p>
    <w:p><w:r><w:t>AUSTRALIA – Australian Capital Territory • 2 females, 1 juv.; Canberra; 35º18'S, 149º08'E; AM KS.28873 • 1 female; same collection data as preceding; QM • 1 female; Lees Spring, 35º20'S, 148º53'E; MV K-9374; New South Wales • 1 male; Lord Howe Island; 31º34'42''S, 159º04'30''E; AM KS.34007 • 1 female; Snowy Mountains; no exact locality; QM • 1 male; Invalid Site; 95º18'S, 149º08'E; AM KS.00000</w:t></w:r></w:p>
    <w:p><w:r><w:t>Salsa rueda sp. nov.</w:t></w:r></w:p>
    <w:p><w:r><w:t>AUSTRALIA – New South Wales • 1 female; Sydney; 33º52'S, 151º12'E; QM. NEW ZEALAND – • 1 female; Wellington; 41º17'S, 174º47'E; QM</w:t></w:r></w:p>
  </w:body>
</w:document>"""
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("word/document.xml", document)


def test_docx_material_examined_parses_bullet_records_and_context(tmp_path: Path) -> None:
    path = tmp_path / "material.docx"
    _write_prose_docx(path)
    records = extract_docx_material_examined(path)
    assert len(records) == 6
    assert records[0].scientific_name == "Salsa fuliginata"
    assert records[0].verbatim_locality == "Canberra"
    assert records[0].country == "Australia"
    assert records[0].state_province == "Australian Capital Territory"
    assert records[0].decimal_latitude == pytest.approx(-(35 + 18 / 60), abs=1e-6)
    assert records[0].decimal_longitude == pytest.approx(149 + 8 / 60, abs=1e-6)
    assert records[0].verbatim_coordinates == "35º18'S, 149º08'E"
    assert records[1].state_province == "Australian Capital Territory"
    assert records[2].state_province == "New South Wales"
    assert records[2].decimal_latitude == pytest.approx(-(31 + 34 / 60 + 42 / 3600), abs=1e-6)
    assert records[3].verbatim_locality == "Snowy Mountains"
    assert records[3].decimal_latitude is None
    assert records[3].decimal_longitude is None
    assert records[4].country == "Australia"
    assert records[5].scientific_name == "Salsa rueda"
    assert records[5].country == "New Zealand"
    assert records[5].state_province is None


def test_pipeline_uses_docx_material_examined_without_llm(tmp_path: Path) -> None:
    path = tmp_path / "material.docx"
    _write_prose_docx(path)
    pipeline = ExtractionPipeline(OccSiftConfig(llm=LLMConfig(provider="mock")))
    records = pipeline.extract_file(path)
    assert len(records) == 6
    assert sum(record.coordinate_source == "explicit_parsed" for record in records) == 5
    assert pipeline._last_usage["total_tokens"] == 0


def test_docx_parser_emits_graph_during_extraction(tmp_path: Path) -> None:
    path = tmp_path / "supplement.docx"
    _write_docx(path)
    builder = EvidenceGraphBuilder("doc")
    records = extract_docx_occurrence_tables(path, graph_builder=builder)
    graph = builder.build()
    record_id = records[0].record_id
    assert record_id is not None
    assert any(node.node_id == record_id and node.node_type == "record" for node in graph.nodes)
    assert any(node.node_type == "cell" for node in graph.nodes)
    assert any(edge.edge_type == "supports" for edge in graph.edges)
    assert any(edge.edge_type == "anchored_to" for edge in graph.edges)


def test_pipeline_census_fallback_extracts_residual_prose(tmp_path: Path) -> None:
    path = tmp_path / "mixed.docx"
    document = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">
  <w:body>
    <w:tbl>
      <w:tr><w:tc><w:r><w:t>Species</w:t></w:r></w:tc><w:tc><w:r><w:t>Locality</w:t></w:r></w:tc><w:tc><w:r><w:t>Coordinates</w:t></w:r></w:tc></w:tr>
      <w:tr><w:tc><w:r><w:t>Ginkgo biloba</w:t></w:r></w:tc><w:tc><w:r><w:t>Site A</w:t></w:r></w:tc><w:tc><w:r><w:t>30.0N, 120.0E</w:t></w:r></w:tc></w:tr>
    </w:tbl>
    <w:p><w:r><w:t>Pinus massoniana was recorded at Site B (31.0N, 121.0E).</w:t></w:r></w:p>
  </w:body>
</w:document>"""
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("word/document.xml", document)
    pipeline = ExtractionPipeline(OccSiftConfig(llm=LLMConfig(provider="mock")))
    records = pipeline.extract_file(path)
    assert {record.scientific_name for record in records} == {"Ginkgo biloba", "Pinus massoniana"}
    assert pipeline.last_coverage_report is not None
    assert pipeline.last_coverage_report.needs_review_blocks == 0
