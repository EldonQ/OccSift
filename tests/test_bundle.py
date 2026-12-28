from __future__ import annotations

import zipfile
from pathlib import Path

from occsift.pipeline.bundle import discover_bundle
from occsift.config import LLMConfig, OccSiftConfig
from occsift.pipeline.runner import ExtractionPipeline


def _write_docx(path: Path) -> None:
    document = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">
  <w:body><w:tbl>
    <w:tr><w:tc><w:r><w:t>Species</w:t></w:r></w:tc><w:tc><w:r><w:t>Locality</w:t></w:r></w:tc><w:tc><w:r><w:t>Coordinates</w:t></w:r></w:tc></w:tr>
    <w:tr><w:tc><w:r><w:t>Pinus massoniana</w:t></w:r></w:tc><w:tc><w:r><w:t>Site B</w:t></w:r></w:tc><w:tc><w:r><w:t>31.0N, 121.0E</w:t></w:r></w:tc></w:tr>
  </w:tbl></w:body>
</w:document>"""
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("word/document.xml", document)


def test_discover_bundle_is_conservative(tmp_path: Path) -> None:
    main = tmp_path / "paper.txt"
    main.write_text("main", encoding="utf-8")
    supplement = tmp_path / "paper_supplement.docx"
    supplement.write_bytes(b"docx")
    table = tmp_path / "paper_S1.xlsx"
    table.write_bytes(b"xlsx")
    (tmp_path / "other.docx").write_bytes(b"other")
    (tmp_path / "paper_notes.rtf").write_text("ignored", encoding="utf-8")

    manifest = discover_bundle(main)
    assert [Path(item.path).name for item in manifest.files] == ["paper.txt", "paper_S1.xlsx", "paper_supplement.docx"]
    assert [item.role for item in manifest.files] == ["main", "supplement", "supplement"]
    assert all(len(item.sha256) == 64 for item in manifest.files)


def test_extract_bundle_processes_main_and_supplement(tmp_path: Path) -> None:
    main = tmp_path / "paper.txt"
    main.write_text("Ginkgo biloba recorded at Site A (30.0N, 120.0E).", encoding="utf-8")
    supplement = tmp_path / "paper_supplement.docx"
    _write_docx(supplement)

    pipeline = ExtractionPipeline(OccSiftConfig(llm=LLMConfig(provider="mock")))
    records, summary, manifest = pipeline.extract_bundle(main)
    assert summary.total_files == 2
    assert summary.succeeded_files == 2
    assert len(records) == 2
    assert {Path(record.source_file).name for record in records} == {"paper.txt", "paper_supplement.docx"}
    assert len(manifest.files) == 2


def test_bundle_details_aggregate_graph_and_coverage(tmp_path: Path) -> None:
    main = tmp_path / "paper.txt"
    main.write_text("Ginkgo biloba recorded at Site A (30.0N, 120.0E).", encoding="utf-8")
    supplement = tmp_path / "paper_supplement.docx"
    _write_docx(supplement)
    pipeline = ExtractionPipeline(OccSiftConfig(llm=LLMConfig(provider="mock")))
    result = pipeline.extract_bundle_with_details(main)
    assert len(result.records) == 2
    assert result.evidence_graph.nodes
    assert len(result.coverage_reports) == 2
    assert {Path(path).name for path in result.coverage_reports} == {"paper.txt", "paper_supplement.docx"}
