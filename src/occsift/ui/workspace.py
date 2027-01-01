"""Validation and data exchange for one workbench session. No Streamlit state here."""

from __future__ import annotations

import json
import tempfile
from collections import defaultdict
from pathlib import Path
from typing import Literal

import pandas as pd
from pydantic import BaseModel, ConfigDict, FiniteFloat, PositiveInt

from occsift.postprocess.export import export_json
from occsift.schemas import OccurrenceRecord


class _Point(BaseModel):
    """Validate only fields consumed by the workbench. Preserve the full original JSON."""

    model_config = ConfigDict(strict=True)
    id: PositiveInt
    status: Literal["linked", "review", "excluded", "pending"]
    lat: FiniteFloat | None = None
    lon: FiniteFloat | None = None
    page: PositiveInt | None = None
    records: list[str] | None = None
    rejected_candidate: dict | None = None


class _Ledger(BaseModel):
    model_config = ConfigDict(strict=True)
    doc_id: str
    points: list[_Point]
    settings: dict | None = None
    calls: int = 0
    total_tokens: int = 0


def load_batch(files) -> tuple[list[OccurrenceRecord], list[dict]]:
    """Read one or more paired or separate exports, including multi-document ledgers."""
    records = []
    reports = []
    for file in files:
        data = json.loads(file.getvalue().decode("utf-8-sig"))
        if isinstance(data, dict) and ("reports" in data or "points" in data):
            entries = data.get("reports", [data])
            if not isinstance(entries, list):
                raise ValueError("Expected a reports list.")
            for report in entries:
                ledger = _Ledger.model_validate(report)
                if not ledger.doc_id.strip() or len({p.id for p in ledger.points}) != len(ledger.points):
                    raise ValueError("Each ledger needs a document ID and unique point IDs.")
                reports.append(report)
        else:
            items = data.get("records") if isinstance(data, dict) else data
            if not isinstance(items, list):
                raise ValueError("Expected occurrences.json, points.json or scan.json.")
            records.extend(OccurrenceRecord.model_validate(item) for item in items)
    if len({r.record_id for r in records}) != len(records):
        raise ValueError("Repeated record IDs. Choose one export per run.")
    if len({r["doc_id"] for r in reports}) != len(reports):
        raise ValueError("Repeated ledger. Choose one ledger per document.")
    return records, reports


def review_ledgers(records: list[OccurrenceRecord], reports: list[dict]) -> list[dict]:
    """Keep manually resolved mentions out of the live queue and map without editing the audit trail."""
    curated = {r.record_id for r in records if "human_curated_from_review" in r.qc_flags}
    if not curated:
        return reports
    result = []
    for report in reports:
        points = []
        for point in report["points"]:
            rid = f"{report['doc_id']}_hitl_p{point['id']}"
            if rid in curated and point["status"] != "linked":
                point = point | {"status": "linked", "records": [rid], "reason": "human_curated"}
            points.append(point)
        result.append(report | {"points": points})
    return result


def review_frame(records: list[OccurrenceRecord]) -> pd.DataFrame:
    """Keep the editor's input stable across reruns. Approval must be explicit."""
    return pd.DataFrame([{
        "approved": r.approved is True,
        "scientific_name": r.scientific_name,
        "vernacular_name": r.vernacular_name or "",
        "decimal_latitude": r.decimal_latitude,
        "decimal_longitude": r.decimal_longitude,
        "verbatim_locality": r.verbatim_locality or "",
        "qc_status": r.qc_status,
        "qc_flags": ", ".join(r.qc_flags),
        "verbatim_quote": r.verbatim_quote or "",
        "record_id": r.record_id,
    } for r in records]).astype({"decimal_latitude": float, "decimal_longitude": float})


def edited_records(original: list[OccurrenceRecord], frame: pd.DataFrame) -> list[OccurrenceRecord]:
    """Apply changes to copies. Preserve original quotes and clear stale taxon matches."""
    result = []
    for rec, row in zip(original, frame.to_dict("records"), strict=True):
        updated = rec.model_copy(deep=True)
        for key in ("scientific_name", "vernacular_name", "verbatim_locality"):
            value = row[key]
            clean = str(value).strip() if pd.notna(value) else ""
            if key == "scientific_name" and not clean:
                raise ValueError(f"{rec.record_id} · scientific_name")
            setattr(updated, key, clean or None)
        if updated.scientific_name != rec.scientific_name:
            for key in ("accepted_scientific_name", "taxon_rank", "kingdom", "gbif_usage_key", "taxon_match_type"):
                setattr(updated, key, None)
        for key, bound in (("decimal_latitude", 90), ("decimal_longitude", 180)):
            value = float(row[key]) if pd.notna(row[key]) else None
            if value is not None and not -bound <= value <= bound and value != getattr(rec, key):
                raise ValueError(f"{rec.record_id} · {key}")
            setattr(updated, key, value)
        if (updated.decimal_latitude, updated.decimal_longitude) != (rec.decimal_latitude, rec.decimal_longitude):
            updated.coordinate_uncertainty_m = None
            updated.coordinate_source = "missing" if None in (updated.decimal_latitude, updated.decimal_longitude) else "human_curated"
        if updated != rec:
            updated.qc_flags = list(dict.fromkeys([*rec.qc_flags, "human_edited"]))
            updated.qc_status = "warning" if rec.qc_status == "pass" else rec.qc_status
            updated.relation_grounding_score = None
        approved = bool(row["approved"])
        if approved != bool(rec.approved):
            updated.approved = approved
        result.append(updated)
    return result


def spatial_outputs(records, reports, relief: bool, download: bool) -> tuple[dict, dict[str, bytes]]:
    """Replay the CLI on a temporary per-document export, without exposing paths as input."""
    from occsift.postprocess.spatial_report import run_spatial

    groups = defaultdict(list)
    for record in records:
        groups[record.doc_id].append(record)
    ledgers = {r["doc_id"]: r for r in review_ledgers(records, reports)}
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        for idx, doc in enumerate(sorted(groups.keys() | ledgers.keys())):
            folder = root / "batch" / str(idx)
            export_json(groups[doc], folder / "occurrences.json")
            if doc in ledgers:
                (folder / "points.json").write_text(json.dumps(ledgers[doc]), encoding="utf-8")
        out = root / "out"
        summary = run_spatial([root / "batch"], out, Path(".cache/spatial"), download, relief)
        return summary, {path.name: path.read_bytes() for path in out.iterdir()}
