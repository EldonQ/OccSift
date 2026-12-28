"""Unified deterministic verifier for all OccSift benchmark datasets.

Checks SHA-256 checksums, ground-truth CSV schemas, coordinate bounds, duplicate rows,
independent DMS/DD coordinate parsing (< 5 m tolerance), raw XML verbatim presence,
adjudication status consistency, and spot-check Excel packet integrity.

Usage:
    python scripts/verify_benchmarks.py                    # verify all datasets & splits
    python scripts/verify_benchmarks.py --target oa_splits --split blind_b_20
"""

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
import pymupdf

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from occsift.evaluation.metrics import _norm_species, load_ground_truth_csv  # noqa: E402
from occsift.geo.coords import haversine_km, parse_coordinate_pair  # noqa: E402

DATASETS_DIR = ROOT / "benchmarks" / "datasets"

ALLOWED_STATUSES = {
    "dual_subagent_adjudicated_pending_human_signoff",
    "triple_ai_audited_no_human_signoff",
    "human_verified",
}

OA_SPLIT_CONFIGS: dict[str, dict[str, int]] = {
    "val_20": {"expected_papers": 20, "expected_neg": 4},
    "test_20": {"expected_papers": 20, "expected_neg": 4},
    "blind_a_20": {"expected_papers": 20, "expected_neg": 4},
    "blind_b_20": {"expected_papers": 20, "expected_neg": 3},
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


def _verify_xml_subset(
    label: str,
    corpus_dir: Path,
    manifest_map: dict[str, dict[str, str]],
    paper_ids: list[str],
    gt_dir: Path,
    adj_path: Path,
    xlsx_path: Path,
    expected_papers: int,
    expected_neg: int,
    neg_field: str,
    neg_value: str,
) -> int:
    adj = json.loads(adj_path.read_text(encoding="utf-8"))
    expected_status = adj.get("annotation_status", "")

    errors: list[str] = []
    if expected_status not in ALLOWED_STATUSES:
        errors.append(f"Unexpected adjudication status: {expected_status}")

    coords_ok = 0
    coords_misses: list[str] = []
    total_rows = 0
    neg_count = 0

    for pid in paper_ids:
        mrow = manifest_map[pid]
        xml_path = corpus_dir / mrow["relative_path"]
        if not xml_path.is_file():
            errors.append(f"[{pid}] Missing XML: {xml_path}")
            continue
        disk_sha = sha256_file(xml_path)
        if disk_sha != mrow["sha256"] or disk_sha != adj["papers"].get(pid, {}).get("sha256"):
            errors.append(f"[{pid}] SHA-256 mismatch")

        xml_low = norm_text("".join(ET.parse(xml_path).getroot().itertext())).lower()
        csv_path = gt_dir / f"{pid}.csv"
        if not csv_path.is_file():
            errors.append(f"[{pid}] Missing CSV: {csv_path}")
            continue

        gt_items = load_ground_truth_csv(csv_path)
        with csv_path.open("r", encoding="utf-8-sig", newline="") as fh:
            rows = list(csv.DictReader(fh))
        if len(rows) != len(gt_items):
            errors.append(f"[{pid}] CSV row count mismatch: raw={len(rows)} loader={len(gt_items)}")

        if mrow.get(neg_field) == neg_value:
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
            xml_nosub = re.sub(r"\s+", " ", re.sub(r"\(\s*[A-Za-z]+\s*\)\s*", "", xml_low))
            sci_found = (
                sci.lower() in xml_low
                or sci.lower() in xml_nosub
                or (len(parts) >= 2 and f"{parts[0][0]}. {parts[1]}".lower() in xml_low)
            )
            if not sci_found:
                errors.append(f"[{pid}#{idx}] scientificName not found in XML: {sci!r}")

    if len(paper_ids) != expected_papers:
        errors.append(f"Expected {expected_papers} papers, got {len(paper_ids)}")
    if neg_count != expected_neg:
        errors.append(f"Expected {expected_neg} negative controls, got {neg_count}")
    expected_adj_rows = sum(int(p.get("included_count", len(p.get("included", [])))) for p in adj["papers"].values())
    if total_rows != expected_adj_rows:
        errors.append(f"Expected {expected_adj_rows} rows (from adjudication.json), got {total_rows}")

    wb = openpyxl.load_workbook(xlsx_path, read_only=True)
    xlsx_rows = wb["Included_Records_Review"].max_row - 1
    wb.close()
    if xlsx_rows < total_rows:
        errors.append(f"Excel row mismatch: fewer rows ({xlsx_rows}) than GT ({total_rows})")

    print(f"[{label}] papers={len(paper_ids)} (neg={neg_count}) rows={total_rows} parse_coordinate_pair={coords_ok}/{total_rows}")
    for miss in coords_misses:
        print(f"  parse_coordinate_pair miss: {miss}")
    if errors:
        print(f"  FAIL ({len(errors)} errors):")
        for err in errors:
            print("    -", err)
        return 1
    print("  PASS")
    return 0


def verify_oa_expanded() -> int:
    corpus_dir = DATASETS_DIR / "oa_expanded"
    with (corpus_dir / "manifest.csv").open("r", encoding="utf-8-sig", newline="") as fh:
        rows = list(csv.DictReader(fh))
    manifest_map = {r["paper_id"]: r for r in rows}
    return _verify_xml_subset(
        label="oa_expanded",
        corpus_dir=corpus_dir,
        manifest_map=manifest_map,
        paper_ids=list(manifest_map.keys()),
        gt_dir=corpus_dir / "ground_truth",
        adj_path=corpus_dir / "adjudication.json",
        xlsx_path=corpus_dir / "spotcheck_packet.xlsx",
        expected_papers=12,
        expected_neg=3,
        neg_field="group",
        neg_value="negative_controls",
    )


def verify_oa_splits(selected_split: str) -> int:
    corpus_dir = DATASETS_DIR / "oa_corpus_100"
    with (corpus_dir / "manifest.csv").open("r", encoding="utf-8-sig", newline="") as fh:
        manifest_map = {r["paper_id"]: r for r in csv.DictReader(fh)}
    splits = list(OA_SPLIT_CONFIGS.keys()) if selected_split == "all" else [selected_split]
    rc = 0
    for split_name in splits:
        cfg = OA_SPLIT_CONFIGS[split_name]
        split_dir = corpus_dir / "splits" / split_name
        adj = json.loads((split_dir / "adjudication.json").read_text(encoding="utf-8"))
        rc |= _verify_xml_subset(
            label=f"oa_corpus_100/{split_name}",
            corpus_dir=corpus_dir,
            manifest_map=manifest_map,
            paper_ids=list(adj["papers"].keys()),
            gt_dir=split_dir / "ground_truth",
            adj_path=split_dir / "adjudication.json",
            xlsx_path=split_dir / "spotcheck_packet.xlsx",
            expected_papers=cfg["expected_papers"],
            expected_neg=cfg["expected_neg"],
            neg_field="stratum",
            neg_value="06_negative_controls",
        )
    return rc


def verify_frozen_pdf_corpus(name: str) -> int:
    corpus = DATASETS_DIR / name
    with (corpus / "manifest.csv").open("r", encoding="utf-8-sig", newline="") as fh:
        rows = list(csv.DictReader(fh))
    freeze = json.loads((corpus / "freeze.json").read_text(encoding="utf-8"))
    frozen = {p["paper_id"]: p for p in freeze["papers"]}

    errors: list[str] = []
    if set(frozen) != {r["paper_id"] for r in rows}:
        errors.append("Frozen paper IDs differ from manifest.csv")

    total_rows = 0
    for row in rows:
        pid = row["paper_id"]
        pdf = corpus / "documents" / row["language"] / row["taxon_group"] / f"{pid}.pdf"
        if not pdf.is_file():
            errors.append(f"[{pid}] Missing PDF: {pdf}")
        else:
            if sha256_file(pdf) != row["sha256"]:
                errors.append(f"[{pid}] PDF SHA-256 mismatch vs manifest")
            if row["pages"]:
                with pymupdf.open(pdf) as doc:
                    if len(doc) != int(row["pages"]):
                        errors.append(f"[{pid}] Page count mismatch: {len(doc)} != {row['pages']}")

        truth = corpus / "ground_truth" / f"{pid}.csv"
        item = frozen.get(pid)
        if item:
            if item["pdf_sha256"] != row["sha256"]:
                errors.append(f"[{pid}] PDF hash differs from freeze.json")
            if not truth.is_file() or sha256_file(truth) != item["ground_truth_sha256"]:
                errors.append(f"[{pid}] Ground-truth CSV hash differs from freeze.json")
        if truth.is_file():
            with truth.open("r", encoding="utf-8-sig", newline="") as fh:
                trows = list(csv.DictReader(fh))
            total_rows += len(trows)
            for idx, t in enumerate(trows, 2):
                if t.get("paper_id") not in (None, "", pid):
                    errors.append(f"[{pid}:{idx}] paper_id mismatch")
                if not (t.get("scientificName") or "").strip():
                    errors.append(f"[{pid}:{idx}] missing scientificName")
                for lat_k, lon_k in (("decimalLatitude", "decimalLongitude"), ("decimal_latitude", "decimal_longitude")):
                    lat_s = (t.get(lat_k) or "").strip()
                    lon_s = (t.get(lon_k) or "").strip()
                    if lat_s and not -90.0 <= float(lat_s) <= 90.0:
                        errors.append(f"[{pid}:{idx}] invalid latitude {lat_s}")
                    if lon_s and not -180.0 <= float(lon_s) <= 180.0:
                        errors.append(f"[{pid}:{idx}] invalid longitude {lon_s}")

    print(f"[{name}] papers={len(rows)} rows={total_rows}")
    if errors:
        print(f"  FAIL ({len(errors)} errors):")
        for err in errors:
            print("    -", err)
        return 1
    print("  PASS")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--target",
        choices=["all", "oa_expanded", "oa_splits", "multilingual_pdf", "negative_controls"],
        default="all",
        help="Dataset target to verify (default: all).",
    )
    parser.add_argument(
        "--split",
        choices=["all", *OA_SPLIT_CONFIGS.keys()],
        default="all",
        help="Split to verify when --target is all or oa_splits.",
    )
    args = parser.parse_args()

    rc = 0
    if args.target in ("all", "oa_expanded"):
        rc |= verify_oa_expanded()
    if args.target in ("all", "oa_splits"):
        rc |= verify_oa_splits(args.split)
    if args.target in ("all", "multilingual_pdf"):
        rc |= verify_frozen_pdf_corpus("multilingual_pdf")
    if args.target in ("all", "negative_controls"):
        rc |= verify_frozen_pdf_corpus("negative_controls")
    return rc


if __name__ == "__main__":
    raise SystemExit(main())
