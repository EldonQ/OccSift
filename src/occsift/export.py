"""Exporters for Darwin Core CSV, RFC 7946 GeoJSON, and JSON."""

from __future__ import annotations

import csv
import json
from pathlib import Path
from typing import Iterable

from occsift.schemas import OccurrenceRecord

DWC_COLUMNS = [
    "occurrenceID",
    "scientificName",
    "acceptedNameUsage",
    "taxonRank",
    "kingdom",
    "taxonID",
    "taxonMatchType",
    "vernacularName",
    "decimalLatitude",
    "decimalLongitude",
    "geodeticDatum",
    "coordinateUncertaintyInMeters",
    "verbatimCoordinates",
    "verbatimLocality",
    "country",
    "stateProvince",
    "eventDate",
    "minimumElevationInMeters",
    "minimumDepthInMeters",
    "coordinateSource",
    "groundingScore",
    "qcStatus",
    "qcFlags",
    "approved",
    "verbatimQuote",
    "bibliographicCitation",
    "pageRange",
    "sectionHeader",
    "occurrenceRemarks",
]


def record_to_dwc_row(rec: OccurrenceRecord) -> dict[str, object]:
    """Map an OccurrenceRecord to a Darwin Core-aligned dictionary."""
    page_range = (
        str(rec.page_start)
        if rec.page_start == rec.page_end
        else f"{rec.page_start}-{rec.page_end}"
    )
    return {
        "occurrenceID": rec.record_id,
        "scientificName": rec.scientific_name,
        "acceptedNameUsage": rec.accepted_scientific_name or "",
        "taxonRank": rec.taxon_rank or "",
        "kingdom": rec.kingdom or "",
        "taxonID": f"gbif:{rec.gbif_usage_key}" if rec.gbif_usage_key is not None else "",
        "taxonMatchType": rec.taxon_match_type or "",
        "vernacularName": rec.vernacular_name or "",
        "decimalLatitude": rec.decimal_latitude if rec.decimal_latitude is not None else "",
        "decimalLongitude": rec.decimal_longitude if rec.decimal_longitude is not None else "",
        "geodeticDatum": rec.geodetic_datum,
        "coordinateUncertaintyInMeters": (
            rec.coordinate_uncertainty_m if rec.coordinate_uncertainty_m is not None else ""
        ),
        "verbatimCoordinates": rec.verbatim_coordinates or "",
        "verbatimLocality": rec.verbatim_locality or "",
        "country": rec.country or "",
        "stateProvince": rec.state_province or "",
        "eventDate": rec.event_date or "",
        "minimumElevationInMeters": rec.elevation_m if rec.elevation_m is not None else "",
        "minimumDepthInMeters": rec.depth_m if rec.depth_m is not None else "",
        "coordinateSource": rec.coordinate_source,
        "groundingScore": rec.grounding_score,
        "qcStatus": rec.qc_status,
        "qcFlags": ";".join(rec.qc_flags),
        "approved": "" if rec.approved is None else str(rec.approved).lower(),
        "verbatimQuote": rec.verbatim_quote or "",
        "bibliographicCitation": rec.source_file,
        "pageRange": page_range,
        "sectionHeader": rec.section_header,
        "occurrenceRemarks": rec.notes or "",
    }


def export_darwin_core_csv(records: Iterable[OccurrenceRecord], path: str | Path) -> Path:
    """Write OccurrenceRecords to a UTF-8-SIG Darwin Core CSV file."""
    out = Path(path)
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("w", encoding="utf-8-sig", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=DWC_COLUMNS)
        writer.writeheader()
        for rec in records:
            writer.writerow(record_to_dwc_row(rec))
    return out


def records_to_geojson_dict(records: Iterable[OccurrenceRecord]) -> dict[str, object]:
    """Build an RFC 7946 GeoJSON FeatureCollection for records with valid coordinates."""
    features: list[dict[str, object]] = []
    for rec in records:
        if rec.decimal_latitude is None or rec.decimal_longitude is None:
            continue
        if not (-90.0 <= rec.decimal_latitude <= 90.0 and -180.0 <= rec.decimal_longitude <= 180.0):
            continue
        props = record_to_dwc_row(rec)
        features.append(
            {
                "type": "Feature",
                "geometry": {
                    "type": "Point",
                    "coordinates": [rec.decimal_longitude, rec.decimal_latitude],
                },
                "properties": props,
            }
        )
    return {"type": "FeatureCollection", "features": features}


def export_geojson(records: Iterable[OccurrenceRecord], path: str | Path) -> Path:
    """Write valid georeferenced records to GeoJSON."""
    out = Path(path)
    out.parent.mkdir(parents=True, exist_ok=True)
    payload = records_to_geojson_dict(records)
    out.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return out


def export_json(records: Iterable[OccurrenceRecord], path: str | Path) -> Path:
    """Write full Pydantic OccurrenceRecord list as JSON."""
    out = Path(path)
    out.parent.mkdir(parents=True, exist_ok=True)
    payload = [rec.model_dump(mode="json") for rec in records]
    out.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return out
