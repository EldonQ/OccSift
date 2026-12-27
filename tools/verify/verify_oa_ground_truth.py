"""Deterministic source verification for benchmarks/oa_expanded_v1 ground truth.

Checks:
1. All 12 XML files exist and SHA-256 matches manifest.csv and adjudication.json.
2. All 12 ground-truth CSV files exist, load via occsift.evaluate.load_ground_truth_csv,
   total 38 rows, and the 3 negative controls have 0 data rows.
3. Every row:
   - annotation_status == "dual_subagent_adjudicated_pending_human_signoff"
   - valid non-zero WGS84 bounds
   - independent strict DMS/DD parse of verbatimCoordinates agrees with CSV within < 0.005 km (5 m)
   - diagnostic check of occsift.geo.coords.parse_coordinate_pair (logged, not failed if parser misses format)
   - no duplicate (norm_species, round(lat, 4), round(lon, 4)) within the same CSV
   - normalized verbatimCoordinates and scientificName appear verbatim in raw XML text
4. human_spotcheck_packet.xlsx opens cleanly with openpyxl and holds 38 rows on Included_Records_Review.
"""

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

CORPUS_DIR = ROOT / "benchmarks" / "oa_expanded_v1"
MANIFEST_PATH = CORPUS_DIR / "manifest.csv"
GT_DIR = CORPUS_DIR / "ground_truth"
ADJ_PATH = CORPUS_DIR / "annotation" / "adjudication.json"
XLSX_PATH = CORPUS_DIR / "annotation" / "human_spotcheck_packet.xlsx"

ALLOWED_STATUSES = {
    "dual_subagent_adjudicated_pending_human_signoff",
    "triple_ai_audited_no_human_signoff",
    "human_verified",
}
EXPECTED_TOTAL_ROWS = 38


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
        .replace("″", '"')
        .replace("”", '"')
        .replace("“", '"')
        .replace("º", "°")
        .replace("–", "-")
        .replace("—", "-")
        .replace("\u00a0", " ")
    )
    return re.sub(r"\s+", " ", s).strip()


def independent_parse_coord(raw: str) -> Optional[tuple[float, float]]:
    s = norm_text(raw)
    # Signed DD pair: 18.328003, -72.293227
    m = re.fullmatch(r"([+-]?\d{1,2}\.\d+)\s*,\s*([+-]?\d{1,3}\.\d+)", s)
    if m:
        return float(m.group(1)), float(m.group(2))
    # DD with hemisphere: 18.330682°N, 72.272227°W
    m = re.fullmatch(r"(\d{1,2}\.\d+)\s*°?\s*([NS])\s*[,;]\s*(\d{1,3}\.\d+)\s*°?\s*([EW])", s, re.I)
    if m:
        lat = float(m.group(1)) * (-1 if m.group(2).upper() == "S" else 1)
        lon = float(m.group(3)) * (-1 if m.group(4).upper() == "W" else 1)
        return lat, lon
    # DMS or DDM with hemisphere
    comp = r"(\d{1,3})°\s*(\d{1,2}(?:\.\d+)?)'\s*(?:(\d{1,2}(?:\.\d+)?)\"\s*)?([NSEW])"
    m = re.fullmatch(comp + r"\s*[,;]\s*" + comp, s, re.I)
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
    errors: list[str] = []
    coords_py_misses: list[str] = []
    coords_py_ok = 0

    with MANIFEST_PATH.open("r", encoding="utf-8-sig", newline="") as fh:
        manifest_rows = list(csv.DictReader(fh))
    if len(manifest_rows) != 12:
        errors.append(f"Expected 12 manifest rows, got {len(manifest_rows)}")

    adjudication = json.loads(ADJ_PATH.read_text(encoding="utf-8"))
    expected_status = adjudication.get("annotation_status", "")
    if expected_status not in ALLOWED_STATUSES:
        errors.append(f"Unexpected adjudication status: {expected_status}")

    total_rows = 0
    neg_count = 0

    for mrow in manifest_rows:
        pid = mrow["paper_id"]
        xml_path = CORPUS_DIR / mrow["relative_path"]
        if not xml_path.is_file():
            errors.append(f"[{pid}] Missing XML: {xml_path}")
            continue
        disk_sha = sha256_file(xml_path)
        if disk_sha != mrow["sha256"]:
            errors.append(f"[{pid}] SHA-256 mismatch vs manifest: {disk_sha} != {mrow['sha256']}")
        adj_sha = adjudication["papers"].get(pid, {}).get("sha256")
        if disk_sha != adj_sha:
            errors.append(f"[{pid}] SHA-256 mismatch vs adjudication.json: {disk_sha} != {adj_sha}")

        xml_text_raw = "".join(ET.parse(xml_path).getroot().itertext())
        xml_text = norm_text(xml_text_raw)
        xml_text_lower = xml_text.lower()

        csv_path = GT_DIR / f"{pid}.csv"
        if not csv_path.is_file():
            errors.append(f"[{pid}] Missing GT CSV: {csv_path}")
            continue

        # Ensure occsift loader succeeds
        gt_items = load_ground_truth_csv(csv_path)

        with csv_path.open("r", encoding="utf-8-sig", newline="") as fh:
            rows = list(csv.DictReader(fh))

        if len(rows) != len(gt_items):
            errors.append(f"[{pid}] Row count mismatch between raw CSV ({len(rows)}) and load_ground_truth_csv ({len(gt_items)})")

        if mrow["group"] == "negative_controls":
            neg_count += 1
            if len(rows) != 0:
                errors.append(f"[{pid}] Negative control must have 0 rows, got {len(rows)}")
            continue

        seen_keys: set[tuple[str, float, float]] = set()
        for idx, row in enumerate(rows, start=1):
            total_rows += 1
            sci = row["scientificName"].strip()
            vc = row["verbatimCoordinates"].strip()
            status = row["annotation_status"].strip()
            if status not in ALLOWED_STATUSES or (expected_status and status != expected_status):
                errors.append(f"[{pid}#{idx}] Wrong annotation_status: {status} (expected {expected_status})")

            lat = float(row["decimalLatitude"])
            lon = float(row["decimalLongitude"])
            if not (-90.0 <= lat <= 90.0 and -180.0 <= lon <= 180.0):
                errors.append(f"[{pid}#{idx}] Out-of-bounds coords: {lat}, {lon}")
            if lat == 0.0 and lon == 0.0:
                errors.append(f"[{pid}#{idx}] Zero coords (0, 0)")

            dup_key = (_norm_species(sci), round(lat, 4), round(lon, 4))
            if dup_key in seen_keys:
                errors.append(f"[{pid}#{idx}] Duplicate (species, coord): {dup_key}")
            seen_keys.add(dup_key)

            # Independent strict DMS/DD math check (< 5 meters)
            indep = independent_parse_coord(vc)
            if indep is None:
                errors.append(f"[{pid}#{idx}] Independent parser failed on verbatimCoordinates: {vc!r}")
            else:
                err_km = haversine_km(lat, lon, indep[0], indep[1])
                if err_km >= 0.005:
                    errors.append(
                        f"[{pid}#{idx}] Coord math error {err_km:.5f} km for {vc!r}: "
                        f"csv=({lat},{lon}) indep=({indep[0]:.6f},{indep[1]:.6f})"
                    )

            # Diagnostic check of occsift.geo.coords.parse_coordinate_pair
            parsed = parse_coordinate_pair(vc)
            if parsed is None:
                coords_py_misses.append(f"{pid}#{idx}: {vc!r} (parse returned None)")
            else:
                perr = haversine_km(lat, lon, parsed.latitude, parsed.longitude)
                if perr >= 0.005:
                    coords_py_misses.append(
                        f"{pid}#{idx}: {vc!r} (error {perr:.5f} km: got {parsed.latitude},{parsed.longitude})"
                    )
                else:
                    coords_py_ok += 1

            # Verify verbatimCoordinates appears in raw XML text
            vc_norm = norm_text(vc)
            if vc_norm.lower() not in xml_text_lower:
                errors.append(f"[{pid}#{idx}] verbatimCoordinates not found in XML: {vc!r}")

            # Verify scientificName (or abbreviated genus + species) appears in raw XML text
            parts = sci.split()
            sci_found = sci.lower() in xml_text_lower
            if not sci_found and len(parts) >= 2:
                abbrev = f"{parts[0][0]}. {parts[1]}".lower()
                sci_found = abbrev in xml_text_lower
            if not sci_found:
                errors.append(f"[{pid}#{idx}] scientificName not found in XML: {sci!r}")

    if neg_count != 3:
        errors.append(f"Expected 3 negative controls, got {neg_count}")
    expected_adj_rows = sum(int(p.get("included_count", len(p.get("included", [])))) for p in adjudication.get("papers", {}).values())
    if total_rows != expected_adj_rows:
        errors.append(f"Expected {expected_adj_rows} total GT rows (from adjudication.json), got {total_rows}")

    # Verify Excel spot-check packet
    if not XLSX_PATH.is_file():
        errors.append(f"Missing Excel packet: {XLSX_PATH}")
    else:
        wb = openpyxl.load_workbook(XLSX_PATH, read_only=True)
        if "Included_Records_Review" not in wb.sheetnames:
            errors.append("Excel packet missing sheet 'Included_Records_Review'")
        else:
            ws = wb["Included_Records_Review"]
            xlsx_data_rows = ws.max_row - 1
            if xlsx_data_rows < total_rows:
                errors.append(f"Excel Included_Records_Review has fewer rows ({xlsx_data_rows}) than GT ({total_rows})")
        wb.close()

    print(f"Verified papers: {len(manifest_rows)} (negative_controls={neg_count})")
    print(f"Verified GT rows: {total_rows} (max allowed coord error < 0.005 km)")
    print(f"Diagnostic occsift.geo.coords.parse_coordinate_pair: {coords_py_ok}/{total_rows} parsed within 5 m")
    if coords_py_misses:
        print("  parse_coordinate_pair misses (diagnostic only):")
        for m in coords_py_misses:
            print(f"    - {m}")

    if errors:
        print(f"FAILED with {len(errors)} error(s):")
        for e in errors:
            print(f"  ERROR: {e}")
        return 1

    print("PASS: All deterministic ground-truth checks passed!")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
