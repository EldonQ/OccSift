"""Pydantic v2 data models for occsift."""

from __future__ import annotations

from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, Field


class PageContent(BaseModel):
    """Extracted text content for a single document page."""

    model_config = ConfigDict(extra="forbid")

    page_number: int = Field(..., ge=1)
    text: str


class TableCell(BaseModel):
    """One table cell with stable row/column provenance."""

    model_config = ConfigDict(extra="forbid")

    cell_id: str
    row_id: str
    column_id: str
    text: str
    rowspan: int = Field(default=1, ge=1)
    colspan: int = Field(default=1, ge=1)
    bbox: Optional[tuple[float, float, float, float]] = None


class TableRow(BaseModel):
    """One table row containing provenance-aware cells."""

    model_config = ConfigDict(extra="forbid")

    row_id: str
    cells: list[TableCell] = Field(default_factory=list)


class EvidenceSpan(BaseModel):
    """One source span supporting a record field or relation."""

    model_config = ConfigDict(extra="forbid")

    role: Literal["relation", "taxon", "locality", "coordinate", "context"]
    block_id: str
    page_start: int = Field(..., ge=1)
    page_end: int = Field(..., ge=1)
    text: str
    table_id: Optional[str] = None
    row_id: Optional[str] = None
    cell_id: Optional[str] = None
    bbox: Optional[tuple[float, float, float, float]] = None


class DocumentBlock(BaseModel):
    """A stable source block with page and optional layout provenance."""

    model_config = ConfigDict(extra="forbid")

    block_id: str
    page_start: int = Field(..., ge=1)
    page_end: int = Field(..., ge=1)
    block_type: Literal["text", "heading", "table", "caption", "figure"] = "text"
    text: str
    section_header: str = ""
    heading_level: Optional[int] = Field(default=None, ge=1, le=6)
    context_block_ids: list[str] = Field(default_factory=list)
    bbox: Optional[tuple[float, float, float, float]] = None
    table_id: Optional[str] = None
    rows: list[TableRow] = Field(default_factory=list)
    parser: Optional[str] = None
    caption_block_id: Optional[str] = None


class ParsedDocument(BaseModel):
    """Normalized representation of an ingested document with optional structured blocks."""

    model_config = ConfigDict(extra="forbid")

    doc_id: str
    source_path: str
    title: str
    pages: list[PageContent]
    blocks: list[DocumentBlock] = Field(default_factory=list)


class BlockCoverage(BaseModel):
    """Coverage status for one candidate source block."""

    model_config = ConfigDict(extra="forbid")

    block_id: str
    page_start: int
    page_end: int
    block_type: str
    candidate: bool
    status: Literal["extracted", "no_occurrence", "needs_review", "failed"]
    n_records: int = 0
    parser: Optional[str] = None
    error: Optional[str] = None


class DocumentCoverageReport(BaseModel):
    """Completeness diagnostic for a document extraction run."""

    model_config = ConfigDict(extra="forbid")

    total_blocks: int
    candidate_blocks: int
    extracted_blocks: int
    needs_review_blocks: int
    failed_blocks: int
    coverage_rate: float
    blocks: list[BlockCoverage] = Field(default_factory=list)


class TextChunk(BaseModel):
    """Context-aware text chunk passed to the LLM extractor."""

    model_config = ConfigDict(extra="forbid")

    chunk_id: str
    doc_id: str
    doc_title: str
    page_start: int = Field(..., ge=1)
    page_end: int = Field(..., ge=1)
    section_header: str = ""
    context_header: str = ""
    block_ids: list[str] = Field(default_factory=list)
    context_block_ids: list[str] = Field(default_factory=list)
    source_blocks: list[DocumentBlock] = Field(default_factory=list)
    text: str


class RawExtractedRecord(BaseModel):
    """Schema for a single occurrence record returned by the LLM."""

    model_config = ConfigDict(extra="ignore")

    scientific_name: str = Field(..., min_length=1)
    record_id: Optional[str] = None
    vernacular_name: Optional[str] = None
    verbatim_locality: Optional[str] = None
    country: Optional[str] = None
    state_province: Optional[str] = None
    verbatim_coordinates: Optional[str] = None
    coordinate_is_range: bool = False
    decimal_latitude: Optional[float] = None
    decimal_longitude: Optional[float] = None
    event_date: Optional[str] = None
    elevation_m: Optional[float] = None
    depth_m: Optional[float] = None
    verbatim_quote: Optional[str] = None
    notes: Optional[str] = None
    page_start: Optional[int] = Field(default=None, ge=1)
    page_end: Optional[int] = Field(default=None, ge=1)
    source_block_id: Optional[str] = None
    context_block_ids: list[str] = Field(default_factory=list)
    table_id: Optional[str] = None
    row_id: Optional[str] = None
    field_cell_ids: dict[str, str] = Field(default_factory=dict)


class ExtractionBatch(BaseModel):
    """Top-level JSON container expected from the LLM."""

    model_config = ConfigDict(extra="ignore")

    records: list[RawExtractedRecord] = Field(default_factory=list)


CoordinateSource = Literal["explicit_parsed", "llm_extracted", "geocoded", "missing"]
QCStatus = Literal["pass", "warning", "fail"]


class OccurrenceRecord(BaseModel):
    """Enriched, Darwin Core-aligned species occurrence record with provenance and QC."""

    model_config = ConfigDict(extra="forbid")

    record_id: str
    doc_id: str
    source_file: str
    chunk_id: str = ""
    block_id: Optional[str] = None
    table_id: Optional[str] = None
    row_id: Optional[str] = None
    cell_ids: list[str] = Field(default_factory=list)
    source_block_ids: list[str] = Field(default_factory=list)
    context_block_ids: list[str] = Field(default_factory=list)
    evidence_spans: list[EvidenceSpan] = Field(default_factory=list)
    relation_path_status: Literal["coordinate_complete", "complete", "partial", "unsupported"] = "unsupported"
    relation_path_node_ids: list[str] = Field(default_factory=list)
    occurrence_role: Literal[
        "candidate_occurrence",
        "comparative_material",
        "distribution",
        "background",
        "host_association",
        "associated_taxon",
        "bibliography",
        "ambiguous",
    ] = "candidate_occurrence"
    occurrence_role_basis: str = ""
    page_start: int = Field(default=1, ge=1)
    page_end: int = Field(default=1, ge=1)
    section_header: str = ""

    scientific_name: str
    vernacular_name: Optional[str] = None
    verbatim_locality: Optional[str] = None
    country: Optional[str] = None
    state_province: Optional[str] = None
    verbatim_coordinates: Optional[str] = None
    decimal_latitude: Optional[float] = None
    decimal_longitude: Optional[float] = None
    geodetic_datum: str = "WGS84"
    coordinate_source: CoordinateSource = "missing"
    coordinate_uncertainty_m: Optional[float] = None
    event_date: Optional[str] = None
    elevation_m: Optional[float] = None
    depth_m: Optional[float] = None
    verbatim_quote: Optional[str] = None
    notes: Optional[str] = None

    accepted_scientific_name: Optional[str] = None
    taxon_rank: Optional[str] = None
    kingdom: Optional[str] = None
    gbif_usage_key: Optional[int] = None
    taxon_match_type: Optional[str] = None

    grounding_score: float = Field(default=0.0, ge=0.0, le=1.0)
    relation_grounding_score: Optional[float] = Field(default=None, ge=0.0, le=1.0)
    qc_status: QCStatus = "pass"
    qc_flags: list[str] = Field(default_factory=list)
    duplicate_of: Optional[str] = None
    source_record_ids: list[str] = Field(default_factory=list)
    locality_variants: list[str] = Field(default_factory=list)
    approved: Optional[bool] = None


class BundleFile(BaseModel):
    """One main or supplementary file in an input bundle."""

    model_config = ConfigDict(extra="forbid")

    path: str
    role: Literal["main", "supplement"]
    sha256: str
    size_bytes: int = Field(..., ge=0)
    suffix: str


class BundleManifest(BaseModel):
    """Inventory of a main document and conservatively discovered supplements."""

    model_config = ConfigDict(extra="forbid")

    main_file: str
    files: list[BundleFile] = Field(default_factory=list)
    discovery_method: str = "same-directory filename match"


class EvidenceNode(BaseModel):
    """One node in the document evidence graph."""

    model_config = ConfigDict(extra="forbid")

    node_id: str
    node_type: Literal["document", "heading", "block", "table", "row", "cell", "record", "span", "station_key", "event_scope"]
    text: str = ""
    role: Optional[str] = None
    block_type: Optional[str] = None
    heading_level: Optional[int] = None
    page_start: int = Field(default=1, ge=1)
    page_end: int = Field(default=1, ge=1)
    block_id: Optional[str] = None
    table_id: Optional[str] = None
    row_id: Optional[str] = None
    cell_id: Optional[str] = None
    record_id: Optional[str] = None


class EvidenceEdge(BaseModel):
    """One typed edge in the document evidence graph."""

    model_config = ConfigDict(extra="forbid")

    source: str
    target: str
    edge_type: Literal["contains", "supports", "anchored_to", "field_of", "contextualizes", "keyed_by", "references_key", "scopes"]


class EvidenceGraph(BaseModel):
    """Document-level graph connecting source blocks, cells, records, and evidence spans."""

    model_config = ConfigDict(extra="forbid")

    nodes: list[EvidenceNode] = Field(default_factory=list)
    edges: list[EvidenceEdge] = Field(default_factory=list)


class RecordMergeReport(BaseModel):
    """Audit summary for evidence-preserving record consolidation."""

    model_config = ConfigDict(extra="forbid")

    input_records: int
    output_records: int
    merged_duplicates: int
    conflict_records: int
    conflicts: list[str] = Field(default_factory=list)


class EvaluationReport(BaseModel):
    """Benchmark comparison metrics against a ground truth dataset."""

    model_config = ConfigDict(extra="forbid")

    n_predicted: int
    n_ground_truth: int
    scope_filtered_predictions: int = 0
    true_positives: int
    false_positives: int
    false_negatives: int
    precision: float
    recall: float
    f1: float
    median_geo_error_km: Optional[float] = None
    mean_geo_error_km: Optional[float] = None
    grounding_rate: float
    relation_grounding_rate: float = 0.0
    relation_audited_records: int = 0
    relation_supported_records: int = 0
    eoo_pred_km2: Optional[float] = None
    eoo_truth_km2: Optional[float] = None
    eoo_ratio: Optional[float] = None
    eoo_reference_species: int = 0
    eoo_predicted_species: int = 0
    eoo_eligible_species: int = 0
    eoo_ratio_species: int = 0
    eoo_missing_species: int = 0
    eoo_ratios_by_species: dict[str, float] = Field(default_factory=dict)
    per_species: dict[str, dict[str, float | int | None]] = Field(default_factory=dict)


class FileRunError(BaseModel):
    """Recorded failure for a single document inside a batch run."""

    model_config = ConfigDict(extra="forbid")

    source_file: str
    error: str


class BatchRunSummary(BaseModel):
    """Execution telemetry and provenance metadata for a batch extraction run."""

    model_config = ConfigDict(extra="forbid")

    provider: str
    model: str
    mineru_enabled: bool = False
    chunking_strategy: str = "auto"
    total_files: int = 0
    succeeded_files: int = 0
    cached_files: int = 0
    failed_files: list[FileRunError] = Field(default_factory=list)
    partial_files: list[FileRunError] = Field(default_factory=list)
    total_records: int = 0
    georeferenced_records: int = 0
    elapsed_s: float = 0.0
    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0
    run_fingerprint: str = ""


class BundleExtractionResult(BaseModel):
    """Records and graph-level artifacts for a main document and its supplements."""

    model_config = ConfigDict(extra="forbid")

    records: list[OccurrenceRecord]
    summary: BatchRunSummary
    manifest: BundleManifest
    evidence_graph: EvidenceGraph
    coverage_reports: dict[str, DocumentCoverageReport] = Field(default_factory=dict)
    merge_reports: dict[str, RecordMergeReport] = Field(default_factory=dict)
