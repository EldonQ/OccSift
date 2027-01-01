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


CoordinateSource = Literal["explicit_parsed", "llm_extracted", "geocoded", "human_curated", "missing"]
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
