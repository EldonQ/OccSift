from __future__ import annotations

from occsift.pipeline.coverage import audit_document_coverage
from occsift.parsers.document import parse_raw_text
from occsift.pipeline.runner import ExtractionPipeline
from occsift.schemas import OccurrenceRecord, RawExtractedRecord


def test_parse_raw_text_creates_stable_blocks() -> None:
    doc = parse_raw_text("# Survey\n\nGinkgo biloba recorded at Site A (30.0, 120.0).")
    assert len(doc.blocks) == 2
    assert doc.blocks[0].block_type == "heading"
    assert doc.blocks[1].block_type == "text"
    assert all(block.block_id.startswith("inline_text_") for block in doc.blocks)


def test_coverage_audit_marks_unmatched_candidate_blocks() -> None:
    doc = parse_raw_text(
        "Ginkgo biloba recorded at Site A (30.0, 120.0).\n\n"
        "Species | Locality | Coordinates\nPinush massoniana | Site B | not reported"
    )
    record = OccurrenceRecord(
        record_id="r1",
        doc_id=doc.doc_id,
        source_file=doc.source_path,
        scientific_name="Ginkgo biloba",
        verbatim_locality="Site A",
        verbatim_quote="Ginkgo biloba recorded at Site A (30.0, 120.0).",
        page_start=1,
        page_end=1,
    )
    report = audit_document_coverage(doc, [record], "test")
    assert report.total_blocks == 2
    assert report.candidate_blocks == 2
    assert report.extracted_blocks == 1
    assert report.needs_review_blocks == 1
    assert report.coverage_rate == 0.5


def test_merge_raw_records_unions_parser_outputs_and_deduplicates() -> None:
    first = RawExtractedRecord(scientific_name="Ginkgo biloba", verbatim_locality="Site A")
    duplicate = RawExtractedRecord(scientific_name="Ginkgo biloba", verbatim_locality="Site A")
    second = RawExtractedRecord(scientific_name="Pinus massoniana", verbatim_locality="Site B")
    merged = ExtractionPipeline._merge_raw_records([first], [duplicate, second])
    assert len(merged) == 2
    assert merged[0].scientific_name == "Ginkgo biloba"
    assert merged[1].scientific_name == "Pinus massoniana"
