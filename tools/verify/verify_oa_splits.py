"""Deterministic XML verification for oa_corpus_100 splits (gold_20, final_test_20, final_blind_20, final_blind_20_b)."""

from __future__ import annotations

import argparse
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
MANIFEST_PATH = CORPUS_DIR / "manifest.csv"

ALLOWED_STATUSES = {
    "dual_subagent_adjudicated_pending_human_signoff",
    "triple_ai_audited_no_human_signoff",
    "human_verified",
}

SPLIT_CONFIGS: dict[str, dict[str, object]] = {
    "gold_20": {
        "xlsx": "human_spotcheck_packet_20.xlsx",
        "expected_papers": 20,
        "expected_neg": 4,
    },
    "final_test_20": {
        "xlsx": "human_spotcheck_packet_final_20.xlsx",
        "expected_papers": 20,
        "expected_neg": 4,
    },
    "final_blind_20": {
        "xlsx": "human_spotcheck_packet_blind_20.xlsx",
        "expected_papers": 20,
        "expected_neg": 4,
    },
    "final_blind_20_b": {
        "xlsx": "human_spotcheck_packet_blind_20_b.xlsx",
        "expected_papers": 20,
        "expected_neg": 3,
    },
}


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def norm_text(s: str) -> str:
    s = (
        s.replace("’", "'").replace("‘", "'").replace("′", "'").replace("''", '"')
        .replace("″", '"').replace("”", '"').replace("“", '"').replace("º", "°")
        .replace("–", "-").replace("—", "-").replace("−", "-").replace("\u00a0", " ")
    )
    return re.sub(r"\s+", " ", s).strip()


def independent_parse(raw: str) -> Optional[tuple[float, float]]:
    s = norm_text(raw)
    m = re.fullmatch(r"([+-]?\d{1,2}\.\d+)\s*[,;]\s*([+-]?\d{1,3}\.\d+)", s)
    if m:
        return float(m.group(1)), float(m.group(2))
    m = re.fullmatch(r"(\d{1,2}(?:\.\d+)?)\s*°?\s*([NS])\s*[,;]?\s*(\d{1,3}(?:\.\d+)?)\s*°?\s*([EW])", s, re.I)
    if m:
        lat = float(m.group(1)) * (-1 if m.group(2).upper() == "S" else 1)
        lon = float(m.group(3)) * (-1 if m.group(4).upper() == "W" else 1)
        return lat, lon
    comp = r"(\d{1,3})°\s*(\d{1,2}(?:\.\d+)?)'\s*(?:(\d{1,2}(?:\.\d+)?)\"\s*)?([NSEW])"
    m = re.fullmatch(comp + r"\s*[,;/]?\s*" + comp, s, re.I)
    if m:
        d1, m1, s1, h1, d2, m2, s2, h2 = m.groups()
        v1 = float(d1) + float(m1) / 60.0 + (float(s1) / 3600.0 if s1 else 0.0)
        v2 = float(d2) + float(m2) / 60.0 + (float(s2) / 3600.0 if s2 else 0.0)
        if h1.upper() in ("S", "W"):
            v1 = -v1
        if h2.upper() in ("S", "W"):
            v2 = -v2
        if h1.upper() in ("E", "W") and h2.upper() in ("N", "S"):
            return v2, v1
        return v1, v2
    return None


def verify_split(split_name: str, manifest_map: dict[str, dict[str, str]]) -> int:
    cfg = SPLIT_CONFIGS[split_name]
    split_dir = CORPUS_DIR / split_name
    adj_path = split_dir / "annotation" / "adjudication.json"
    gt_dir = split_dir / "ground_truth"
    xlsx_path = split_dir / "annotation" / str(cfg["xlsx"])

    adj = json.loads(adj_path.read_text(encoding="utf-8"))
    paper_ids = list(adj["papers"].keys())

    errors: list[str] = []
    coords_ok = 0
    coords_misses: list[str] = []
    total_rows = 0
    neg_count = 0

    for pid in paper_ids:
        mrow = manifest_map[pid]
        xml_path = CORPUS_DIR / mrow["relative_path"]
        disk_sha = sha256_file(xml_path)
        if disk_sha != mrow["sha256"] or disk_sha != adj["papers"][pid]["sha256"]:
            errors.append(f"[{pid}] SHA-256 mismatch")

        xml_low = norm_text("".join(ET.parse(xml_path).getroot().itertext())).lower()
        csv_path = gt_dir / f"{pid}.csv"
        if not csv_path.is_file():
            errors.append(f"[{pid}] Missing CSV")
            continue

        gt_items = load_ground_truth_csv(csv_path)
        with csv_path.open("r", encoding="utf-8-sig", newline="") as fh:
            rows = list(csv.DictReader(fh))
        if len(rows) != len(gt_items):
            errors.append(f"[{pid}] CSV row count mismatch: raw={len(rows)} loader={len(gt_items)}")

        if mrow["stratum"] == "06_negative_controls":
            neg_count += 1
            if rows:
                errors.append(f"[{pid}] Negative control has {len(rows)} rows")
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
            lat = float(row["decimalLatitude"])
            lon = float(row["decimalLongitude"])
            if not (-90.0 <= lat <= 90.0 and -180.0 <= lon <= 180.0) or (lat == 0.0 and lon == 0.0):
                errors.append(f"[{pid}#{idx}] Invalid WGS84: {lat}, {lon}")
            key = (_norm_species(sci), round(lat, 4), round(lon, 4))
            if key in seen:
                errors.append(f"[{pid}#{idx}] Duplicate: {key}")
            seen.add(key)

            indep = independent_parse(vc)
            if indep is not None:
                d = haversine_km(indep[0], indep[1], lat, lon)
                if d >= 0.005:
                    errors.append(f"[{pid}#{idx}] Coord math mismatch {d:.4f} km for {vc!r}")

            parsed = parse_coordinate_pair(vc)
            if parsed and haversine_km(parsed.latitude, parsed.longitude, lat, lon) < 0.005:
                coords_ok += 1
            else:
                coords_misses.append(f"{pid}#{idx}: {vc!r} (parsed={parsed})")

            vc_low = norm_text(vc).lower()
            coord_in_xml = vc_low in xml_low
            if not coord_in_xml:
                parts = [p.strip() for p in re.split(r"[,;]", vc_low) if p.strip()]
                if len(parts) == 2 and parts[0] in xml_low and parts[1] in xml_low:
                    coord_in_xml = True
            if not coord_in_xml:
                errors.append(f"[{pid}#{idx}] verbatimCoordinates not found in XML: {vc!r}")

            parts = sci.split()
            xml_nosub = re.sub(r"\(\s*[A-Za-z]+\s*\)\s*", "", xml_low)
            xml_nosub = re.sub(r"\s+", " ", xml_nosub)
            sci_found = (
                sci.lower() in xml_low
                or sci.lower() in xml_nosub
                or (len(parts) >= 2 and f"{parts[0][0]}. {parts[1]}".lower() in xml_low)
            )
            if not sci_found:
                errors.append(f"[{pid}#{idx}] scientificName not found in XML: {sci!r}")

    expected_papers = int(cfg["expected_papers"])
    expected_neg = int(cfg["expected_neg"])
    if len(paper_ids) != expected_papers:
        errors.append(f"Expected {expected_papers} papers, got {len(paper_ids)}")
    if neg_count != expected_neg:
        errors.append(f"Expected {expected_neg} negative controls, got {neg_count}")
    expected_adj_rows = sum(int(p["included_count"]) for p in adj["papers"].values())
    if total_rows != expected_adj_rows:
        errors.append(f"Expected {expected_adj_rows} rows (from adjudication.json), got {total_rows}")

    wb = openpyxl.load_workbook(xlsx_path, read_only=True)
    ws = wb["Included_Records_Review"]
    xlsx_rows = ws.max_row - 1
    wb.close()
    if xlsx_rows < total_rows:
        errors.append(f"Excel row mismatch: fewer rows ({xlsx_rows}) than GT ({total_rows})")

    print(f"Verified {split_name}: papers={len(paper_ids)} (neg={neg_count}) rows={total_rows}")
    print(f"Diagnostic occsift.geo.coords.parse_coordinate_pair: {coords_ok}/{total_rows} within 5 m")
    for miss in coords_misses:
        print(f"  parse_coordinate_pair miss: {miss}")
    if errors:
        print(f"FAIL ({len(errors)} errors):")
        for err in errors:
            print("  -", err)
        return 1
    print(f"PASS: All {split_name} deterministic checks passed!")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--split",
        choices=["all", *SPLIT_CONFIGS.keys()],
        default="all",
        help="Split to verify (default: all).",
    )
    args = parser.parse_args()

    with MANIFEST_PATH.open("r", encoding="utf-8-sig", newline="") as fh:
        manifest_map = {r["paper_id"]: r for r in csv.DictReader(fh)}

    splits = list(SPLIT_CONFIGS.keys()) if args.split == "all" else [args.split]
    rc = 0
    for split_name in splits:
        rc |= verify_split(split_name, manifest_map)
    return rc


if __name__ == "__main__":
    raise SystemExit(main())
