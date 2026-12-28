from __future__ import annotations

from occsift.pipeline.evidence_graph import _event_scope_compatible, _field_supported, _has_conflicting_species, _is_asserting_relation, _same_source_unit, _species_names, _taxon_name_in_text, build_evidence_graph, canonicalize_graph
from occsift.parsers.document import parse_raw_text
from occsift.schemas import DocumentBlock, EvidenceEdge, EvidenceGraph, EvidenceNode, EvidenceSpan, OccurrenceRecord, PageContent, ParsedDocument


def test_chinese_specimen_assertion_uses_external_taxon_heading() -> None:
    quote = "正模：♂，海南省万宁市红树林，18.8382°N，110.4419°E，2025−05−29，cer3153。"
    record = OccurrenceRecord(
        record_id="r1",
        doc_id="doc",
        source_file="doc.xml",
        scientific_name="Forcipomyia quadrata",
        verbatim_locality="海南省万宁市红树林",
        verbatim_coordinates="18.8382°N，110.4419°E",
        decimal_latitude=18.8382,
        decimal_longitude=110.4419,
        verbatim_quote=quote,
        evidence_spans=[
            EvidenceSpan(role="taxon", block_id="heading", page_start=1, page_end=1, text="Forcipomyia quadrata"),
            EvidenceSpan(role="relation", block_id="body", page_start=1, page_end=1, text=quote),
        ],
    )
    anchor = EvidenceNode(node_id="body", node_type="block", block_id="body", text=quote)
    assert _is_asserting_relation(record, quote, anchor)
    taxon_span = EvidenceNode(node_id="taxon-span", node_type="span", role="taxon", text="Forcipomyia quadrata")
    taxon_anchor = EvidenceNode(node_id="heading", node_type="heading", text="Forcipomyia (Euprojoannisia) quadrata Meng, Li and Lin sp. nov.")
    assert _field_supported(record, taxon_span, taxon_anchor)
    numbered_quote = "2）2♂，海南陵水红树林，18.4359°N，109.9913°E，2022-Ⅰ-09，cer2496、cer2509；"
    numbered_anchor = EvidenceNode(node_id="body", node_type="block", block_id="body", text=numbered_quote)
    assert _is_asserting_relation(record, numbered_quote, numbered_anchor)


def _record(record_id: str, roles: list[str], block_id: str) -> OccurrenceRecord:
    values = {
        "taxon": "Ginkgo biloba",
        "locality": "Site A",
        "coordinate": "30.0N, 120.0E",
        "relation": "Ginkgo biloba recorded at Site A (30.0N, 120.0E).",
    }
    return OccurrenceRecord(
        record_id=record_id,
        doc_id="inline_text",
        source_file="<inline>",
        scientific_name="Ginkgo biloba",
        verbatim_locality="Site A",
        verbatim_coordinates="30.0N, 120.0E",
        decimal_latitude=30.0,
        decimal_longitude=120.0,
        verbatim_quote=values["relation"],
        evidence_spans=[
            EvidenceSpan(
                role=role,
                block_id=block_id,
                page_start=1,
                page_end=1,
                text=values[role],
            )
            for role in roles
        ],
    )


def test_build_evidence_graph_and_complete_relation_path() -> None:
    doc = parse_raw_text("Ginkgo biloba recorded at Site A (30.0N, 120.0E).")
    block_id = doc.blocks[0].block_id
    record = _record("r1", ["relation", "taxon", "locality", "coordinate"], block_id)
    graph = build_evidence_graph(doc, [record])
    assert record.relation_path_status == "coordinate_complete"
    assert record.relation_path_node_ids[0] == "r1"
    assert any(node.node_id == "r1" and node.node_type == "record" for node in graph.nodes)
    assert any(edge.edge_type == "supports" for edge in graph.edges)
    assert any(edge.edge_type == "anchored_to" for edge in graph.edges)


def test_explicit_figure_reference_shares_event_scope() -> None:
    doc = ParsedDocument(
        doc_id="doc",
        source_path="<inline>",
        title="Figure reference",
        pages=[PageContent(page_number=1, text="")],
        blocks=[
            DocumentBlock(block_id="caption", page_start=1, page_end=1, block_type="caption", text="Figure 1. Ginkgo biloba recorded at Site A."),
            DocumentBlock(block_id="survey", page_start=1, page_end=1, block_type="text", text="Site A (30.0N, 120.0E) is shown in Fig. 1."),
        ],
    )
    record = _record("r1", ["relation", "taxon", "locality", "coordinate"], "caption")
    record.verbatim_quote = "Ginkgo biloba recorded at Site A."
    next(span for span in record.evidence_spans if span.role == "relation").text = record.verbatim_quote
    for span in record.evidence_spans:
        if span.role in {"locality", "coordinate"}:
            span.block_id = "survey"
    graph = build_evidence_graph(doc, [record])
    assert record.relation_path_status == "coordinate_complete"
    assert any(node.node_type == "event_scope" for node in graph.nodes)
    assert sum(edge.edge_type == "scopes" for edge in graph.edges) == 2


def test_figure_scope_rejects_conflicting_locality() -> None:
    doc = ParsedDocument(
        doc_id="doc",
        source_path="<inline>",
        title="Figure reference",
        pages=[PageContent(page_number=1, text="")],
        blocks=[
            DocumentBlock(block_id="caption", page_start=1, page_end=1, block_type="caption", text="Figure 1. Ginkgo biloba recorded at Site A."),
            DocumentBlock(block_id="survey", page_start=1, page_end=1, block_type="text", text="Site B, Area A (31.0N, 121.0E) is shown in Fig. 1."),
        ],
    )
    record = _record("r1", ["relation", "taxon", "locality", "coordinate"], "caption")
    record.verbatim_quote = "Ginkgo biloba recorded at Site A."
    record.verbatim_locality = "Site B"
    record.verbatim_coordinates = "31.0N, 121.0E"
    record.decimal_latitude = 31.0
    record.decimal_longitude = 121.0
    next(span for span in record.evidence_spans if span.role == "relation").text = record.verbatim_quote
    for span in record.evidence_spans:
        if span.role == "locality":
            span.block_id = "survey"
            span.text = "Site B"
        elif span.role == "coordinate":
            span.block_id = "survey"
            span.text = "31.0N, 121.0E"
    build_evidence_graph(doc, [record])
    assert record.relation_path_status == "partial"


def test_figure_scope_requires_record_locality_in_caption() -> None:
    doc = ParsedDocument(
        doc_id="doc",
        source_path="<inline>",
        title="Figure reference",
        pages=[PageContent(page_number=1, text="")],
        blocks=[
            DocumentBlock(block_id="caption", page_start=1, page_end=1, block_type="caption", text="Figure 1. Ginkgo biloba recorded."),
            DocumentBlock(block_id="survey", page_start=1, page_end=1, block_type="text", text="Site B (31.0N, 121.0E) is shown in Fig. 1."),
        ],
    )
    record = _record("r1", ["relation", "taxon", "locality", "coordinate"], "caption")
    record.verbatim_quote = "Ginkgo biloba recorded."
    record.verbatim_locality = "Site B"
    record.verbatim_coordinates = "31.0N, 121.0E"
    record.decimal_latitude = 31.0
    record.decimal_longitude = 121.0
    next(span for span in record.evidence_spans if span.role == "relation").text = record.verbatim_quote
    for span in record.evidence_spans:
        if span.role == "locality":
            span.block_id = "survey"
            span.text = "Site B"
        elif span.role == "coordinate":
            span.block_id = "survey"
            span.text = "31.0N, 121.0E"
    build_evidence_graph(doc, [record])
    assert record.relation_path_status == "partial"


def test_figure_scope_requires_a_complete_locality_phrase() -> None:
    record = _record("r1", ["relation"], "b1")
    record.verbatim_locality = "Alpha Beta"
    assert not _event_scope_compatible(record, "Figure 1. Ginkgo biloba recorded at Alpha.", "Beta (31.0N, 121.0E) is shown in Fig. 1.")
    record.verbatim_locality = "Alpha Common Beta"
    assert not _event_scope_compatible(record, "Figure 1. Ginkgo biloba recorded at Alpha Common.", "Common Beta (31.0N, 121.0E) is shown in Fig. 1.")
    record.verbatim_locality = "Bosque de San Antonio"
    assert not _event_scope_compatible(record, "Figure 1. Ginkgo biloba recorded at Bosque de San.", "de San Antonio (31.0N, 121.0E) is shown in Fig. 1.")
    record.verbatim_locality = "Corazón, Reserva Natural Comunitaria Cerro El Inglés, Municipality of El Cairo"
    assert _event_scope_compatible(
        record,
        "Figure 1. Niceforonia tempestuosa at Cerro El Inglés.",
        "Corazón, Reserva Natural Comunitaria Cerro El Inglés (4°45'N, 76°17'W) (Fig. 1).",
    )


def test_partial_relation_path_is_explicit() -> None:
    doc = parse_raw_text("Ginkgo biloba recorded at Site A (30.0N, 120.0E).")
    block_id = doc.blocks[0].block_id
    record = _record("r1", ["taxon", "relation"], block_id)
    build_evidence_graph(doc, [record])
    assert record.relation_path_status == "partial"


def test_species_conflict_detection_ignores_non_taxonomic_capitalized_pairs() -> None:
    record = _record("r1", ["relation"], "b1")
    for text in ("Adult male", "Papu et al.", "Wei leg", "Rudolf von", "Sutcharit and", "Additional materials examined", "Other material", "Type locality"):
        assert not _has_conflicting_species(record, text), text
    assert _species_names("Ginkgo biloba") == {"ginkgo biloba"}
    assert _has_conflicting_species(record, "Pinus massoniana")


def test_soft_hyphenated_locality_and_reordered_admin_tokens_are_supported() -> None:
    doc = parse_raw_text("Ginkgo biloba recorded at China, Mi\u00ad\ncangshan (30.0N, 120.0E).")
    block_id = doc.blocks[0].block_id
    record = _record("r1", ["relation", "taxon", "locality", "coordinate"], block_id)
    record.verbatim_locality = "Micangshan, China"
    record.verbatim_quote = "Ginkgo biloba recorded at China, Mi\u00adcangshan (30.0N, 120.0E)."
    next(span for span in record.evidence_spans if span.role == "relation").text = record.verbatim_quote
    build_evidence_graph(doc, [record])
    assert record.relation_path_status == "coordinate_complete"


def test_dated_coordinate_requires_specimen_binding() -> None:
    record = _record("r1", ["relation"], "b1")
    text = "Ginkgo biloba recorded. Site A. 1 January 2020: 30.0N, 120.0E."
    assert not _is_asserting_relation(record, text)
    assert _is_asserting_relation(record, "Holotype. Site A, 30.0N, 120.0E, 1 January 2020 (SDNU).")


def test_non_asserting_relation_does_not_validate_fields() -> None:
    doc = parse_raw_text("Available CO1 MZ964307 at Site A (30.0N, 120.0E).")
    block_id = doc.blocks[0].block_id
    record = _record("r1", ["relation", "taxon", "locality", "coordinate"], block_id)
    record.verbatim_quote = "Available CO1 MZ964307 at Site A (30.0N, 120.0E)."
    next(span for span in record.evidence_spans if span.role == "relation").text = record.verbatim_quote
    build_evidence_graph(doc, [record])
    assert record.relation_path_status == "unsupported"


def test_generic_locality_token_does_not_match_article() -> None:
    doc = parse_raw_text("Ginkgo biloba recorded at a place (30.0N, 120.0E).")
    block_id = doc.blocks[0].block_id
    record = _record("r1", ["relation", "taxon", "locality", "coordinate"], block_id)
    record.verbatim_locality = "Site A"
    record.verbatim_quote = "Ginkgo biloba recorded at a place (30.0N, 120.0E)."
    next(span for span in record.evidence_spans if span.role == "relation").text = record.verbatim_quote
    build_evidence_graph(doc, [record])
    assert record.relation_path_status != "coordinate_complete"


def test_table_row_required_when_either_anchor_has_row() -> None:
    block = EvidenceNode(node_id="b1", node_type="block", block_id="b1")
    row = EvidenceNode(node_id="row1", node_type="row", block_id="b1", row_id="row1")
    assert not _same_source_unit(block, row)
    assert not _same_source_unit(row, block)


def test_exact_station_key_join_supports_cross_block_coordinates() -> None:
    doc = parse_raw_text(
        "Ginkgo biloba recorded at station X1.\n\n"
        "X1 30.0N, 120.0E"
    )
    occurrence_block = doc.blocks[0].block_id
    record = _record("r1", ["relation", "taxon", "locality", "coordinate"], occurrence_block)
    record.verbatim_locality = "station X1"
    record.verbatim_quote = "Ginkgo biloba recorded at station X1."
    next(span for span in record.evidence_spans if span.role == "relation").text = record.verbatim_quote
    graph = build_evidence_graph(doc, [record])
    assert record.relation_path_status == "coordinate_complete"
    assert any(node.node_type == "station_key" for node in graph.nodes)
    assert any(edge.edge_type == "references_key" for edge in graph.edges)


def test_station_key_join_rejects_prefix_mismatch_and_duplicate_keys() -> None:
    doc = parse_raw_text(
        "Ginkgo biloba recorded at station X1A.\n\n"
        "X1 30.0N, 120.0E"
    )
    record = _record("r1", ["relation", "taxon", "locality", "coordinate"], doc.blocks[0].block_id)
    record.verbatim_locality = "station X1A"
    record.verbatim_quote = "Ginkgo biloba recorded at station X1A."
    next(span for span in record.evidence_spans if span.role == "relation").text = record.verbatim_quote
    build_evidence_graph(doc, [record])
    assert record.relation_path_status != "coordinate_complete"

    duplicate_doc = parse_raw_text(
        "Ginkgo biloba recorded at station X1.\n\n"
        "X1 30.0N, 120.0E\n\n"
        "X1 31.0N, 121.0E"
    )
    duplicate = _record("r2", ["relation", "taxon", "locality", "coordinate"], duplicate_doc.blocks[0].block_id)
    duplicate.verbatim_locality = "station X1"
    duplicate.verbatim_quote = "Ginkgo biloba recorded at station X1."
    next(span for span in duplicate.evidence_spans if span.role == "relation").text = duplicate.verbatim_quote
    graph = build_evidence_graph(duplicate_doc, [duplicate])
    assert duplicate.relation_path_status != "coordinate_complete"
    assert not any(node.node_type == "station_key" for node in graph.nodes)


def test_station_reference_does_not_leak_across_records_sharing_anchor() -> None:
    doc = parse_raw_text(
        "Ginkgo biloba recorded at station X1. Pinus massoniana recorded at Site A.\n\n"
        "X1 30.0N, 120.0E"
    )
    block_id = doc.blocks[0].block_id
    keyed = _record("keyed", ["relation", "taxon", "locality", "coordinate"], block_id)
    keyed.verbatim_locality = "station X1"
    keyed.verbatim_quote = "Ginkgo biloba recorded at station X1."
    next(span for span in keyed.evidence_spans if span.role == "relation").text = keyed.verbatim_quote
    unkeyed = _record("unkeyed", ["relation", "taxon", "locality", "coordinate"], block_id)
    unkeyed.scientific_name = "Pinus massoniana"
    unkeyed.verbatim_quote = "Pinus massoniana recorded at Site A."
    for span in unkeyed.evidence_spans:
        if span.role == "taxon":
            span.text = "Pinus massoniana"
        elif span.role == "relation":
            span.text = unkeyed.verbatim_quote
        elif span.role == "coordinate":
            span.block_id = doc.blocks[1].block_id
            span.text = "X1 30.0N, 120.0E"
    build_evidence_graph(doc, [keyed, unkeyed])
    assert keyed.relation_path_status == "coordinate_complete"
    assert unkeyed.relation_path_status != "coordinate_complete"


def test_station_codes_ignore_prefix_coordinates_and_preserve_hyphens() -> None:
    doc = parse_raw_text(
        "Ginkgo biloba recorded at station X1.\n\n"
        "X1 30.0N, 120.0E\n\n"
        "Ginkgo biloba recorded at station X-1.\n\n"
        "X-1 31.0N, 121.0E"
    )
    first = _record("first", ["relation", "taxon", "locality", "coordinate"], doc.blocks[0].block_id)
    first.verbatim_locality = "station X1"
    first.verbatim_quote = "Ginkgo biloba recorded at station X1."
    next(span for span in first.evidence_spans if span.role == "relation").text = first.verbatim_quote
    graph = build_evidence_graph(doc, [first])
    assert first.relation_path_status == "coordinate_complete"
    keys = {node.text for node in graph.nodes if node.node_type == "station_key"}
    assert keys == {"X1", "X-1"}


def test_station_key_rejects_multiple_coordinate_pairs_on_one_line() -> None:
    doc = parse_raw_text(
        "Ginkgo biloba recorded at station X1.\n\n"
        "X1 30.0N, 120.0E; 31.0N, 121.0E"
    )
    record = _record("r1", ["relation", "taxon", "locality", "coordinate"], doc.blocks[0].block_id)
    record.verbatim_locality = "station X1"
    record.verbatim_quote = "Ginkgo biloba recorded at station X1."
    next(span for span in record.evidence_spans if span.role == "relation").text = record.verbatim_quote
    graph = build_evidence_graph(doc, [record])
    assert not any(node.node_type == "station_key" for node in graph.nodes)


def test_station_key_rejects_multiple_decimal_coordinate_pairs() -> None:
    doc = parse_raw_text(
        "Ginkgo biloba recorded at station X1.\n\n"
        "X1 30.0, 120.0; 31.0, 121.0"
    )
    record = _record("r1", ["relation", "taxon", "locality", "coordinate"], doc.blocks[0].block_id)
    record.verbatim_locality = "station X1"
    record.verbatim_quote = "Ginkgo biloba recorded at station X1."
    next(span for span in record.evidence_spans if span.role == "relation").text = record.verbatim_quote
    graph = build_evidence_graph(doc, [record])
    assert not any(node.node_type == "station_key" for node in graph.nodes)


def test_table_assertion_requires_positive_presence_evidence() -> None:
    record = _record("r1", ["relation"], "b1")
    record.scientific_name = "Anguilla japonica"
    row = EvidenceNode(node_id="row1", node_type="row", row_id="row1", table_id="table1", block_id="table1", text="A. japonica Author, 2020 | - | NT")
    assert not _is_asserting_relation(record, "A. japonica Author, 2020", row, row.text)
    negated = EvidenceNode(node_id="row3", node_type="row", row_id="row3", table_id="table1", block_id="table1", text="A. japonica collected | Site A | not present")
    assert not _is_asserting_relation(record, "A. japonica collected", negated, negated.text)
    positive = EvidenceNode(node_id="row2", node_type="row", row_id="row2", table_id="table1", block_id="table1", text="A. japonica Author, 2020 | + | LC")
    assert _is_asserting_relation(record, "A. japonica Author, 2020", positive, positive.text)


def test_genus_abbreviation_requires_token_boundaries_and_unambiguous_taxon() -> None:
    record = _record("r1", ["relation"], "b1")
    record.scientific_name = "Anguilla japonica"
    assert _taxon_name_in_text(record, "A. japonica")
    assert not _taxon_name_in_text(record, "A. japonicaensis")
    assert not _taxon_name_in_text(record, "Xa. japonica")
    assert not _taxon_name_in_text(record, "Anguilla japonicaensis")
    assert _has_conflicting_species(record, "A. japonica; B. japonica")


def test_table_block_without_row_identity_is_not_same_source_unit() -> None:
    first = EvidenceNode(node_id="t1", node_type="table", block_id="t1", table_id="t1")
    second = EvidenceNode(node_id="t2", node_type="table", block_id="t1", table_id="t1")
    assert not _same_source_unit(first, second)
    assert not _same_source_unit(first, first)


def test_canonicalize_merges_semantically_duplicate_spans() -> None:
    graph = EvidenceGraph(
        nodes=[
            EvidenceNode(node_id="r1", node_type="record", record_id="r1"),
            EvidenceNode(node_id="b1", node_type="block", block_id="b1", text="Ginkgo biloba at Site A"),
            EvidenceNode(node_id="s1", node_type="span", role="relation", text="Ginkgo biloba at Site A", block_id="b1", record_id="r1"),
            EvidenceNode(node_id="s2", node_type="span", role="relation", text="Ginkgo biloba at Site A", block_id="b1", record_id="r1"),
        ],
        edges=[
            EvidenceEdge(source="s1", target="r1", edge_type="supports"),
            EvidenceEdge(source="s2", target="r1", edge_type="supports"),
            EvidenceEdge(source="s1", target="b1", edge_type="anchored_to"),
            EvidenceEdge(source="s2", target="b1", edge_type="anchored_to"),
        ],
    )
    canonical = canonicalize_graph(graph, {"r1"})
    assert len([node for node in canonical.nodes if node.node_type == "span"]) == 1
    assert len(canonical.edges) == 2


def test_relation_quote_must_be_contained_in_anchor() -> None:
    doc = parse_raw_text("Ginkgo biloba recorded at Site A (30.0N, 120.0E).")
    block_id = doc.blocks[0].block_id
    record = _record("r1", ["relation", "taxon", "locality", "coordinate"], block_id)
    relation = next(span for span in record.evidence_spans if span.role == "relation")
    relation.text = "Fabricated quotation."
    build_evidence_graph(doc, [record])
    assert record.relation_path_status == "unsupported"


def test_heading_taxon_rejects_swapped_species_quote() -> None:
    doc = parse_raw_text(
        "Ginkgo biloba\n\n"
        "Pinus massoniana collected at Site A (30.0N, 120.0E)."
    )
    heading = next(block for block in doc.blocks if block.block_type == "heading")
    body = next(block for block in doc.blocks if block.block_type == "text")
    record = _record("r1", ["relation", "locality", "coordinate"], body.block_id)
    record.verbatim_quote = "Pinus massoniana collected at Site A (30.0N, 120.0E)."
    next(span for span in record.evidence_spans if span.role == "relation").text = record.verbatim_quote
    record.evidence_spans.append(EvidenceSpan(role="taxon", block_id=heading.block_id, page_start=1, page_end=1, text="Ginkgo biloba"))
    build_evidence_graph(doc, [record])
    assert record.relation_path_status == "unsupported"


def test_cross_event_coordinate_does_not_complete_relation() -> None:
    doc = parse_raw_text(
        "Ginkgo biloba\n\n"
        "Collected at Site A.\n\n"
        "Site B coordinates are 30.0N, 120.0E."
    )
    heading = next(block for block in doc.blocks if block.block_type == "heading")
    relation_block = next(block for block in doc.blocks if block.block_type == "text" and "Site A" in block.text)
    coordinate_block = next(block for block in doc.blocks if block.block_type == "text" and "Site B" in block.text)
    record = _record("r1", ["relation", "locality"], relation_block.block_id)
    record.verbatim_quote = "Collected at Site A."
    next(span for span in record.evidence_spans if span.role == "relation").text = record.verbatim_quote
    record.evidence_spans.append(EvidenceSpan(role="taxon", block_id=heading.block_id, page_start=1, page_end=1, text="Ginkgo biloba"))
    record.evidence_spans.append(EvidenceSpan(role="coordinate", block_id=coordinate_block.block_id, page_start=1, page_end=1, text="30.0N, 120.0E"))
    build_evidence_graph(doc, [record])
    assert record.relation_path_status == "complete"


def test_title_locality_does_not_complete_relation() -> None:
    doc = parse_raw_text("Ginkgo biloba collected.", title="Site A survey")
    block_id = doc.blocks[0].block_id
    record = _record("r1", ["relation", "taxon"], block_id)
    record.verbatim_locality = "Site A"
    record.verbatim_quote = "Ginkgo biloba collected."
    next(span for span in record.evidence_spans if span.role == "relation").text = record.verbatim_quote
    record.evidence_spans.append(EvidenceSpan(role="locality", block_id=doc.doc_id, page_start=1, page_end=1, text="Site A survey"))
    build_evidence_graph(doc, [record])
    assert record.relation_path_status == "partial"


def test_single_coordinate_component_does_not_complete_relation() -> None:
    doc = parse_raw_text("Ginkgo biloba recorded at Site A (30.0N, 120.0E).")
    block_id = doc.blocks[0].block_id
    record = _record("r1", ["relation", "taxon", "locality", "coordinate"], block_id)
    coordinate = next(span for span in record.evidence_spans if span.role == "coordinate")
    coordinate.text = "30.0N"
    build_evidence_graph(doc, [record])
    assert record.relation_path_status == "complete"


def test_geocoded_coordinate_is_not_source_evidence() -> None:
    doc = parse_raw_text("Ginkgo biloba recorded at Site A (30.0N, 120.0E).")
    block_id = doc.blocks[0].block_id
    record = _record("r1", ["relation", "taxon", "locality", "coordinate"], block_id)
    record.coordinate_source = "geocoded"
    build_evidence_graph(doc, [record])
    assert record.relation_path_status == "complete"


def test_canonicalize_keeps_identical_text_in_different_rows() -> None:
    graph = EvidenceGraph(
        nodes=[
            EvidenceNode(node_id="r1", node_type="record", record_id="r1"),
            EvidenceNode(node_id="s1", node_type="span", role="locality", text="Site A", block_id="t1", row_id="row1", record_id="r1"),
            EvidenceNode(node_id="s2", node_type="span", role="locality", text="Site A", block_id="t1", row_id="row2", record_id="r1"),
        ],
        edges=[],
    )
    canonical = canonicalize_graph(graph, {"r1"})
    assert len([node for node in canonical.nodes if node.node_type == "span"]) == 2


def test_fabricated_locality_span_cannot_validate_itself() -> None:
    doc = parse_raw_text("Ginkgo biloba collected at Site A.")
    block_id = doc.blocks[0].block_id
    record = _record("r1", ["relation", "taxon"], block_id)
    record.verbatim_locality = "Site B"
    record.verbatim_quote = "Ginkgo biloba collected at Site A."
    next(span for span in record.evidence_spans if span.role == "relation").text = record.verbatim_quote
    record.evidence_spans.append(EvidenceSpan(role="locality", block_id=block_id, page_start=1, page_end=1, text="Site B"))
    build_evidence_graph(doc, [record])
    assert record.relation_path_status == "partial"


def test_fabricated_coordinate_span_cannot_validate_itself() -> None:
    doc = parse_raw_text("Ginkgo biloba collected at Site A.")
    block_id = doc.blocks[0].block_id
    record = _record("r1", ["relation", "taxon", "locality"], block_id)
    record.verbatim_quote = "Ginkgo biloba collected at Site A."
    next(span for span in record.evidence_spans if span.role == "relation").text = record.verbatim_quote
    record.evidence_spans.append(EvidenceSpan(role="coordinate", block_id=block_id, page_start=1, page_end=1, text="30.0N, 120.0E"))
    build_evidence_graph(doc, [record])
    assert record.relation_path_status == "complete"


def test_record_node_cannot_anchor_its_own_fields() -> None:
    doc = parse_raw_text("Ginkgo biloba collected at Site A.")
    record = _record("r1", ["relation", "taxon", "locality", "coordinate"], "r1")
    record.verbatim_locality = "Site B"
    record.verbatim_quote = "Ginkgo biloba collected at Site B (30.0N, 120.0E)."
    for span in record.evidence_spans:
        span.block_id = "r1"
        if span.role == "relation":
            span.text = record.verbatim_quote
        elif span.role == "locality":
            span.text = "Site B"
    build_evidence_graph(doc, [record])
    assert record.relation_path_status == "unsupported"


def test_relation_path_rejects_unsupported_coordinate_text() -> None:
    doc = parse_raw_text("Ginkgo biloba recorded at Site A (30.0N, 120.0E).")
    block_id = doc.blocks[0].block_id
    record = _record("r1", ["relation", "taxon", "locality", "coordinate"], block_id)
    coordinate_span = next(span for span in record.evidence_spans if span.role == "coordinate")
    coordinate_span.text = "99.0N, 99.0E"
    build_evidence_graph(doc, [record])
    assert record.relation_path_status == "complete"
