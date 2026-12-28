"""End-to-end occurrence extraction pipeline orchestrating ingest, LLM, geo, QC, batching, and resume."""

from __future__ import annotations

import csv
import hashlib
import json
import math
import time
from collections.abc import Callable
from pathlib import Path
from typing import Optional

from occsift.pipeline.chunking import build_document_context, chunk_document
from occsift.pipeline.bundle import discover_bundle
from occsift.config import OccSiftConfig
from occsift.pipeline.coverage import audit_document_coverage
from occsift.pipeline.evidence_graph import (
    EvidenceGraphBuilder,
    build_document_graph,
    build_record_graph,
    canonicalize_graph,
    merge_graphs,
    validate_relation_paths,
)
from occsift.pipeline.extractor import extract_chunk_records
from occsift.geo.coords import parse_coordinate_pair
from occsift.geo.geocoder import BaseGeocoder, create_geocoder
from occsift.parsers.document import parse_document, parse_raw_text
from occsift.llm.base import BaseLLMClient
from occsift.llm.clients import create_llm_client
from occsift.llm.prompts import SYSTEM_PROMPT
from occsift.parsers.mineru import MinerUClient
from occsift.pipeline.merging import consolidate_records
from occsift.pipeline.provenance import attach_provenance
from occsift.postprocess.qc import run_qc
from occsift.schemas import (
    BatchRunSummary,
    BundleExtractionResult,
    BundleManifest,
    CoordinateSource,
    DocumentCoverageReport,
    DocumentBlock,
    EvidenceGraph,
    EvidenceSpan,
    FileRunError,
    OccurrenceRecord,
    ParsedDocument,
    RawExtractedRecord,
    RecordMergeReport,
    TextChunk,
)
from occsift.parsers.tabular import TABULAR_SUFFIXES, extract_tabular_file
from occsift.pipeline.table_extract import extract_checklist_pdf, extract_docx_material_examined, extract_docx_occurrence_tables, extract_gbif_csv, extract_holotype_localities_pdf, extract_jats_checklist, extract_jats_material_examined, extract_jats_taxon_treatments, extract_material_examined_pdf, extract_pdf_occurrence_tables, extract_presence_absence_pdf, merge_holotype_localities
from occsift.postprocess.taxonomy import GBIFTaxonomyResolver, normalize_scientific_name

SUPPORTED_SUFFIXES = {".pdf", ".txt", ".md", ".markdown", ".docx", ".xml", ".jats"} | TABULAR_SUFFIXES


def discover_input_files(inputs: list[str | Path]) -> list[Path]:
    """Expand directories recursively for supported suffixes and deduplicate file paths."""
    found: list[Path] = []
    seen: set[Path] = set()

    for item in inputs:
        path = Path(item)
        if path.is_dir():
            candidates = sorted(
                p for p in path.rglob("*") if p.is_file() and p.suffix.lower() in SUPPORTED_SUFFIXES
            )
            for cand in candidates:
                resolved = cand.resolve()
                if resolved not in seen:
                    seen.add(resolved)
                    found.append(cand)
        else:
            resolved = path.resolve()
            if resolved not in seen:
                seen.add(resolved)
                found.append(path)
    return found


class ExtractionPipeline:
    """High-level orchestrator for extracting and validating species occurrence data."""

    def __init__(
        self,
        config: Optional[OccSiftConfig] = None,
        llm_client: Optional[BaseLLMClient] = None,
        geocoder: Optional[BaseGeocoder] = None,
        mineru_client: Optional[MinerUClient] = None,
        taxonomy_resolver: Optional[GBIFTaxonomyResolver] = None,
    ) -> None:
        self.config = config or OccSiftConfig()
        self.llm_client = llm_client or create_llm_client(self.config.llm)
        self.geocoder = geocoder if geocoder is not None else create_geocoder(self.config.geocoding)
        self.mineru_client = mineru_client
        self.taxonomy_resolver = (
            taxonomy_resolver
            if taxonomy_resolver is not None
            else (GBIFTaxonomyResolver(self.config.taxonomy) if self.config.taxonomy.enabled else None)
        )
        self._last_usage: dict[str, int] = {
            "prompt_tokens": 0,
            "completion_tokens": 0,
            "total_tokens": 0,
        }
        self.last_coverage_report: Optional[DocumentCoverageReport] = None
        self.last_merge_report: Optional[RecordMergeReport] = None
        self.last_bundle_manifest: Optional[BundleManifest] = None
        self.last_evidence_graph: Optional[EvidenceGraph] = None
        self.last_batch_artifacts: dict[str, dict[str, object]] = {}

    def _reset_usage(self) -> None:
        self._last_usage = {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0}

    def _accumulate_usage(self) -> None:
        usage = getattr(self.llm_client, "last_usage", None) or {}
        self._last_usage["prompt_tokens"] += int(usage.get("prompt_tokens", 0) or 0)
        self._last_usage["completion_tokens"] += int(usage.get("completion_tokens", 0) or 0)
        self._last_usage["total_tokens"] += int(usage.get("total_tokens", 0) or 0)

    def _raw_to_record(
        self,
        raw: RawExtractedRecord,
        doc: ParsedDocument,
        chunk: TextChunk,
        rec_id: str,
        mismatch_ids: set[str],
    ) -> OccurrenceRecord:
        lat: Optional[float] = raw.decimal_latitude
        lon: Optional[float] = raw.decimal_longitude
        coord_source: CoordinateSource = "missing"
        uncertainty_m: Optional[float] = None

        if raw.verbatim_coordinates and not raw.coordinate_is_range:
            parsed = parse_coordinate_pair(raw.verbatim_coordinates)
            if parsed is not None:
                if lat is not None and lon is not None:
                    if (
                        abs(parsed.latitude - lat) > self.config.qc.coord_mismatch_deg
                        or abs(parsed.longitude - lon) > self.config.qc.coord_mismatch_deg
                    ):
                        mismatch_ids.add(rec_id)
                lat = parsed.latitude
                lon = parsed.longitude
                coord_source = "explicit_parsed"
                uncertainty_m = round(parsed.precision_deg * 111_320.0, 1)

        if coord_source == "missing" and lat is not None and lon is not None:
            coord_source = "llm_extracted"

        if (lat is None or lon is None) and self.geocoder is not None and not raw.coordinate_is_range:
            query_parts = [
                part
                for part in (raw.verbatim_locality, raw.state_province, raw.country)
                if part and part.strip()
            ]
            if query_parts:
                geo_res = self.geocoder.geocode(", ".join(query_parts))
                if geo_res is not None:
                    lat = geo_res.latitude
                    lon = geo_res.longitude
                    uncertainty_m = geo_res.uncertainty_m
                    coord_source = "geocoded"

        if lat is not None and (math.isnan(lat) or math.isinf(lat)):
            lat = None
        if lon is not None and (math.isnan(lon) or math.isinf(lon)):
            lon = None

        evidence_spans: list[EvidenceSpan] = []
        if raw.verbatim_quote and raw.source_block_id:
            evidence_spans.append(
                EvidenceSpan(
                    role="relation",
                    block_id=raw.source_block_id,
                    page_start=raw.page_start or chunk.page_start,
                    page_end=raw.page_end or raw.page_start or chunk.page_end,
                    text=raw.verbatim_quote,
                    table_id=raw.table_id,
                    row_id=raw.row_id,
                )
            )
        for field, target_cell_id in raw.field_cell_ids.items():
            if field == "scientific_name":
                role = "taxon"
                text = raw.scientific_name
            elif field == "verbatim_locality":
                role = "locality"
                text = raw.verbatim_locality or ""
            elif field in {"verbatim_coordinates", "decimal_latitude", "decimal_longitude"}:
                role = "coordinate"
                text = raw.verbatim_coordinates or f"{raw.decimal_latitude}, {raw.decimal_longitude}"
            else:
                role = "relation"
                text = raw.verbatim_quote or ""
            evidence_spans.append(
                EvidenceSpan(
                    role=role,
                    block_id=raw.source_block_id or chunk.chunk_id,
                    page_start=raw.page_start or chunk.page_start,
                    page_end=raw.page_end or raw.page_start or chunk.page_end,
                    text=text,
                    table_id=raw.table_id,
                    row_id=raw.row_id,
                    cell_id=target_cell_id,
                )
            )

        return OccurrenceRecord(
            record_id=rec_id,
            doc_id=doc.doc_id,
            source_file=doc.source_path,
            chunk_id=chunk.chunk_id,
            block_id=raw.source_block_id,
            table_id=raw.table_id,
            row_id=raw.row_id,
            cell_ids=list(raw.field_cell_ids.values()),
            context_block_ids=list(raw.context_block_ids),
            evidence_spans=evidence_spans,
            page_start=raw.page_start or chunk.page_start,
            page_end=raw.page_end or raw.page_start or chunk.page_end,
            section_header=chunk.section_header,
            scientific_name=normalize_scientific_name(raw.scientific_name),
            vernacular_name=raw.vernacular_name,
            verbatim_locality=raw.verbatim_locality,
            country=raw.country,
            state_province=raw.state_province,
            verbatim_coordinates=raw.verbatim_coordinates,
            decimal_latitude=lat,
            decimal_longitude=lon,
            geodetic_datum="WGS84",
            coordinate_source=coord_source,
            coordinate_uncertainty_m=uncertainty_m,
            event_date=raw.event_date,
            elevation_m=raw.elevation_m,
            depth_m=raw.depth_m,
            verbatim_quote=raw.verbatim_quote,
            notes=raw.notes,
        )

    @staticmethod
    def _merge_raw_records(*groups: list[RawExtractedRecord]) -> list[RawExtractedRecord]:
        merged: list[RawExtractedRecord] = []
        seen: set[tuple[str, str, float | None, float | None]] = set()
        for group in groups:
            for record in group:
                key = (
                    record.scientific_name.strip().lower(),
                    (record.verbatim_locality or "").strip().lower(),
                    round(record.decimal_latitude, 6) if record.decimal_latitude is not None else None,
                    round(record.decimal_longitude, 6) if record.decimal_longitude is not None else None,
                )
                if key not in seen:
                    seen.add(key)
                    merged.append(record)
        return merged

    def _finalize_with_coverage(
        self,
        doc: ParsedDocument,
        records: list[OccurrenceRecord],
        parser_name: str,
    ) -> list[OccurrenceRecord]:
        self.last_coverage_report = audit_document_coverage(doc, records, parser_name)
        return records

    def extract_document(
        self,
        doc: ParsedDocument,
        on_event: Optional[Callable[[dict[str, object]], None]] = None,
    ) -> list[OccurrenceRecord]:
        """Run chunking, extraction, coordinate resolution, geocoding, and QC on a ParsedDocument."""
        def _emit(event: dict[str, object]) -> None:
            if on_event is not None:
                on_event(event)

        chunks = chunk_document(doc, self.config.chunking)
        if not chunks:
            raise ValueError("No extractable text blocks; OCR or a different parser may be required")
        _emit({"stage": "chunk_plan", "doc_id": doc.doc_id, "total_chunks": len(chunks), "strategy": self.config.chunking.strategy})
        chunk_map = {
            chunk.chunk_id: "\n\n".join(part for part in (chunk.text, chunk.context_header) if part)
            for chunk in chunks
        }
        records: list[OccurrenceRecord] = []
        mismatch_ids: set[str] = set()
        counter = 0
        graph_builder = EvidenceGraphBuilder(doc.doc_id)

        for idx, chunk in enumerate(chunks, start=1):
            _emit(
                {
                    "stage": "chunk_start",
                    "chunk_index": idx,
                    "total_chunks": len(chunks),
                    "chars": len(chunk.text),
                    "section": chunk.section_header or "",
                }
            )
            t_chunk = time.monotonic()
            raw_records = extract_chunk_records(
                chunk,
                llm_client=self.llm_client,
                max_retries=self.config.llm.max_retries,
                graph_builder=graph_builder,
            )
            self._accumulate_usage()
            _emit(
                {
                    "stage": "chunk_done",
                    "chunk_index": idx,
                    "total_chunks": len(chunks),
                    "raw_records": len(raw_records),
                    "elapsed_s": round(time.monotonic() - t_chunk, 2),
                }
            )
            for raw in raw_records:
                counter += 1
                rec_id = raw.record_id or f"{doc.doc_id}_r{counter:04d}"
                records.append(self._raw_to_record(raw, doc, chunk, rec_id, mismatch_ids))

        if self.config.qc.merge_duplicates:
            records, self.last_merge_report = consolidate_records(records)
        self._attach_missing_provenance(doc, records)
        builder_graph = graph_builder.build()
        self.last_evidence_graph = canonicalize_graph(
            merge_graphs(
                build_document_graph(doc),
                builder_graph,
                build_record_graph(records),
            ),
            {record.record_id for record in records},
        )
        validate_relation_paths(self.last_evidence_graph, records)
        if self.taxonomy_resolver is not None:
            self.taxonomy_resolver.enrich_records(records)

        records = run_qc(
            records,
            chunk_map=chunk_map,
            config=self.config.qc,
            existing_mismatch_ids=mismatch_ids,
        )
        _emit({"stage": "complete", "records": len(records)})
        return self._finalize_with_coverage(doc, records, f"llm:{self.config.chunking.strategy}")

    def _attach_missing_provenance(self, doc: ParsedDocument, records: list[OccurrenceRecord]) -> None:
        if records:
            attach_provenance(doc, records)

    def _finalize_deterministic_records(
        self,
        doc: ParsedDocument,
        raw_records: list[RawExtractedRecord],
        section_header: str,
        evidence_graph: Optional[EvidenceGraph] = None,
    ) -> list[OccurrenceRecord]:
        chunk = TextChunk(
            chunk_id=f"{doc.doc_id}_table",
            doc_id=doc.doc_id,
            doc_title=doc.title,
            page_start=1,
            page_end=max(page.page_number for page in doc.pages),
            section_header=section_header,
            text="\n".join(record.verbatim_quote or "" for record in raw_records),
        )
        mismatch_ids: set[str] = set()
        records = [
            self._raw_to_record(raw, doc, chunk, raw.record_id or f"{doc.doc_id}_r{index:04d}", mismatch_ids)
            for index, raw in enumerate(raw_records, start=1)
        ]
        if self.config.qc.merge_duplicates:
            records, self.last_merge_report = consolidate_records(records)
        self._attach_missing_provenance(doc, records)
        document_graph = build_document_graph(doc)
        if evidence_graph is not None:
            self.last_evidence_graph = canonicalize_graph(
                merge_graphs(document_graph, evidence_graph, build_record_graph(records)),
                {record.record_id for record in records},
            )
        else:
            self.last_evidence_graph = canonicalize_graph(
                merge_graphs(document_graph, build_record_graph(records)),
                {record.record_id for record in records},
            )
        validate_relation_paths(self.last_evidence_graph, records)
        if self.taxonomy_resolver is not None:
            self.taxonomy_resolver.enrich_records(records)
        records = run_qc(
            records,
            chunk_map={chunk.chunk_id: chunk.text},
            config=self.config.qc,
            existing_mismatch_ids=mismatch_ids,
        )
        return self._finalize_with_coverage(doc, records, section_header)

    def _finalize_census_records(
        self,
        doc: ParsedDocument,
        raw_records: list[RawExtractedRecord],
        section_header: str,
        evidence_graph: Optional[EvidenceGraph] = None,
    ) -> list[OccurrenceRecord]:
        block_map = {block.block_id: block for block in doc.blocks}
        chunk_map: dict[str, str] = {}
        records: list[OccurrenceRecord] = []
        mismatch_ids: set[str] = set()
        for index, raw in enumerate(raw_records, start=1):
            block_id = raw.source_block_id or f"{doc.doc_id}_table_r{index}"
            block = block_map.get(block_id)
            chunk = TextChunk(
                chunk_id=block_id,
                doc_id=doc.doc_id,
                doc_title=doc.title,
                page_start=raw.page_start or (block.page_start if block else 1),
                page_end=raw.page_end or (block.page_end if block else max(page.page_number for page in doc.pages)),
                section_header=block.section_header if block else section_header,
                text=block.text if block else (raw.verbatim_quote or ""),
            )
            chunk_map[chunk.chunk_id] = chunk.text
            records.append(
                self._raw_to_record(raw, doc, chunk, raw.record_id or f"{doc.doc_id}_r{index:04d}", mismatch_ids)
            )

        coverage = audit_document_coverage(doc, records, section_header)
        residual_blocks = [block_map[item.block_id] for item in coverage.blocks if item.status == "needs_review"]
        failed_blocks: dict[str, str] = {}
        graph_builder = EvidenceGraphBuilder(doc.doc_id)
        if self.config.qc.census_fallback and residual_blocks:
            context_header = build_document_context(doc) if self.config.chunking.inherit_context else ""
            for block in residual_blocks:
                chunk = TextChunk(
                    chunk_id=block.block_id,
                    doc_id=doc.doc_id,
                    doc_title=doc.title,
                    page_start=block.page_start,
                    page_end=block.page_end,
                    section_header=block.section_header,
                    context_header=context_header,
                    text=block.text,
                )
                try:
                    raw_fallback = extract_chunk_records(
                        chunk,
                        llm_client=self.llm_client,
                        max_retries=self.config.llm.max_retries,
                        graph_builder=graph_builder,
                    )
                    self._accumulate_usage()
                    chunk_map[chunk.chunk_id] = chunk.text
                    for raw in raw_fallback:
                        records.append(
                            self._raw_to_record(raw, doc, chunk, raw.record_id or f"{doc.doc_id}_r{len(records) + 1:04d}", mismatch_ids)
                        )
                except Exception as exc:
                    failed_blocks[block.block_id] = f"{type(exc).__name__}: {exc}"

        if self.config.qc.merge_duplicates:
            records, self.last_merge_report = consolidate_records(records)
        self._attach_missing_provenance(doc, records)
        base_graph = evidence_graph or EvidenceGraph()
        builder_graph = graph_builder.build()
        self.last_evidence_graph = canonicalize_graph(
            merge_graphs(
                build_document_graph(doc),
                base_graph,
                builder_graph,
                build_record_graph(records),
            ),
            {record.record_id for record in records},
        )
        validate_relation_paths(self.last_evidence_graph, records)
        if self.taxonomy_resolver is not None:
            self.taxonomy_resolver.enrich_records(records)
        records = run_qc(
            records,
            chunk_map=chunk_map,
            config=self.config.qc,
            existing_mismatch_ids=mismatch_ids,
        )
        coverage = audit_document_coverage(doc, records, section_header)
        for item in coverage.blocks:
            if item.block_id in failed_blocks:
                item.status = "failed"
                item.error = failed_blocks[item.block_id]
        coverage.failed_blocks = sum(item.status == "failed" for item in coverage.blocks)
        coverage.needs_review_blocks = sum(item.status == "needs_review" for item in coverage.blocks)
        coverage.extracted_blocks = sum(item.status == "extracted" for item in coverage.blocks)
        coverage.coverage_rate = (
            round(coverage.extracted_blocks / coverage.candidate_blocks, 4)
            if coverage.candidate_blocks
            else 1.0
        )
        self.last_coverage_report = coverage
        return records

    def extract_file(
        self,
        path: str | Path,
        doc_id: Optional[str] = None,
        on_event: Optional[Callable[[dict[str, object]], None]] = None,
    ) -> list[OccurrenceRecord]:
        """Parse and extract occurrences from a PDF, TXT, MD, DOCX, JATS XML, XLSX, XLS, or CSV file."""
        file_path = Path(path)
        if file_path.suffix.lower() == ".csv":
            with file_path.open("r", encoding="utf-8-sig", newline="") as fh:
                headers = set(csv.DictReader(fh).fieldnames or [])
            if {"scientificName", "locality", "decimalLatitude", "decimalLongitude"}.issubset(headers):
                raw_records = extract_gbif_csv(file_path)
                doc_id = f"{file_path.stem}_{hashlib.sha1(str(file_path.resolve()).encode('utf-8')).hexdigest()[:8]}"
                doc = parse_raw_text("", doc_id=doc_id, title=file_path.stem, source_path=str(file_path))
                return self._finalize_deterministic_records(
                    doc,
                    raw_records,
                    "Deterministic GBIF occurrence CSV extraction",
                )
        if file_path.suffix.lower() in TABULAR_SUFFIXES:
            recs = extract_tabular_file(
                file_path,
                config=self.config,
                llm_client=self.llm_client,
                geocoder=self.geocoder,
            )
            if self.taxonomy_resolver is not None:
                self.taxonomy_resolver.enrich_records(recs)
                recs = run_qc(
                    recs,
                    chunk_map={r.chunk_id: (r.verbatim_quote or "") for r in recs},
                    config=self.config.qc,
                )
            self._accumulate_usage()
            return recs
        doc = parse_document(
            file_path,
            doc_id=doc_id,
            mineru_config=self.config.mineru,
            mineru_client=self.mineru_client,
        )
        if file_path.suffix.lower() == ".docx":
            graph_builder = EvidenceGraphBuilder(doc.doc_id)
            deterministic_records = self._merge_raw_records(
                extract_docx_occurrence_tables(file_path, graph_builder=graph_builder),
                extract_docx_material_examined(file_path),
            )
            if deterministic_records:
                return self._finalize_census_records(
                    doc,
                    deterministic_records,
                    "Deterministic DOCX occurrence-table/material-examined extraction",
                    evidence_graph=graph_builder.build(),
                )
        if file_path.suffix.lower() == ".pdf":
            graph_builder = EvidenceGraphBuilder(doc.doc_id)
            table_records = extract_presence_absence_pdf(file_path)
            occurrence_table_records = extract_pdf_occurrence_tables(file_path, graph_builder=graph_builder)
            checklist_records = extract_checklist_pdf(file_path)
            material_records = extract_material_examined_pdf(file_path)
            holotype_records = extract_holotype_localities_pdf(file_path)
            if material_records:
                material_records = merge_holotype_localities(material_records, holotype_records)
                def identity(record: RawExtractedRecord) -> tuple[object, ...]:
                    if record.coordinate_is_range:
                        return (record.scientific_name.lower(), "range", " ".join((record.verbatim_coordinates or "").split()))
                    if record.decimal_latitude is not None and record.decimal_longitude is not None:
                        return (record.scientific_name.lower(), "point", round(record.decimal_latitude, 6), round(record.decimal_longitude, 6))
                    return (record.scientific_name.lower(), "locality", " ".join((record.verbatim_locality or "").lower().split()))

                material_keys = {identity(record) for record in material_records}
                for record in holotype_records:
                    key = identity(record)
                    if key not in material_keys:
                        material_records.append(record)
                        material_keys.add(key)
            elif not table_records and not checklist_records:
                material_records = holotype_records
            deterministic_records = self._merge_raw_records(
                table_records,
                occurrence_table_records,
                checklist_records,
                material_records,
            )
            if deterministic_records:
                return self._finalize_census_records(
                    doc,
                    deterministic_records,
                    "Deterministic PDF table/checklist/material-examined extraction",
                    evidence_graph=graph_builder.build(),
                )
        if file_path.suffix.lower() in {".xml", ".jats"}:
            graph_builder = EvidenceGraphBuilder(doc.doc_id)
            checklist_records = extract_jats_checklist(file_path, graph_builder=graph_builder, doc_id=doc.doc_id)
            treatment_records = extract_jats_taxon_treatments(file_path)
            material_records = extract_jats_material_examined(file_path)
            deterministic_records = self._merge_raw_records(
                checklist_records,
                treatment_records,
                material_records,
            )
            if deterministic_records:
                return self._finalize_census_records(
                    doc,
                    deterministic_records,
                    "Deterministic JATS checklist/material-examined extraction",
                    evidence_graph=graph_builder.build(),
                )
        return self.extract_document(doc, on_event=on_event)

    def _batch_artifact(self) -> dict[str, object]:
        return {
            "evidence_graph": self.last_evidence_graph,
            "coverage_report": self.last_coverage_report,
            "merge_report": self.last_merge_report,
        }

    def _run_fingerprint(self) -> str:
        source_dir = Path(__file__).resolve().parent
        engine_files = sorted(path.relative_to(source_dir).as_posix() for path in source_dir.rglob("*.py"))
        payload = {
            "config": self.config.model_dump(mode="json"),
            "prompt_sha256": hashlib.sha256(SYSTEM_PROMPT.encode("utf-8")).hexdigest(),
            "environment_sha256": {
                path.name: hashlib.sha256(path.read_bytes()).hexdigest()
                for path in (source_dir.parents[1] / "requirements.lock", source_dir.parents[1] / "environment.json")
                if path.is_file()
            },
            "engine_sha256": {
                name: hashlib.sha256((source_dir / name).read_bytes()).hexdigest()
                for name in engine_files
            },
        }
        return hashlib.sha256(json.dumps(payload, sort_keys=True).encode("utf-8")).hexdigest()

    def _checkpoint_path(self, file_path: Path, checkpoint_dir: Path, fingerprint: str) -> Path:
        digest = hashlib.sha256(file_path.read_bytes()).hexdigest()[:12]
        return checkpoint_dir / f"{file_path.stem}_{digest}_{fingerprint[:12]}.json"

    def extract_batch(
        self,
        inputs: list[str | Path],
        checkpoint_dir: Optional[str | Path] = None,
        resume: bool = False,
    ) -> tuple[list[OccurrenceRecord], BatchRunSummary]:
        """Extract files/directories with per-file error isolation, checkpointing, and telemetry."""
        t0 = time.monotonic()
        self._reset_usage()
        self.last_batch_artifacts = {}
        fingerprint = self._run_fingerprint()
        files = discover_input_files(inputs)
        ckpt_root = Path(checkpoint_dir) if checkpoint_dir is not None else None
        if ckpt_root is not None:
            ckpt_root.mkdir(parents=True, exist_ok=True)

        all_records: list[OccurrenceRecord] = []
        succeeded = 0
        cached = 0
        failed: list[FileRunError] = []
        partial: list[FileRunError] = []

        for file_path in files:
            try:
                ckpt_file: Optional[Path] = None
                if ckpt_root is not None and file_path.is_file():
                    ckpt_file = self._checkpoint_path(file_path, ckpt_root, fingerprint)
                    if resume and ckpt_file.is_file():
                        payload = json.loads(ckpt_file.read_text(encoding="utf-8"))
                        if isinstance(payload, dict) and payload.get("fingerprint") == fingerprint:
                            recs = [OccurrenceRecord.model_validate(item) for item in payload.get("records", [])]
                            self.last_evidence_graph = (
                                EvidenceGraph.model_validate(payload["evidence_graph"])
                                if payload.get("evidence_graph") is not None
                                else None
                            )
                            self.last_coverage_report = (
                                DocumentCoverageReport.model_validate(payload["coverage_report"])
                                if payload.get("coverage_report") is not None
                                else None
                            )
                            self.last_merge_report = (
                                RecordMergeReport.model_validate(payload["merge_report"])
                                if payload.get("merge_report") is not None
                                else None
                            )
                            all_records.extend(recs)
                            cached += 1
                            succeeded += 1
                            self.last_batch_artifacts[str(file_path)] = self._batch_artifact()
                            if self.last_coverage_report is not None and (
                                self.last_coverage_report.needs_review_blocks > 0
                                or self.last_coverage_report.failed_blocks > 0
                            ):
                                partial.append(
                                    FileRunError(
                                        source_file=str(file_path),
                                        error=(
                                            f"Partial coverage: {self.last_coverage_report.needs_review_blocks} blocks need review, "
                                            f"{self.last_coverage_report.failed_blocks} blocks failed"
                                        ),
                                    )
                                )
                            continue

                self.last_evidence_graph = None
                self.last_coverage_report = None
                self.last_merge_report = None
                recs = self.extract_file(file_path)
                self.last_batch_artifacts[str(file_path)] = self._batch_artifact()
                if self.last_coverage_report is not None and (
                    self.last_coverage_report.needs_review_blocks > 0
                    or self.last_coverage_report.failed_blocks > 0
                ):
                    partial.append(
                        FileRunError(
                            source_file=str(file_path),
                            error=(
                                f"Partial coverage: {self.last_coverage_report.needs_review_blocks} blocks need review, "
                                f"{self.last_coverage_report.failed_blocks} blocks failed"
                            ),
                        )
                    )
                if ckpt_file is not None:
                    checkpoint_payload = {
                        "fingerprint": fingerprint,
                        "input_sha256": hashlib.sha256(file_path.read_bytes()).hexdigest(),
                        "records": [record.model_dump(mode="json") for record in recs],
                        "evidence_graph": self.last_evidence_graph.model_dump(mode="json") if self.last_evidence_graph else None,
                        "coverage_report": self.last_coverage_report.model_dump(mode="json") if self.last_coverage_report else None,
                        "merge_report": self.last_merge_report.model_dump(mode="json") if self.last_merge_report else None,
                    }
                    temporary_path = ckpt_file.with_suffix(".tmp")
                    temporary_path.write_text(
                        json.dumps(checkpoint_payload, ensure_ascii=False, indent=2),
                        encoding="utf-8",
                    )
                    temporary_path.replace(ckpt_file)
                all_records.extend(recs)
                succeeded += 1
            except Exception as exc:
                failed.append(FileRunError(source_file=str(file_path), error=str(exc)))

        elapsed = round(time.monotonic() - t0, 3)
        n_geo = sum(
            1 for r in all_records if r.decimal_latitude is not None and r.decimal_longitude is not None
        )
        summary = BatchRunSummary(
            provider=self.config.llm.provider,
            model=self.config.llm.resolve_model(),
            mineru_enabled=self.config.mineru.enabled,
            chunking_strategy=self.config.chunking.strategy,
            total_files=len(files),
            succeeded_files=succeeded,
            cached_files=cached,
            failed_files=failed,
            partial_files=partial,
            total_records=len(all_records),
            georeferenced_records=n_geo,
            elapsed_s=elapsed,
            prompt_tokens=self._last_usage["prompt_tokens"],
            completion_tokens=self._last_usage["completion_tokens"],
            total_tokens=self._last_usage["total_tokens"],
            run_fingerprint=fingerprint,
        )
        return all_records, summary

    def extract_bundle(
        self,
        main_path: str | Path,
        checkpoint_dir: Optional[str | Path] = None,
        resume: bool = False,
    ) -> tuple[list[OccurrenceRecord], BatchRunSummary, BundleManifest]:
        result = self.extract_bundle_with_details(main_path, checkpoint_dir, resume)
        return result.records, result.summary, result.manifest

    def extract_bundle_with_details(
        self,
        main_path: str | Path,
        checkpoint_dir: Optional[str | Path] = None,
        resume: bool = False,
    ) -> BundleExtractionResult:
        """Extract a bundle and aggregate its evidence graphs and coverage reports."""
        manifest = discover_bundle(main_path)
        self.last_bundle_manifest = manifest
        records, summary = self.extract_batch(
            [Path(item.path) for item in manifest.files],
            checkpoint_dir=checkpoint_dir,
            resume=resume,
        )
        graphs = [
            artifact["evidence_graph"]
            for artifact in self.last_batch_artifacts.values()
            if isinstance(artifact.get("evidence_graph"), EvidenceGraph)
        ]
        evidence_graph = canonicalize_graph(
            merge_graphs(*graphs),
            {record.record_id for record in records},
        )
        coverage_reports = {
            path: artifact["coverage_report"]
            for path, artifact in self.last_batch_artifacts.items()
            if isinstance(artifact.get("coverage_report"), DocumentCoverageReport)
        }
        merge_reports = {
            path: artifact["merge_report"]
            for path, artifact in self.last_batch_artifacts.items()
            if isinstance(artifact.get("merge_report"), RecordMergeReport)
        }
        return BundleExtractionResult(
            records=records,
            summary=summary,
            manifest=manifest,
            evidence_graph=evidence_graph,
            coverage_reports=coverage_reports,
            merge_reports=merge_reports,
        )

    def extract_files(self, paths: list[str | Path]) -> list[OccurrenceRecord]:
        """Extract occurrences across multiple documents/directories."""
        records, _ = self.extract_batch(paths)
        return records

    def extract_text(
        self,
        text: str,
        title: str = "Untitled Document",
        doc_id: str = "inline_text",
    ) -> list[OccurrenceRecord]:
        """Extract occurrences directly from an in-memory string."""
        doc = parse_raw_text(text=text, doc_id=doc_id, title=title)
        return self.extract_document(doc, on_event=on_event)
