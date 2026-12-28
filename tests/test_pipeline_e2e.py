"""End-to-end tests on bilingual examples, exports, and benchmark evaluation."""

from __future__ import annotations

import json
from pathlib import Path

import pymupdf

from occsift.config import ChunkingConfig, LLMConfig, OccSiftConfig
from occsift.evaluation.metrics import evaluate_extractions, format_evaluation_markdown
from occsift.postprocess.export import export_darwin_core_csv, export_geojson, export_json
from occsift.parsers.document import parse_raw_text
from occsift.pipeline.runner import ExtractionPipeline

EXAMPLES_DIR = Path(__file__).resolve().parent.parent / "examples"


def test_e2e_english_sample_export_and_evaluate(tmp_path: Path) -> None:
    cfg = OccSiftConfig(llm=LLMConfig(provider="mock"))
    pipeline = ExtractionPipeline(config=cfg)

    records = pipeline.extract_file(EXAMPLES_DIR / "sample_paper_en.txt", doc_id="stable_english_sample")
    assert len(records) == 5
    assert {record.doc_id for record in records} == {"stable_english_sample"}

    species = [r.scientific_name for r in records]
    assert species.count("Ginkgo biloba") == 2
    assert species.count("Tragopan caboti") == 2
    assert species.count("Eriocheir sinensis") == 1

    # Verify grounding and coordinates
    assert all(r.grounding_score >= 0.99 for r in records)
    georef = [r for r in records if r.decimal_latitude is not None]
    assert len(georef) == 4

    # Export DwC CSV, GeoJSON, JSON
    csv_path = export_darwin_core_csv(records, tmp_path / "out.csv")
    geo_path = export_geojson(records, tmp_path / "out.geojson")
    json_path = export_json(records, tmp_path / "out.json")

    assert csv_path.is_file()
    geo_data = json.loads(geo_path.read_text(encoding="utf-8"))
    assert geo_data["type"] == "FeatureCollection"
    assert len(geo_data["features"]) == 4
    assert json_path.is_file()

    # Evaluate against ground truth
    report = evaluate_extractions(records, EXAMPLES_DIR / "sample_ground_truth.csv")
    assert report.n_predicted == 5
    assert report.n_ground_truth == 5
    assert report.precision == 1.0
    assert report.recall == 1.0
    assert report.f1 == 1.0
    assert report.grounding_rate == 1.0
    assert report.median_geo_error_km is not None and report.median_geo_error_km < 0.5
    assert report.eoo_pred_km2 is None and report.eoo_truth_km2 is None
    assert report.eoo_ratios_by_species == {}

    md = format_evaluation_markdown(report)
    assert "F1 Score" in md


def test_pipeline_uses_heading_provenance_without_prompt_context() -> None:
    class HeadingClient:
        last_usage = {"total_tokens": 0}

        def complete_json(self, system_prompt: str, user_prompt: str) -> str:
            return json.dumps(
                {
                    "records": [
                        {
                            "scientific_name": "Ginkgo biloba",
                            "verbatim_locality": "Site A",
                            "verbatim_coordinates": "30.0N, 120.0E",
                            "decimal_latitude": 30.0,
                            "decimal_longitude": 120.0,
                            "verbatim_quote": "Collected at Site A (30.0N, 120.0E).",
                            "page_start": 1,
                            "page_end": 1,
                        }
                    ]
                }
            )

    doc = parse_raw_text("Ginkgo biloba\n\nCollected at Site A (30.0N, 120.0E).")
    config = OccSiftConfig(
        llm=LLMConfig(provider="mock"),
        chunking=ChunkingConfig(strategy="chunked", max_chars=300, overlap_chars=0, inherit_context=False),
    )
    pipeline = ExtractionPipeline(config=config, llm_client=HeadingClient())
    records = pipeline.extract_document(doc)
    assert len(records) == 1
    assert records[0].relation_path_status == "coordinate_complete"
    assert pipeline.last_evidence_graph is not None
    assert any(node.node_type == "heading" for node in pipeline.last_evidence_graph.nodes)
    assert any(edge.edge_type == "contextualizes" for edge in pipeline.last_evidence_graph.edges)


def test_blank_pdf_is_reported_as_failed(tmp_path: Path) -> None:
    pdf = tmp_path / "blank.pdf"
    with pymupdf.open() as document:
        document.new_page()
        document.save(pdf)
    pipeline = ExtractionPipeline(OccSiftConfig(llm=LLMConfig(provider="mock")))
    records, summary = pipeline.extract_batch([pdf])
    assert records == []
    assert summary.succeeded_files == 0
    assert len(summary.failed_files) == 1
    assert "OCR" in summary.failed_files[0].error


def test_e2e_chinese_sample() -> None:
    cfg = OccSiftConfig(llm=LLMConfig(provider="mock"))
    pipeline = ExtractionPipeline(config=cfg)
    records = pipeline.extract_file(EXAMPLES_DIR / "sample_paper_zh.txt")

    assert len(records) == 3
    names = {r.scientific_name for r in records}
    assert names == {"Ginkgo biloba", "Tragopan caboti", "Eriocheir sinensis"}
    georef = [r for r in records if r.decimal_latitude is not None]
    assert len(georef) == 2
    assert all(r.grounding_score >= 0.95 for r in records)
