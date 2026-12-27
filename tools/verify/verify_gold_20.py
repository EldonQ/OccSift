"""Deterministic XML verification for benchmarks/oa_corpus_100/gold_20/."""

from __future__ import annotations

import csv
import hashlib
import json
import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Optional

import openpyxl

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

from occsift.evaluate import _norm_species, load_ground_truth_csv  # noqa: E402
from occsift.geo.coords import haversine_km, parse_coordinate_pair  # noqa: E402

CORPUS_DIR = ROOT / "benchmarks" / "oa_corpus_100"
GOLD_DIR = CORPUS_DIR / "gold_20"
MANIFEST_PATH = CORPUS_DIR / "manifest.csv"
ADJ_PATH = GOLD_DIR / "annotation" / "adjudication.json"
GT_DIR = GOLD_DIR / "ground_truth"
XLSX_PATH = GOLD_DIR / "annotation" / "human_spotcheck_packet_20.xlsx"

ALLOWED_STATUSES = {
    "dual_subagent_adjudicated_pending_human_signoff",
    "triple_ai_audited_no_human_signoff",
    "human_verified",
}
EXPECTED_PAPERS = 20
EXPECTED_ROWS = 71


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def norm_text(s: str) -> str:
    s = (
        s.replace("’", "'")
        .replace("‘", "'")
        .replace("′", "'")
        .replace("''", '"')
        .replace("″", '"')
        .replace("”", '"')
        .replace("“", '"')
        .replace("º", "°")
        .replace("–", "-")
        .replace("—", "-")
        .replace("\u00a0", " ")
    )
    return re.sub(r"\s+", " ", s).strip()


def independent_parse(raw: str) -> Optional[tuple[float, float]]:
    s = norm_text(raw)
    # Signed/unsigned DD pair: 28.263, 105.733 or 49.27072, -122.71258
    m = re.fullmatch(r"([+-]?\d{1,2}\.\d+)\s*,\s*([+-]?\d{1,3}\.\d+)", s)
    if m:
        return float(m.group(1)), float(m.group(2))
    # DD with hemisphere: 28.251°N, 105.764°E or 0.659583 N, 77.645 W
    m = re.fullmatch(r"(\d{1,2}\.\d+)\s*°?\s*([NS])\s*[,;]?\s*(\d{1,3}\.\d+)\s*°?\s*([EW])", s, re.I)
    if m:
        lat = float(m.group(1)) * (-1 if m.group(2).upper() == "S" else 1)
        lon = float(m.group(3)) * (-1 if m.group(4).upper() == "W" else 1)
        return lat, lon
    # DMS/DDM with comma or whitespace separator
    comp = r"(\d{1,3})°\s*(\d{1,2}(?:\.\d+)?)'\s*(?:(\d{1,2}(?:\.\d+)?)\"\s*)?([NSEW])"
    m = re.fullmatch(comp + r"\s*[,;]?\s*" + comp, s, re.I)
    if m:
        d1, m1, s1, h1, d2, m2, s2, h2 = m.groups()
        v1 = float(d1) + float(m1) / 60.0 + (float(s1) / 3600.0 if s1 else 0.0)
        v2 = float(d2) + float(m2) / 60.0 + (float(s2) / 3600.0 if s2 else 0.0)
        if h1.upper() in ("S", "W"):
            v1 = -v1
        if h2.upper() in ("S", "W"):
            v2 = -v2
        return v1, v2
    return None


def main() -> int:
    with MANIFEST_PATH.open("r", encoding="utf-8-sig", newline="") as fh:
        manifest_map = {r["paper_id"]: r for r in csv.DictReader(fh)}
    adj = json.loads(ADJ_PATH.read_text(encoding="utf-8"))
    gold_ids = list(adj["papers"].keys())

    errors: list[str] = []
    coords_ok = 0
    coords_misses: list[str] = []
    total_rows = 0
    neg_count = 0

    for pid in gold_ids:
        mrow = manifest_map[pid]
        xml_path = CORPUS_DIR / mrow["relative_path"]
        disk_sha = sha256_file(xml_path)
        if disk_sha != mrow["sha256"] or disk_sha != adj["papers"][pid]["sha256"]:
            errors.append(f"[{pid}] SHA-256 mismatch")

        xml_low = norm_text("".join(ET.parse(xml_path).getroot().itertext())).lower()
        csv_path = GT_DIR / f"{pid}.csv"
        if not csv_path.is_file():
            errors.append(f"[{pid}] Missing CSV")
            continue
        gt_items = load_ground_truth_csv(csv_path)
        with csv_path.open("r", encoding="utf-8-sig", newline="") as fh:
            rows = list(csv.DictReader(fh))
        if len(rows) != len(gt_items):
            errors.append(f"[{pid}] CSV loader mismatch")

        if mrow["stratum"] == "06_negative_controls":
            neg_count += 1
            if rows:
                errors.append(f"[{pid}] Negative control must have 0 rows")
            continue

        seen: set[tuple[str, float, float]] = set()
        for idx, row in enumerate(rows, 1):
            total_rows += 1
            sci = row["scientificName"].strip()
            vc = row["verbatimCoordinates"].strip()
            status = row["annotation_status"].strip()
            expected_status = adj.get("annotation_status", "")
            if status not in ALLOWED_STATUSES or (expected_status and status != expected_status):
                errors.append(f"[{pid}#{idx}] Wrong status: {status} (expected {expected_status})")
            lat, lon = float(row["decimalLatitude"]), float(row["decimalLongitude"])
            if not (-90 <= lat <= 90 and -180 <= lon <= 180) or (lat == 0 and lon == 0):
                errors.append(f"[{pid}#{idx}] Invalid coords ({lat}, {lon})")
            dk = (_norm_species(sci), round(lat, 4), round(lon, 4))
            if dk in seen:
                errors.append(f"[{pid}#{idx}] Duplicate key {dk}")
            seen.add(dk)

            indep = independent_parse(vc)
            if indep is None:
                errors.append(f"[{pid}#{idx}] Independent parser failed: {vc!r}")
            else:
                err_km = haversine_km(lat, lon, indep[0], indep[1])
                if err_km >= 0.005:
                    errors.append(f"[{pid}#{idx}] Coord math error {err_km:.5f} km for {vc!r}")

            parsed = parse_coordinate_pair(vc)
            if parsed is None or haversine_km(lat, lon, parsed.latitude, parsed.longitude) >= 0.005:
                coords_misses.append(f"{pid}#{idx}: {vc!r}")
            else:
                coords_ok += 1

            # Check verbatimCoordinates (or separate numeric lat/lon cells for table records) in XML
            vc_low = norm_text(vc).lower()
            coord_in_xml = vc_low in xml_low or vc_low.replace(" ", "") in xml_low.replace(" ", "")
            if not coord_in_xml and "," in vc_low:
                parts = [p.strip() for p in vc_low.split(",") if p.strip()]
                if len(parts) == 2 and parts[0] in xml_low and parts[1] in xml_low:
                    coord_in_xml = True
            if not coord_in_xml:
                errors.append(f"[{pid}#{idx}] verbatimCoordinates not found in XML: {vc!r}")

            # Check scientificName (or abbreviated genus + species) in XML
            parts = sci.split()
            sci_found = sci.lower() in xml_low or (len(parts) >= 2 and f"{parts[0][0]}. {parts[1]}".lower() in xml_low)
            if not sci_found:
                errors.append(f"[{pid}#{idx}] scientificName not found in XML: {sci!r}")

    if len(gold_ids) != EXPECTED_PAPERS:
        errors.append(f"Expected {EXPECTED_PAPERS} papers, got {len(gold_ids)}")
    if neg_count != 4:
        errors.append(f"Expected 4 negative controls, got {neg_count}")
    expected_adj_rows = sum(int(p.get("included_count", len(p.get("included", [])))) for p in adj.get("papers", {}).values())
    if total_rows != expected_adj_rows:
        errors.append(f"Expected {expected_adj_rows} rows (from adjudication.json), got {total_rows}")

    wb = openpyxl.load_workbook(XLSX_PATH, read_only=True)
    xrows = wb["Included_Records_Review"].max_row - 1
    wb.close()
    if xrows < total_rows:
        errors.append(f"Excel row mismatch: fewer rows ({xrows}) than GT ({total_rows})")

    print(f"Verified gold_20: papers={len(gold_ids)} (neg={neg_count}) rows={total_rows}")
    print(f"Diagnostic occsift.geo.coords.parse_coordinate_pair: {coords_ok}/{total_rows} within 5 m")
    if coords_misses:
        for m in coords_misses:
            print(f"  parse_coordinate_pair miss: {m}")
    if errors:
        print(f"FAIL ({len(errors)} errors):")
        for e in errors:
            print(f"  ERROR: {e}")
        return 1
    print("PASS: All gold_20 deterministic checks passed!")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
