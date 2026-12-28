"""Evaluate occurrence extraction, coordinate error, grounding and range estimates."""

from __future__ import annotations

import csv
import difflib
import json
import math
import re
import statistics
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from scipy.spatial import ConvexHull

from occsift.geo.coords import haversine_km
from occsift.schemas import EvaluationReport, OccurrenceRecord
from occsift.postprocess.taxonomy import normalize_scientific_name


@dataclass
class GroundTruthItem:
    """Single annotated ground truth occurrence record."""

    scientific_name: str
    verbatim_locality: Optional[str] = None
    decimal_latitude: Optional[float] = None
    decimal_longitude: Optional[float] = None


def _norm_species(name: str) -> str:
    cleaned = normalize_scientific_name(name).lower()
    # Ignore optional subgenus parentheticals under ICZN/ICN binomial matching
    cleaned = re.sub(r"\s*\([a-z][a-z-]*\)\s*", " ", cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    cleaned = re.sub(r"([a-z])(spp?\.)$", r"\1 \2", cleaned)
    cleaned = re.sub(r"\bvar\.\s*", "var. ", cleaned)
    return cleaned.replace("-", "")


def _norm_locality(value: str) -> str:
    cleaned = re.sub(r"\([^)]*\)", " ", value.lower())
    cleaned = re.sub(r"[^\w\u4e00-\u9fff]+", " ", cleaned)
    for term in (
        "国家级", "自然保护区", "省", "市", "县", "区", "乡", "镇", "村",
        "national nature reserve", "nature reserve", "province", "county", "city", "district",
    ):
        cleaned = cleaned.replace(term, " ")
    return re.sub(r"\s+", " ", cleaned).strip()


def _locality_similarity(left: str, right: str, mode: str = "strict") -> float:
    left_norm = " ".join(left.lower().split())
    right_norm = " ".join(right.lower().split())
    strict = difflib.SequenceMatcher(None, left_norm, right_norm).ratio()
    raw_left_tokens = re.findall(r"\w+", left_norm, flags=re.UNICODE)
    raw_right_tokens = re.findall(r"\w+", right_norm, flags=re.UNICODE)
    has_cjk = re.search(r"[\u4e00-\u9fff]", left + right) is not None
    raw_left_set = set(raw_left_tokens)
    raw_right_set = set(raw_right_tokens)
    if not has_cjk and min(len(raw_left_set), len(raw_right_set)) <= 3 and (
        raw_left_set < raw_right_set or raw_right_set < raw_left_set
    ):
        return 0.0
    if len(left_norm) >= 3 and len(right_norm) >= 3 and (left_norm in right_norm or right_norm in left_norm):
        strict = max(strict, 0.85)
    if mode != "normalized":
        return strict
    left_core = _norm_locality(left)
    right_core = _norm_locality(right)
    if not left_core or not right_core:
        return strict
    if left_core == right_core:
        return 1.0
    compact_left = left_core.replace(" ", "")
    compact_right = right_core.replace(" ", "")
    left_tokens = left_core.split()
    right_tokens = right_core.split()
    if not has_cjk and min(len(left_tokens), len(right_tokens)) == 1 and max(len(left_tokens), len(right_tokens)) > 1:
        return 0.0
    if not has_cjk and abs(len(left_tokens) - len(right_tokens)) > 1:
        return min(strict, 0.64)
    if (
        min(len(compact_left), len(compact_right)) >= 2
        and (compact_left in compact_right or compact_right in compact_left)
        and abs(len(left_tokens) - len(right_tokens)) <= 1
    ):
        return max(strict, 0.9)
    return strict


def _deduplicate_records(records: list[OccurrenceRecord], locality_mode: str = "strict") -> list[OccurrenceRecord]:
    unique: list[OccurrenceRecord] = []
    seen: set[tuple[str, str, float | None, float | None]] = set()
    for record in records:
        lat = record.decimal_latitude
        lon = record.decimal_longitude
        if lat is not None and lon is not None:
            locality = ""
            lat_key = round(lat, 4)
            lon_key = round(lon, 4)
        else:
            locality = (record.verbatim_locality or "").strip().lower()
            if locality_mode == "normalized":
                locality = _norm_locality(locality)
            lat_key = None
            lon_key = None
        key = (
            _norm_species(record.scientific_name),
            locality,
            lat_key,
            lon_key,
        )
        if key not in seen:
            seen.add(key)
            unique.append(record)
    return unique


def _safe_float(val: object) -> Optional[float]:
    if val is None:
        return None
    s = str(val).strip()
    if not s:
        return None
    try:
        return float(s)
    except ValueError:
        return None


def load_ground_truth_csv(path: str | Path) -> list[GroundTruthItem]:
    """Load ground truth records from CSV (supports DwC or snake_case headers)."""
    file_path = Path(path)
    items: list[GroundTruthItem] = []
    with file_path.open("r", encoding="utf-8-sig", newline="") as fh:
        reader = csv.DictReader(fh)
        # Header-only CSVs are valid negative controls. Unrecognized inputs
        # (in particular JSON prediction files) must never score as negatives.
        if not {"scientificName", "scientific_name", "species"}.intersection(reader.fieldnames or ()):
            raise ValueError(
                f"{file_path}: expected a ground-truth CSV with a scientificName, scientific_name or species column"
            )
        for row in reader:
            sci = (
                row.get("scientificName")
                or row.get("scientific_name")
                or row.get("species")
                or ""
            ).strip()
            if not sci:
                continue
            loc = (
                row.get("verbatimLocality")
                or row.get("verbatim_locality")
                or row.get("locality")
                or ""
            ).strip() or None
            lat = _safe_float(row.get("decimalLatitude") or row.get("decimal_latitude") or row.get("lat"))
            lon = _safe_float(row.get("decimalLongitude") or row.get("decimal_longitude") or row.get("lon"))
            items.append(
                GroundTruthItem(
                    scientific_name=sci,
                    verbatim_locality=loc,
                    decimal_latitude=lat,
                    decimal_longitude=lon,
                )
            )
    return items


def load_predicted_records(path: str | Path) -> list[OccurrenceRecord]:
    """Load predicted OccurrenceRecords from occsift JSON or Darwin Core CSV."""
    file_path = Path(path)
    if file_path.suffix.lower() == ".json":
        data = json.loads(file_path.read_text(encoding="utf-8"))
        return [OccurrenceRecord.model_validate(item) for item in data]

    records: list[OccurrenceRecord] = []
    with file_path.open("r", encoding="utf-8-sig", newline="") as fh:
        reader = csv.DictReader(fh)
        for idx, row in enumerate(reader, start=1):
            flags = [f for f in (row.get("qcFlags") or "").split(";") if f]
            score = _safe_float(row.get("groundingScore")) or 0.0
            status = (row.get("qcStatus") or "pass").strip()
            if status not in {"pass", "warning", "fail"}:
                status = "pass"
            records.append(
                OccurrenceRecord(
                    record_id=row.get("occurrenceID") or f"csv_{idx}",
                    doc_id="csv_import",
                    source_file=row.get("bibliographicCitation") or str(file_path),
                    scientific_name=row.get("scientificName") or "",
                    verbatim_locality=row.get("verbatimLocality") or None,
                    decimal_latitude=_safe_float(row.get("decimalLatitude")),
                    decimal_longitude=_safe_float(row.get("decimalLongitude")),
                    grounding_score=score,
                    qc_status=status,  # type: ignore[arg-type]
                    qc_flags=flags,
                )
            )
    return records


def compute_convex_hull_eoo_km2(coords: list[tuple[float, float]]) -> Optional[float]:
    """Approximate per-species IUCN Extent of Occurrence (EOO) in km^2."""
    unique_pts = list({(round(lat, 5), round(lon, 5)) for lat, lon in coords})
    if len(unique_pts) < 3:
        return None
    reference_lon = unique_pts[0][1]
    unwrapped = [
        (lat, reference_lon + ((lon - reference_lon + 180.0) % 360.0 - 180.0))
        for lat, lon in unique_pts
    ]
    mean_lat = sum(point[0] for point in unwrapped) / len(unwrapped)
    cos_lat = max(0.1, math.cos(math.radians(mean_lat)))
    km_per_deg_lat = 111.32
    km_per_deg_lon = 111.32 * cos_lat
    projected = [(lon * km_per_deg_lon, lat * km_per_deg_lat) for lat, lon in unwrapped]
    try:
        hull = ConvexHull(projected)
        # In 2D scipy.spatial.ConvexHull, `volume` is polygon area
        return round(float(hull.volume), 3)
    except Exception:
        return None


def evaluate_extractions(
    predicted: list[OccurrenceRecord],
    ground_truth_path: str | Path,
    distance_threshold_km: float = 50.0,
    deduplicate_predictions: bool = False,
    locality_mode: str = "strict",
    allowed_pages: Optional[set[int]] = None,
) -> EvaluationReport:
    """Evaluate predicted occurrences against a ground-truth CSV benchmark."""
    truth = load_ground_truth_csv(ground_truth_path)
    raw_predicted_count = len(predicted)
    if allowed_pages:
        predicted = [
            record
            for record in predicted
            if any(page in allowed_pages for page in range(record.page_start, record.page_end + 1))
        ]
    scope_filtered_predictions = raw_predicted_count - len(predicted)
    if deduplicate_predictions:
        predicted = _deduplicate_records(predicted, locality_mode)
    used_truth: set[int] = set()
    matched_errors_km: list[float] = []
    tp = 0

    per_sp_pred: dict[str, int] = defaultdict(int)
    per_sp_truth: dict[str, int] = defaultdict(int)
    per_sp_tp: dict[str, int] = defaultdict(int)

    for gt in truth:
        per_sp_truth[_norm_species(gt.scientific_name)] += 1

    for pred in predicted:
        sp = _norm_species(pred.scientific_name)
        per_sp_pred[sp] += 1

        best_idx: Optional[int] = None
        best_dist_km: Optional[float] = None
        best_coord_idx: Optional[int] = None
        best_coord_dist = float("inf")
        best_locality_idx: Optional[int] = None
        best_locality_sim = 0.0

        for idx, gt in enumerate(truth):
            if idx in used_truth:
                continue
            if _norm_species(gt.scientific_name) != sp:
                continue
            if (
                pred.decimal_latitude is not None
                and pred.decimal_longitude is not None
                and gt.decimal_latitude is not None
                and gt.decimal_longitude is not None
            ):
                dist = haversine_km(
                    pred.decimal_latitude,
                    pred.decimal_longitude,
                    gt.decimal_latitude,
                    gt.decimal_longitude,
                )
                if dist <= distance_threshold_km and dist < best_coord_dist:
                    best_coord_dist = dist
                    best_coord_idx = idx
            elif pred.verbatim_locality and gt.verbatim_locality:
                sim = _locality_similarity(pred.verbatim_locality, gt.verbatim_locality, locality_mode)
                if sim >= 0.65 and sim > best_locality_sim:
                    best_locality_sim = sim
                    best_locality_idx = idx

        if best_coord_idx is not None:
            best_idx = best_coord_idx
            best_dist_km = best_coord_dist
        elif best_locality_idx is not None:
            best_idx = best_locality_idx

        if best_idx is not None:
            used_truth.add(best_idx)
            tp += 1
            per_sp_tp[sp] += 1
            if best_dist_km is not None:
                matched_errors_km.append(best_dist_km)

    n_pred = len(predicted)
    n_truth = len(truth)
    fp = n_pred - tp
    fn = n_truth - tp
    precision = round(tp / n_pred, 4) if n_pred else 0.0
    recall = round(tp / n_truth, 4) if n_truth else 0.0
    f1 = (
        round(2 * precision * recall / (precision + recall), 4)
        if (precision + recall) > 0
        else 0.0
    )

    grounded = sum(1 for r in predicted if "ungrounded_quote" not in r.qc_flags and "missing_verbatim_quote" not in r.qc_flags)
    grounding_rate = round(grounded / n_pred, 4) if n_pred else 0.0
    relation_audited = [r for r in predicted if r.relation_grounding_score is not None]
    relation_grounding_rate = round(
        sum(1 for r in relation_audited if r.relation_grounding_score == 1.0) / len(relation_audited),
        4,
    ) if relation_audited else 0.0

    pred_coords_by_species: dict[str, list[tuple[float, float]]] = defaultdict(list)
    truth_coords_by_species: dict[str, list[tuple[float, float]]] = defaultdict(list)
    for record in predicted:
        if record.decimal_latitude is not None and record.decimal_longitude is not None:
            pred_coords_by_species[_norm_species(record.scientific_name)].append(
                (record.decimal_latitude, record.decimal_longitude)
            )
    for item in truth:
        if item.decimal_latitude is not None and item.decimal_longitude is not None:
            truth_coords_by_species[_norm_species(item.scientific_name)].append(
                (item.decimal_latitude, item.decimal_longitude)
            )
    eoo_ratios_by_species: dict[str, float] = {}
    truth_eoo_by_species = {
        species: compute_convex_hull_eoo_km2(coords)
        for species, coords in truth_coords_by_species.items()
    }
    pred_eoo_by_species = {
        species: compute_convex_hull_eoo_km2(coords)
        for species, coords in pred_coords_by_species.items()
    }
    pred_eoos = [value for value in pred_eoo_by_species.values() if value is not None]
    truth_eoos = [value for value in truth_eoo_by_species.values() if value is not None]
    for species in sorted(set(pred_eoo_by_species) & set(truth_eoo_by_species)):
        pred_eoo = pred_eoo_by_species[species]
        truth_eoo = truth_eoo_by_species[species]
        if pred_eoo is not None and truth_eoo is not None and truth_eoo > 0:
            eoo_ratios_by_species[species] = round(pred_eoo / truth_eoo, 4)
    eligible_eoo_species = sum(1 for value in truth_eoo_by_species.values() if value is not None and value > 0)
    eoo_pred = round(statistics.median(pred_eoos), 3) if pred_eoos else None
    eoo_truth = round(statistics.median(truth_eoos), 3) if truth_eoos else None
    eoo_ratio = (
        round(statistics.median(list(eoo_ratios_by_species.values())), 4)
        if eoo_ratios_by_species
        else None
    )

    all_species = sorted(set(per_sp_pred.keys()) | set(per_sp_truth.keys()))
    per_species: dict[str, dict[str, float | int | None]] = {}
    for sp in all_species:
        sp_p = per_sp_pred[sp]
        sp_t = per_sp_truth[sp]
        sp_tp = per_sp_tp[sp]
        p_val = round(sp_tp / sp_p, 4) if sp_p else 0.0
        r_val = round(sp_tp / sp_t, 4) if sp_t else 0.0
        f_val = round(2 * p_val * r_val / (p_val + r_val), 4) if (p_val + r_val) > 0 else 0.0
        per_species[sp] = {
            "predicted": sp_p,
            "ground_truth": sp_t,
            "tp": sp_tp,
            "precision": p_val,
            "recall": r_val,
            "f1": f_val,
        }

    return EvaluationReport(
        n_predicted=n_pred,
        n_ground_truth=n_truth,
        scope_filtered_predictions=scope_filtered_predictions,
        true_positives=tp,
        false_positives=fp,
        false_negatives=fn,
        precision=precision,
        recall=recall,
        f1=f1,
        median_geo_error_km=round(statistics.median(matched_errors_km), 3)
        if matched_errors_km
        else None,
        mean_geo_error_km=round(statistics.mean(matched_errors_km), 3)
        if matched_errors_km
        else None,
        grounding_rate=grounding_rate,
        relation_grounding_rate=relation_grounding_rate,
        relation_audited_records=len(relation_audited),
        relation_supported_records=sum(1 for record in relation_audited if record.relation_grounding_score == 1.0),
        eoo_pred_km2=eoo_pred,
        eoo_truth_km2=eoo_truth,
        eoo_ratio=eoo_ratio,
        eoo_reference_species=len(truth_coords_by_species),
        eoo_predicted_species=len(pred_coords_by_species),
        eoo_eligible_species=eligible_eoo_species,
        eoo_ratio_species=len(eoo_ratios_by_species),
        eoo_missing_species=eligible_eoo_species - len(eoo_ratios_by_species),
        eoo_ratios_by_species=eoo_ratios_by_species,
        per_species=per_species,
    )


def format_evaluation_markdown(report: EvaluationReport) -> str:
    """Format an EvaluationReport as a concise Markdown summary."""
    lines = [
        "# occsift Evaluation Report",
        "",
        "## Overall Metrics",
        f"- **Predicted Records**: {report.n_predicted}",
        f"- **Scope-filtered Predictions**: {report.scope_filtered_predictions}",
        f"- **Ground Truth Records**: {report.n_ground_truth}",
        f"- **True Positives / FP / FN**: {report.true_positives} / {report.false_positives} / {report.false_negatives}",
        f"- **Precision**: {report.precision:.4f}",
        f"- **Recall**: {report.recall:.4f}",
        f"- **F1 Score**: {report.f1:.4f}",
        f"- **Grounding Rate**: {report.grounding_rate:.4f}",
        f"- **Relation Grounding Rate**: {report.relation_grounding_rate:.4f} ({report.relation_supported_records}/{report.relation_audited_records} audited)",
        f"- **Median Spatial Error (km)**: {report.median_geo_error_km if report.median_geo_error_km is not None else 'N/A'}",
        f"- **Mean Spatial Error (km)**: {report.mean_geo_error_km if report.mean_geo_error_km is not None else 'N/A'}",
        f"- **Median per-species EOO Predicted / Truth (km^2)**: {report.eoo_pred_km2} / {report.eoo_truth_km2} (median ratio={report.eoo_ratio})",
        f"- **EOO species coverage**: {report.eoo_ratio_species}/{report.eoo_eligible_species} eligible reference species with a defined predicted EOO ({report.eoo_missing_species} missing)",
        "",
        "## Per-Species Breakdown",
        "| Species | Pred | Truth | TP | Precision | Recall | F1 |",
        "| :--- | :---: | :---: | :---: | :---: | :---: | :---: |",
    ]
    for sp, stats in report.per_species.items():
        lines.append(
            f"| {sp} | {stats['predicted']} | {stats['ground_truth']} | {stats['tp']} | "
            f"{stats['precision']:.4f} | {stats['recall']:.4f} | {stats['f1']:.4f} |"
        )
    return "\n".join(lines)
