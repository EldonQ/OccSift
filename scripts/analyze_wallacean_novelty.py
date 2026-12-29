#!/usr/bin/env python3
"""Quantify how many OccSift-extracted occurrence records fill Wallacean shortfall gaps in GBIF.

Reads all verified occurrence records from ``oa_corpus_100_step_v4`` + ``mee_eval_v5``
(plus any completed ``pdf_corpus_eval`` runs), resolves each unique taxon against the
official GBIF Species Match API, and queries the official GBIF Occurrence Search API
within a 10 km / 50 km bounding box around each extracted coordinate to determine:
  1. Species with ZERO georeferenced records in GBIF globally;
  2. Individual localities absent from GBIF (>10 km and >50 km from any existing GBIF point).

Outputs ``benchmarks/results/wallacean_novelty.json``.
"""

from __future__ import annotations

import json
import math
import time
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Any

import httpx

ROOT = Path(__file__).resolve().parents[1]
OUT_PATH = ROOT / "benchmarks" / "results" / "wallacean_novelty.json"
SPECIES_MATCH_URL = "https://api.gbif.org/v1/species/match"
OCC_SEARCH_URL = "https://api.gbif.org/v1/occurrence/search"


def load_verified_records() -> list[dict[str, Any]]:
    records: list[dict[str, Any]] = []
    seen_keys: set[tuple[str, float, float]] = set()
    sources = [
        ("oa_corpus_100", ROOT / "benchmarks" / "runs" / "oa_corpus_100_step_v4"),
        ("core_20", ROOT / "benchmarks" / "runs" / "mee_eval_v5"),
    ]
    for src_name, run_dir in sources:
        if not run_dir.is_dir():
            continue
        for occ_p in sorted(run_dir.rglob("occurrences.json")):
            pid = occ_p.parent.name
            try:
                items = json.loads(occ_p.read_text(encoding="utf-8"))
            except Exception:
                continue
            for rec in items:
                sci = (rec.get("scientific_name") or "").strip()
                lat = rec.get("decimal_latitude")
                lon = rec.get("decimal_longitude")
                if not sci or lat is None or lon is None:
                    continue
                lat_f, lon_f = float(lat), float(lon)
                if not (-90 <= lat_f <= 90 and -180 <= lon_f <= 180):
                    continue
                key = (sci.lower(), round(lat_f, 3), round(lon_f, 3))
                if key in seen_keys:
                    continue
                seen_keys.add(key)
                records.append({
                    "source": src_name,
                    "paper_id": pid,
                    "scientific_name": sci,
                    "lat": lat_f,
                    "lon": lon_f,
                })
    return records


def bbox_for_radius_km(lat: float, lon: float, km: float) -> tuple[str, str]:
    dlat = km / 111.32
    cos_lat = max(0.1, math.cos(math.radians(lat)))
    dlon = km / (111.32 * cos_lat)
    lat_lo = max(-90.0, lat - dlat)
    lat_hi = min(90.0, lat + dlat)
    lon_lo = max(-180.0, lon - dlon)
    lon_hi = min(180.0, lon + dlon)
    return f"{lat_lo:.4f},{lat_hi:.4f}", f"{lon_lo:.4f},{lon_hi:.4f}"


def _get_json(client: httpx.Client, url: str, params: dict[str, Any]) -> dict[str, Any]:
    for attempt in range(5):
        r = client.get(url, params=params)
        if r.status_code == 429:
            retry = float(r.headers.get("Retry-After", 1.5 * (attempt + 1)))
            time.sleep(min(retry, 10.0))
            continue
        r.raise_for_status()
        time.sleep(0.12)
        return r.json()
    r.raise_for_status()
    return {}


def check_species_group(sci: str, recs: list[dict[str, Any]]) -> dict[str, Any]:
    headers = {"User-Agent": "OccSift-MEE-Research/0.2"}
    with httpx.Client(timeout=25.0, headers=headers) as client:
        # 1. Exact/fuzzy species-level match against GBIF Backbone
        m = _get_json(client, SPECIES_MATCH_URL, {"name": sci, "strict": "false"})
        match_type = m.get("matchType", "NONE")
        rank = m.get("rank", "")
        species_key = m.get("speciesKey") if match_type in {"EXACT", "FUZZY"} and rank in {"SPECIES", "SUBSPECIES", "VARIETY", "FORM"} else None

        if species_key is None:
            return {
                "scientific_name": sci,
                "gbif_match_type": match_type,
                "gbif_rank": rank,
                "species_key": None,
                "gbif_global_georef_count": 0,
                "records_total": len(recs),
                "novel_10km": len(recs),
                "novel_50km": len(recs),
                "category": "not_in_gbif_backbone",
            }

        # 2. Global georeferenced occurrence count in GBIF for this species
        gr = _get_json(client, OCC_SEARCH_URL, {"taxonKey": species_key, "hasCoordinate": "true", "limit": 0})
        global_cnt = int(gr.get("count", 0))

        if global_cnt == 0:
            return {
                "scientific_name": sci,
                "gbif_match_type": match_type,
                "gbif_rank": rank,
                "species_key": species_key,
                "gbif_global_georef_count": 0,
                "records_total": len(recs),
                "novel_10km": len(recs),
                "novel_50km": len(recs),
                "category": "in_backbone_zero_gbif_coords",
            }

        # 3. Per-locality spatial novelty within 10 km and 50 km
        novel_10 = 0
        novel_50 = 0
        for rec in recs:
            lat_r10, lon_r10 = bbox_for_radius_km(rec["lat"], rec["lon"], 10.0)
            r10 = _get_json(
                client, OCC_SEARCH_URL,
                {"taxonKey": species_key, "hasCoordinate": "true", "decimalLatitude": lat_r10, "decimalLongitude": lon_r10, "limit": 0},
            )
            c10 = int(r10.get("count", 0))
            if c10 == 0:
                novel_10 += 1
                lat_r50, lon_r50 = bbox_for_radius_km(rec["lat"], rec["lon"], 50.0)
                r50 = _get_json(
                    client, OCC_SEARCH_URL,
                    {"taxonKey": species_key, "hasCoordinate": "true", "decimalLatitude": lat_r50, "decimalLongitude": lon_r50, "limit": 0},
                )
                if int(r50.get("count", 0)) == 0:
                    novel_50 += 1

        return {
            "scientific_name": sci,
            "gbif_match_type": match_type,
            "gbif_rank": rank,
            "species_key": species_key,
            "gbif_global_georef_count": global_cnt,
            "records_total": len(recs),
            "novel_10km": novel_10,
            "novel_50km": novel_50,
            "category": "in_gbif_with_coords",
        }


def main() -> None:
    t0 = time.perf_counter()
    records = load_verified_records()
    by_sp: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for rec in records:
        by_sp[rec["scientific_name"]].append(rec)

    print(f"Checking {len(records)} unique verified records across {len(by_sp)} species against live GBIF Occurrence API...")
    results: list[dict[str, Any]] = []
    errors = 0
    with ThreadPoolExecutor(max_workers=2) as pool:
        futs = {pool.submit(check_species_group, sci, recs): sci for sci, recs in by_sp.items()}
        for i, fut in enumerate(as_completed(futs), 1):
            sci = futs[fut]
            try:
                results.append(fut.result())
            except Exception as exc:
                errors += 1
                print(f"  ERR {sci}: {exc}")
            if i % 50 == 0 or i == len(by_sp):
                print(f"  [{i}/{len(by_sp)}] checked ({time.perf_counter() - t0:.1f}s)", flush=True)

    cat_species = Counter(r["category"] for r in results)
    cat_records = Counter()
    for r in results:
        cat_records[r["category"]] += r["records_total"]

    total_rec = sum(r["records_total"] for r in results)
    novel_10 = sum(r["novel_10km"] for r in results)
    novel_50 = sum(r["novel_50km"] for r in results)
    in_gbif_sp = [r for r in results if r["category"] == "in_gbif_with_coords"]
    in_gbif_rec = sum(r["records_total"] for r in in_gbif_sp)
    in_gbif_nov10 = sum(r["novel_10km"] for r in in_gbif_sp)
    in_gbif_nov50 = sum(r["novel_50km"] for r in in_gbif_sp)

    summary = {
        "queried_at_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "elapsed_s": round(time.perf_counter() - t0, 2),
        "api_errors": errors,
        "unique_species_checked": len(results),
        "unique_records_checked": total_rec,
        "species_by_gbif_status": dict(cat_species),
        "records_by_gbif_status": dict(cat_records),
        "overall_novel_10km_records": novel_10,
        "overall_novel_10km_pct": round(novel_10 / total_rec * 100.0, 2) if total_rec else 0.0,
        "overall_novel_50km_records": novel_50,
        "overall_novel_50km_pct": round(novel_50 / total_rec * 100.0, 2) if total_rec else 0.0,
        "among_species_already_in_gbif": {
            "species": len(in_gbif_sp),
            "records": in_gbif_rec,
            "novel_10km_records": in_gbif_nov10,
            "novel_10km_pct": round(in_gbif_nov10 / in_gbif_rec * 100.0, 2) if in_gbif_rec else 0.0,
            "novel_50km_records": in_gbif_nov50,
            "novel_50km_pct": round(in_gbif_nov50 / in_gbif_rec * 100.0, 2) if in_gbif_rec else 0.0,
        },
        "species_zero_gbif_coords_total": cat_species["not_in_gbif_backbone"] + cat_species["in_backbone_zero_gbif_coords"],
        "species_zero_gbif_coords_pct": round((cat_species["not_in_gbif_backbone"] + cat_species["in_backbone_zero_gbif_coords"]) / len(results) * 100.0, 2) if results else 0.0,
    }
    OUT_PATH.write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
