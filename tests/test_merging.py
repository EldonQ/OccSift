from __future__ import annotations

import pytest

from occsift.postprocess.merging import consolidate_records
from occsift.schemas import EvidenceSpan, OccurrenceRecord


def _record(
    record_id: str,
    locality: str,
    lat: float | None,
    lon: float | None,
    cell_id: str,
) -> OccurrenceRecord:
    return OccurrenceRecord(
        record_id=record_id,
        doc_id="doc",
        source_file="doc.csv",
        scientific_name="Ginkgo biloba",
        verbatim_locality=locality,
        decimal_latitude=lat,
        decimal_longitude=lon,
        coordinate_source="explicit_parsed" if lat is not None and lon is not None else "missing",
        block_id="table",
        table_id="table",
        row_id=f"row_{record_id}",
        cell_ids=[cell_id],
        source_block_ids=["table"],
        evidence_spans=[
            EvidenceSpan(
                role="taxon",
                block_id="table",
                page_start=1,
                page_end=1,
                text="Ginkgo biloba",
                table_id="table",
                row_id=f"row_{record_id}",
                cell_id=cell_id,
            )
        ],
    )


def test_consolidate_merges_duplicates_and_preserves_evidence() -> None:
    records = [
        _record("r1", "Site A", 30.0, 120.0, "c1"),
        _record("r2", "Site A", 30.0, 120.0, "c2"),
    ]
    merged, report = consolidate_records(records)
    assert len(merged) == 1
    assert set(merged[0].source_record_ids) == {"r1", "r2"}
    assert set(merged[0].cell_ids) == {"c1", "c2"}
    assert len(merged[0].evidence_spans) == 2
    assert report.merged_duplicates == 1


def test_consolidate_merges_locality_variants_at_same_coordinate() -> None:
    records = [
        _record("r1", "Site A", 30.0, 120.0, "c1"),
        _record("r2", "Site A, north shore", 30.0, 120.0, "c2"),
    ]
    merged, _ = consolidate_records(records)
    assert len(merged) == 1
    assert set(merged[0].locality_variants) == {"Site A", "Site A, north shore"}


def test_consolidate_flags_coordinate_conflict_without_merging() -> None:
    records = [
        _record("r1", "Site A", 30.0, 120.0, "c1"),
        _record("r2", "Site A", 30.1, 120.0, "c2"),
    ]
    merged, report = consolidate_records(records, distance_threshold_km=1.0)
    assert len(merged) == 2
    assert report.conflict_records == 2
    assert all("coordinate_conflict" in record.qc_flags for record in merged)


def test_consolidate_attaches_missing_coordinate_record_to_located_record() -> None:
    records = [
        _record("r1", "Site A", None, None, "c1"),
        _record("r2", "Site A", 30.0, 120.0, "c2"),
    ]
    merged, report = consolidate_records(records)
    assert len(merged) == 1
    assert merged[0].decimal_latitude == pytest.approx(30.0)
    assert report.merged_duplicates == 1
