from __future__ import annotations

import argparse
import csv
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

from occsift.evaluation.metrics import evaluate_extractions, load_ground_truth_csv
from occsift.geo.coords import parse_coordinate_pair
from occsift.schemas import OccurrenceRecord


def _decode_unicode_escapes(value: str) -> str:
    return re.sub(r"<U\+([0-9A-Fa-f]{4})>", lambda match: chr(int(match.group(1), 16)), value or "")


def _normalize_arete_coordinates(value: str) -> str:
    decoded = _decode_unicode_escapes(value)
    return re.sub(
        r"(\d{1,2})'(\d{1,2}(?:\.\d+)?)([NSEW])",
        lambda match: f"{match.group(1)}'{match.group(2)}\"{match.group(3)}",
        decoded,
    )


def _expand_species(name: str) -> str:
    cleaned = " ".join(name.strip().split())
    cleaned = re.sub(r"\s+sp\.\s*nov\.?$", "", cleaned, flags=re.IGNORECASE)
    return cleaned.strip("*_` ")


def _occ_record(name: str, locality: str, lat: float | None, lon: float | None, index: int) -> OccurrenceRecord:
    return OccurrenceRecord(
        record_id=f"pred_{index:04d}",
        doc_id="head_to_head",
        source_file="head_to_head",
        scientific_name=name,
        verbatim_locality=locality or None,
        decimal_latitude=lat,
        decimal_longitude=lon,
        grounding_score=0.0,
        qc_flags=["missing_verbatim_quote"],
    )


def read_arete_csv(arete_csv: Path, *, points_only: bool = False) -> tuple[list[OccurrenceRecord], int]:
    """Keep the raw row count even when scoring only georeferenced records."""
    raw_rows = 0
    arete_records = []
    with arete_csv.open("r", encoding="utf-8-sig", newline="") as fh:
        for index, row in enumerate(csv.DictReader(fh), start=1):
            raw_rows += 1
            coordinates = _normalize_arete_coordinates(row.get("Coordinates", ""))
            parsed = parse_coordinate_pair(coordinates)
            name = _expand_species(_decode_unicode_escapes(row.get("Species", "")))
            if points_only and (parsed is None or not name):
                continue
            arete_records.append(
                _occ_record(
                    name,
                    _decode_unicode_escapes(row.get("Location", "")),
                    parsed.latitude if parsed else None,
                    parsed.longitude if parsed else None,
                    index,
                )
            )
    return arete_records, raw_rows


def sum_arete_usage(usage_path: Path) -> tuple[int, int, int, int]:
    if not usage_path.is_file():
        return 0, 0, 0, 0
    calls = prompt_tok = comp_tok = total_tok = 0
    for line in usage_path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        calls += 1
        obj = json.loads(line)
        u = obj.get("usage") or {}
        pt = int(u.get("prompt_tokens", 0) or 0)
        ct = int(u.get("completion_tokens", 0) or 0)
        tt = int(u.get("total_tokens", pt + ct) or (pt + ct))
        prompt_tok += pt
        comp_tok += ct
        total_tok += tt
    return calls, prompt_tok, comp_tok, total_tok


def compare_outputs(
    arete_csv: Path,
    occsift_json: Path,
    ground_truth_csv: Path,
    out_dir: Path,
    distance_threshold_km: float = 50.0,
    locality_mode: str = "normalized",
    points_only: bool = False,
) -> dict[str, dict]:
    if points_only and any(
        item.decimal_latitude is None or item.decimal_longitude is None
        for item in load_ground_truth_csv(ground_truth_csv)
    ):
        raise ValueError("Point comparison requires a coordinate pair on every reference row.")
    arete_records, _ = read_arete_csv(arete_csv, points_only=points_only)
    occsift_records = [OccurrenceRecord.model_validate(item) for item in json.loads(occsift_json.read_text(encoding="utf-8"))]
    out_dir.mkdir(parents=True, exist_ok=True)
    reports = {}
    for name, records in (("arete", arete_records), ("occsift", occsift_records)):
        if points_only and name == "occsift":
            records = [r for r in records if r.decimal_latitude is not None and r.decimal_longitude is not None]
        report = evaluate_extractions(
            records,
            ground_truth_csv,
            distance_threshold_km=distance_threshold_km,
            deduplicate_predictions=True,
            locality_mode=locality_mode,
        )
        reports[name] = report.model_dump(mode="json")
        if points_only:
            reports[name]["points_only"] = True
            reports[name]["distance_threshold_km"] = distance_threshold_km
    (out_dir / "comparison.json").write_text(json.dumps(reports, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    lines = [
        f"# arete vs OccSift (points only, {distance_threshold_km:g} km)" if points_only else "# arete vs OccSift",
        "",
        "| System | Precision | Recall | F1 | Predicted | Ground truth |",
        "|---|---:|---:|---:|---:|---:|",
    ]
    for name, report in reports.items():
        lines.append(f"| {name} | {report['precision']:.4f} | {report['recall']:.4f} | {report['f1']:.4f} | {report['n_predicted']} | {report['n_ground_truth']} |")
    lines.extend([
        "",
        "Grounding is not directly comparable: arete 0.2 does not return verbatim quotations, while OccSift does.",
    ])
    (out_dir / "comparison.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return reports


def main() -> None:
    parser = argparse.ArgumentParser(description="Compare arete and OccSift outputs on the same ground truth.")
    parser.add_argument("--arete-csv", type=Path, required=True)
    parser.add_argument("--occsift-json", type=Path, required=True)
    parser.add_argument("--ground-truth-csv", type=Path, required=True)
    parser.add_argument("--out-dir", type=Path, required=True)
    parser.add_argument("--distance-threshold-km", type=float, default=50.0)
    parser.add_argument("--locality-mode", choices=["strict", "normalized"], default="normalized")
    parser.add_argument("--points-only", action="store_true", help="Compare predictions with coordinate pairs on a fully georeferenced reference set.")
    args = parser.parse_args()

    compare_outputs(
        args.arete_csv,
        args.occsift_json,
        args.ground_truth_csv,
        args.out_dir,
        distance_threshold_km=args.distance_threshold_km,
        locality_mode=args.locality_mode,
        points_only=args.points_only,
    )
    print((args.out_dir / "comparison.md").read_text(encoding="utf-8"))


if __name__ == "__main__":
    main()
