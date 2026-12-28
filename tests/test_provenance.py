from __future__ import annotations

from occsift.pipeline.coverage import audit_document_coverage
from occsift.pipeline.evidence_graph import build_evidence_graph
from occsift.parsers.document import parse_raw_text
from occsift.pipeline.provenance import attach_provenance, relation_excerpt
from occsift.schemas import DocumentBlock, EvidenceSpan, OccurrenceRecord, PageContent, ParsedDocument, TableCell, TableRow


def _record() -> OccurrenceRecord:
    return OccurrenceRecord(
        record_id="r1",
        doc_id="inline_text",
        source_file="<inline>",
        scientific_name="Ginkgo biloba",
        verbatim_locality="Site A",
        verbatim_coordinates="30.0N, 120.0E",
        decimal_latitude=30.0,
        decimal_longitude=120.0,
        verbatim_quote="Ginkgo biloba recorded at Site A.",
        page_start=1,
        page_end=1,
    )


def test_attach_provenance_builds_multi_block_evidence_path() -> None:
    doc = parse_raw_text(
        "Ginkgo biloba recorded at Site A.\n\n"
        "Site A coordinates are 30.0N, 120.0E."
    )
    record = attach_provenance(doc, [_record()])[0]
    assert len(record.source_block_ids) == 2
    assert {span.role for span in record.evidence_spans} == {"relation", "taxon", "locality", "coordinate"}
    coordinate_span = next(span for span in record.evidence_spans if span.role == "coordinate")
    assert coordinate_span.block_id != record.block_id
    assert "missing_block_provenance" not in record.qc_flags


def test_locality_provenance_handles_soft_hyphen_and_admin_order() -> None:
    doc = parse_raw_text("Ginkgo biloba recorded at China, Mi\u00ad\ncangshan (30.0N, 120.0E).")
    record = _record()
    record.verbatim_locality = "Micangshan, China"
    record.verbatim_quote = "Ginkgo biloba recorded at China, Mi\u00adcangshan (30.0N, 120.0E)."
    attach_provenance(doc, [record])
    assert any(span.role == "locality" for span in record.evidence_spans)
    build_evidence_graph(doc, [record])
    assert record.relation_path_status == "coordinate_complete"


def test_stale_span_block_ids_are_reanchored() -> None:
    doc = parse_raw_text("Ginkgo biloba recorded at Site A (30.0N, 120.0E).")
    record = attach_provenance(doc, [_record()])[0]
    for span in record.evidence_spans:
        span.block_id = "stale_chunk_id"
    attach_provenance(doc, [record])
    block_ids = {block.block_id for block in doc.blocks}
    assert all(span.block_id in block_ids for span in record.evidence_spans)
    build_evidence_graph(doc, [record])
    assert record.relation_path_status == "coordinate_complete"


def test_stale_cell_id_is_cleared_when_block_is_valid() -> None:
    doc = parse_raw_text("Ginkgo biloba recorded at Site A (30.0N, 120.0E).")
    record = attach_provenance(doc, [_record()])[0]
    stale = next(span for span in record.evidence_spans if span.role == "coordinate")
    stale.cell_id = "stale_cell"
    attach_provenance(doc, [record])
    assert stale.cell_id is None
    build_evidence_graph(doc, [record])


def test_existing_running_header_taxon_span_gets_heading_backed_alternative() -> None:
    doc = parse_raw_text(
        "Running header Ginkgo biloba\n\n"
        "Ginkgo biloba\n\n"
        "Collected at Site A (30.0N, 120.0E)."
    )
    record = _record()
    record.verbatim_quote = "Collected at Site A (30.0N, 120.0E)."
    header = doc.blocks[0]
    record.evidence_spans = [
        EvidenceSpan(role="taxon", block_id=header.block_id, page_start=1, page_end=1, text="Ginkgo biloba")
    ]
    attach_provenance(doc, [record])
    heading = next(block for block in doc.blocks if block.block_type == "heading")
    assert any(span.role == "taxon" and span.block_id == heading.block_id for span in record.evidence_spans)
    build_evidence_graph(doc, [record])
    assert record.relation_path_status == "coordinate_complete"


def test_relation_excerpt_prefers_event_sentence_with_locality_and_coordinates() -> None:
    block = (
        "Type material. Holotype: Site A (30.0N, 120.0E). "
        "The animal was preserved in formaldehyde. Figure 2 shows the gut."
    )
    excerpt = relation_excerpt(
        "The animal was preserved in formaldehyde. Figure 2 shows the gut. Type material. Holotype: Site A (30.0N, 120.0E).",
        block,
        "Ginkgo biloba",
        "Site A",
        "30.0N, 120.0E",
    )
    assert excerpt == "Holotype: Site A (30.0N, 120.0E)."


def test_richer_event_excerpt_replaces_weak_existing_relation_span() -> None:
    doc = parse_raw_text(
        "Type material. Holotype: Site A (30.0N, 120.0E). "
        "Available CO1 MZ964307 is published elsewhere."
    )
    record = _record()
    record.verbatim_quote = "Available CO1 MZ964307 is published elsewhere. Type material. Holotype: Site A (30.0N, 120.0E)."
    block = doc.blocks[0]
    record.evidence_spans = [
        EvidenceSpan(role="relation", block_id=block.block_id, page_start=1, page_end=1, text="Available CO1 MZ964307 is published elsewhere.")
    ]
    attach_provenance(doc, [record])
    relation = next(span for span in record.evidence_spans if span.role == "relation")
    assert "Holotype" in relation.text


def test_table_caption_scope_and_genus_abbreviation_complete_locality_path() -> None:
    caption = DocumentBlock(block_id="caption", page_start=1, page_end=1, block_type="caption", text="Table 1. Fish of Donghe Park.")
    heading = DocumentBlock(block_id="genus", page_start=1, page_end=1, block_type="heading", text="Anguilla", heading_level=3)
    row_id = "table_r1"
    cells = [
        TableCell(cell_id="table_r1_c1", row_id=row_id, column_id="table_c1", text="1. Japanese eel A. japonica Author, 2020"),
        TableCell(cell_id="table_r1_c2", row_id=row_id, column_id="table_c2", text="+"),
    ]
    table = DocumentBlock(
        block_id="table",
        page_start=1,
        page_end=1,
        block_type="table",
        text=" | ".join(cell.text for cell in cells),
        table_id="table",
        rows=[TableRow(row_id=row_id, cells=cells)],
        context_block_ids=["genus"],
        caption_block_id="caption",
    )
    doc = ParsedDocument(
        doc_id="scope_doc",
        source_path="<inline>",
        title="Fish checklist",
        pages=[PageContent(page_number=1, text=caption.text + "\n" + heading.text + "\n" + table.text)],
        blocks=[caption, heading, table],
    )
    record = OccurrenceRecord(
        record_id="r1",
        doc_id="scope_doc",
        source_file="<inline>",
        scientific_name="Anguilla japonica",
        verbatim_locality="Donghe Park",
        verbatim_quote="A. japonica Author, 2020",
        page_start=1,
        page_end=1,
    )
    attach_provenance(doc, [record])
    build_evidence_graph(doc, [record])
    assert record.relation_path_status == "complete"
    assert any(span.role == "taxon" and span.row_id == row_id for span in record.evidence_spans)
    assert any(span.role == "locality" and span.block_id == "caption" for span in record.evidence_spans)


def test_missing_provenance_is_flagged() -> None:
    doc = parse_raw_text("Unrelated methods text.")
    record = attach_provenance(doc, [_record()])[0]
    assert record.source_block_ids == []
    assert "missing_block_provenance" in record.qc_flags


def test_heading_context_completes_cross_section_relation() -> None:
    doc = parse_raw_text(
        "Ginkgo biloba\n\n"
        "Collected at Site A (30.0N, 120.0E)."
    )
    record = _record()
    record.verbatim_quote = "Collected at Site A (30.0N, 120.0E)."
    attach_provenance(doc, [record])
    taxon_span = next(span for span in record.evidence_spans if span.role == "taxon")
    heading = next(block for block in doc.blocks if block.block_type == "heading")
    assert taxon_span.block_id == heading.block_id
    graph = build_evidence_graph(doc, [record])
    assert record.relation_path_status == "coordinate_complete"
    assert any(edge.edge_type == "contextualizes" for edge in graph.edges)


def test_heading_context_does_not_cross_species_boundary() -> None:
    doc = parse_raw_text(
        "Ginkgo biloba\n\n"
        "Collected at Site A (30.0N, 120.0E).\n\n"
        "Pinus massoniana\n\n"
        "Collected at Site B (31.0N, 121.0E)."
    )
    record = _record()
    record.scientific_name = "Pinus massoniana"
    record.verbatim_quote = "Collected at Site A (30.0N, 120.0E)."
    attach_provenance(doc, [record])
    assert not any(span.role == "taxon" for span in record.evidence_spans)
    build_evidence_graph(doc, [record])
    assert record.relation_path_status != "coordinate_complete"


def test_coverage_uses_explicit_source_block_ids() -> None:
    doc = parse_raw_text(
        "Ginkgo biloba recorded at Site A.\n\n"
        "Site A coordinates are 30.0N, 120.0E."
    )
    record = attach_provenance(doc, [_record()])[0]
    report = audit_document_coverage(doc, [record], "test")
    assert report.candidate_blocks == 2
    assert report.extracted_blocks == 2
    assert report.needs_review_blocks == 0
