"""Evidence-preserving consolidation of duplicate occurrence records."""

from __future__ import annotations

import re
from typing import Optional

from occsift.geo.coords import haversine_km
from occsift.schemas import OccurrenceRecord, RecordMergeReport


def _name_key(value: str) -> str:
    return re.sub(r"\s+", " ", value.strip().lower())


def _locality_key(value: str | None) -> str:
    return re.sub(r"\s+", " ", (value or "").strip().lower())


def _has_coords(record: OccurrenceRecord) -> bool:
    return record.decimal_latitude is not None and record.decimal_longitude is not None


def _distance(left: OccurrenceRecord, right: OccurrenceRecord) -> Optional[float]:
    if not (_has_coords(left) and _has_coords(right)):
        return None
    return haversine_km(
        left.decimal_latitude,
        left.decimal_longitude,
        right.decimal_latitude,
        right.decimal_longitude,
    )


def _span_key(span: object) -> tuple[object, ...]:
    return (
        span.role,
        span.block_id,
        span.page_start,
        span.page_end,
        span.table_id,
        span.row_id,
        span.cell_id,
        re.sub(r"\s+", " ", span.text.strip().lower()),
    )


def _merge_into(canonical: OccurrenceRecord, record: OccurrenceRecord) -> None:
    canonical.source_record_ids = list(dict.fromkeys(canonical.source_record_ids + record.source_record_ids + [record.record_id]))
    canonical.locality_variants = list(
        dict.fromkeys(
            canonical.locality_variants
            + record.locality_variants
            + ([record.verbatim_locality] if record.verbatim_locality else [])
        )
    )
    canonical.source_block_ids = list(dict.fromkeys(canonical.source_block_ids + record.source_block_ids))
    canonical.cell_ids = list(dict.fromkeys(canonical.cell_ids + record.cell_ids))
    spans = { _span_key(span): span for span in canonical.evidence_spans + record.evidence_spans }
    canonical.evidence_spans = list(spans.values())
    for field in (
        "vernacular_name",
        "verbatim_locality",
        "country",
        "state_province",
        "verbatim_coordinates",
        "decimal_latitude",
        "decimal_longitude",
        "event_date",
        "elevation_m",
        "depth_m",
    ):
        if getattr(canonical, field) is None and getattr(record, field) is not None:
            setattr(canonical, field, getattr(record, field))
    if canonical.coordinate_source == "missing" and record.coordinate_source != "missing":
        canonical.coordinate_source = record.coordinate_source
        canonical.coordinate_uncertainty_m = record.coordinate_uncertainty_m
    if record.notes and record.notes not in (canonical.notes or ""):
        canonical.notes = "; ".join(part for part in (canonical.notes, record.notes) if part)


def consolidate_records(
    records: list[OccurrenceRecord],
    distance_threshold_km: float = 1.0,
) -> tuple[list[OccurrenceRecord], RecordMergeReport]:
    ordered = sorted(
        records,
        key=lambda record: (not _has_coords(record), -len(record.evidence_spans), record.record_id),
    )
    groups: list[dict[str, object]] = []
    conflicts: list[str] = []
    conflict_ids: set[str] = set()
    merged_duplicates = 0

    for record in ordered:
        record.source_record_ids = list(dict.fromkeys(record.source_record_ids + [record.record_id]))
        if record.verbatim_locality:
            record.locality_variants = list(dict.fromkeys(record.locality_variants + [record.verbatim_locality]))
        best: Optional[dict[str, object]] = None
        best_distance = float("inf")
        for group in groups:
            canonical = group["canonical"]
            assert isinstance(canonical, OccurrenceRecord)
            if _name_key(canonical.scientific_name) != _name_key(record.scientific_name):
                continue
            distance = _distance(canonical, record)
            same_locality = bool(
                _locality_key(canonical.verbatim_locality)
                and _locality_key(canonical.verbatim_locality) == _locality_key(record.verbatim_locality)
            )
            if distance is not None:
                if distance <= distance_threshold_km:
                    if distance < best_distance:
                        best = group
                        best_distance = distance
                elif same_locality:
                    message = f"{canonical.record_id} <-> {record.record_id}: same locality, coordinates differ by {distance:.3f} km"
                    if message not in conflicts:
                        conflicts.append(message)
                    conflict_ids.update({canonical.record_id, record.record_id})
                    if "coordinate_conflict" not in canonical.qc_flags:
                        canonical.qc_flags.append("coordinate_conflict")
                    if "coordinate_conflict" not in record.qc_flags:
                        record.qc_flags.append("coordinate_conflict")
            elif same_locality:
                best = group
                break
        if best is None:
            groups.append({"canonical": record, "members": [record.record_id]})
            continue
        canonical = best["canonical"]
        assert isinstance(canonical, OccurrenceRecord)
        _merge_into(canonical, record)
        best["members"] = list(dict.fromkeys(list(best["members"]) + [record.record_id]))
        merged_duplicates += 1

    output = [group["canonical"] for group in groups]
    for record in output:
        if record.record_id in conflict_ids and "coordinate_conflict" not in record.qc_flags:
            record.qc_flags.append("coordinate_conflict")
    report = RecordMergeReport(
        input_records=len(records),
        output_records=len(output),
        merged_duplicates=merged_duplicates,
        conflict_records=len(conflict_ids),
        conflicts=conflicts,
    )
    return output, report
