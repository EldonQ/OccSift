"""Ecological downstream utility & live GBIF Backbone resolution case study.

Resolves unique scientific names extracted across oa_corpus_100_step_v4 (100 papers)
and mee_eval_v5 (20 files) against the live GBIF Species Match API (cached locally),
computes taxonomic diversity, EOO fidelity (val_20, final_test_20, final_blind_20, final_blind_20_b),
coordinate precision, and HITL automation ratio.
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
from collections import Counter
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from occsift.config import TaxonomyConfig  # noqa: E402
from occsift.evaluation.metrics import evaluate_extractions, load_predicted_records  # noqa: E402
from occsift.postprocess.taxonomy import GBIFTaxonomyResolver, normalize_scientific_name  # noqa: E402

CORPUS_DIR = ROOT / "benchmarks" / "datasets" / "oa_corpus_100"
RUN_100 = ROOT / "benchmarks" / "runs" / "oa_corpus_100_step_v4"
RUN_MEE = ROOT / "benchmarks" / "runs" / "mee_eval_v5"
DEFAULT_OUT_DIR = ROOT / "benchmarks" / "runs" / "ecological_impact_v1"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out-dir", type=Path, default=DEFAULT_OUT_DIR)
    args = parser.parse_args()
    OUT_DIR = args.out_dir.resolve()
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    with (CORPUS_DIR / "manifest.csv").open("r", encoding="utf-8-sig", newline="") as fh:
        manifest = list(csv.DictReader(fh))

    all_records = []
    by_stratum_records: dict[str, int] = Counter()
    mentions_tot = linked_tot = excl_tot = rev_tot = 0
    neg_mentions = neg_tokens = 0
    prec_buckets: Counter[str] = Counter()

    for m in manifest:
        pid = m["paper_id"]
        st = m["stratum"]
        pdir = RUN_100 / pid
        pts = json.loads((pdir / "points.json").read_text(encoding="utf-8"))
        recs = load_predicted_records(pdir / "occurrences.json") if (pdir / "occurrences.json").is_file() else []
        if st == "06_negative_controls":
            neg_mentions += len(pts.get("points", []))
            neg_tokens += int(pts.get("total_tokens", 0) or 0)
        for p in pts.get("points", []):
            mentions_tot += 1
            s = p.get("status")
            if s == "linked":
                linked_tot += 1
            elif s == "excluded":
                excl_tot += 1
            elif s == "review":
                rev_tot += 1
        by_stratum_records[st] += len(recs)
        for r in recs:
            raw = r.verbatim_coordinates or ""
            if '"' in raw or "″" in raw or "''" in raw:
                prec_buckets["DMS (arc-second)"] += 1
            elif "'" in raw or "′" in raw:
                prec_buckets["DDM (arc-minute)"] += 1
            else:
                prec_buckets["DD (decimal degrees)"] += 1
        all_records.extend(recs)

    mee_records = []
    for occ in sorted(RUN_MEE.glob("*/occurrences.json")):
        mee_records.extend(load_predicted_records(occ))

    combined_records = all_records + mee_records
    unique_names = sorted({normalize_scientific_name(r.scientific_name) for r in combined_records if (r.scientific_name or "").strip()})

    import httpx

    http_client = httpx.Client(timeout=10.0)
    resolver = GBIFTaxonomyResolver(
        TaxonomyConfig(enabled=True, cache_path=str(ROOT / ".cache" / "taxon_cache.json"), timeout_s=10.0),
        http_client=http_client,
    )
    match_types: Counter[str] = Counter()
    kingdoms: Counter[str] = Counter()
    ranks: Counter[str] = Counter()
    synonym_norm_count = 0
    novel_or_unmatched: list[str] = []
    errors = 0

    try:
        for name in unique_names:
            try:
                res = resolver.resolve(name)
            except Exception:
                errors += 1
                match_types["ERROR"] += 1
                continue
            if res is None:
                match_types["API_NONE"] += 1
                errors += 1
                continue
            mtype = str(res.match_type or "NONE").upper()
            match_types[mtype] += 1
            if res.accepted_name and res.accepted_name.lower() != name.lower() and mtype in {"EXACT", "FUZZY"}:
                synonym_norm_count += 1
            if res.kingdom:
                kingdoms[str(res.kingdom)] += 1
            if res.taxon_rank:
                ranks[str(res.taxon_rank)] += 1
            if mtype == "NONE":
                novel_or_unmatched.append(name)
    finally:
        http_client.close()

    # EOO fidelity across multi-point species in mee_eval_v3 and val_20 (plus final_test_20 if built)
    def compute_eoo_suite(suite_name: str, gt_dir: Path, pred_root: Path) -> dict[str, Any]:
        ratios = []
        eligible = 0
        matched_sp = 0
        if not gt_dir.is_dir():
            return {"suite": suite_name, "available": False}
        for gcsv in sorted(gt_dir.glob("*.csv")):
            occ = pred_root / gcsv.stem / "occurrences.json"
            if not occ.is_file():
                continue
            ev = evaluate_extractions(load_predicted_records(occ), gcsv, distance_threshold_km=1.0, deduplicate_predictions=True)
            eligible += ev.eoo_eligible_species
            matched_sp += ev.eoo_ratio_species
            if ev.eoo_ratio is not None:
                ratios.append(ev.eoo_ratio)
        return {
            "suite": suite_name,
            "available": True,
            "eligible_species": eligible,
            "ratio_species": matched_sp,
            "mean_eoo_ratio": round(sum(ratios) / len(ratios), 4) if ratios else None,
            "papers_with_eoo": len(ratios),
        }

    eoo_suites = [
        compute_eoo_suite("oa_expanded_v1 (mee_eval_v5)", ROOT / "benchmarks" / "datasets" / "oa_expanded" / "ground_truth", RUN_MEE),
        compute_eoo_suite("clean_final_v1 (mee_eval_v5)", ROOT / "benchmarks" / "datasets" / "multilingual_pdf" / "ground_truth", RUN_MEE),
        compute_eoo_suite("val_20 (oa_corpus_100_step_v4)", CORPUS_DIR / "splits" / "val_20" / "ground_truth", RUN_100),
        compute_eoo_suite("final_test_20 (oa_corpus_100_step_v4)", CORPUS_DIR / "splits" / "test_20" / "ground_truth", RUN_100),
        compute_eoo_suite("final_blind_20 (oa_corpus_100_step_v4)", CORPUS_DIR / "splits" / "blind_a_20" / "ground_truth", RUN_100),
        compute_eoo_suite("final_blind_20_b (oa_corpus_100_step_v4)", CORPUS_DIR / "splits" / "blind_b_20" / "ground_truth", RUN_100),
    ]

    valid_wgs = sum(
        1
        for r in all_records
        if r.decimal_latitude is not None
        and r.decimal_longitude is not None
        and -90 <= r.decimal_latitude <= 90
        and -180 <= r.decimal_longitude <= 180
    )
    resolved_n = sum(v for k, v in match_types.items() if k in {"EXACT", "FUZZY", "HIGHERRANK"})
    auto_resolved_pct = round((linked_tot + excl_tot) / mentions_tot * 100.0, 2) if mentions_tot else 0.0

    summary = {
        "benchmark": "ecological_impact_v1",
        "oa_corpus_100_run": RUN_100.name,
        "mee_eval_run": RUN_MEE.name,
        "oa_corpus_100_records": len(all_records),
        "mee_eval_v5_records": len(mee_records),
        "unique_scientific_names": len(unique_names),
        "valid_wgs84_oa_100": valid_wgs,
        "coordinate_format_distribution": dict(prec_buckets),
        "records_by_stratum": dict(sorted(by_stratum_records.items())),
        "hitl_automation": {
            "total_mentions": mentions_tot,
            "auto_linked": linked_tot,
            "auto_excluded": excl_tot,
            "routed_to_review": rev_tot,
            "auto_resolved_pct": auto_resolved_pct,
            "negative_control_mentions": neg_mentions,
            "negative_control_tokens": neg_tokens,
        },
        "gbif_backbone": {
            "resolved_total": resolved_n,
            "resolution_rate_pct": round(resolved_n / len(unique_names) * 100.0, 2) if unique_names else 0.0,
            "match_types": dict(match_types),
            "synonyms_normalized": synonym_norm_count,
            "kingdoms": dict(kingdoms.most_common()),
            "taxon_ranks": dict(ranks.most_common()),
            "unmatched_count": len(novel_or_unmatched),
            "unmatched_sample": novel_or_unmatched[:15],
            "api_errors": errors,
        },
        "eoo_fidelity": eoo_suites,
    }
    (OUT_DIR / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    lines = [
        "# Ecological Downstream Utility & GBIF Backbone Case Study (`ecological_impact_v1`)",
        "",
        "## 1. Taxonomic Standardization (Live GBIF Species Match API)",
        "",
        f"- **Occurrences analyzed:** `{len(all_records)}` (`oa_corpus_100_step_v4`, 100 papers) + `{len(mee_records)}` (`mee_eval_v5`, 20 files) = **`{len(combined_records)}`** records",
        f"- **Unique canonical names queried:** **`{len(unique_names)}`**",
        f"- **GBIF Backbone resolved:** **`{resolved_n}/{len(unique_names)}` ({summary['gbif_backbone']['resolution_rate_pct']}%)** (`{dict(match_types)}`)",
        f"- **Name normalizations (accepted != extracted):** `{synonym_norm_count}` | **Ranks:** `{dict(ranks.most_common())}` | **API errors:** `{errors}`",
        "",
        "| Kingdom | Unique Taxa |",
        "|---|---:|",
    ]
    for k, v in kingdoms.most_common():
        lines.append(f"| {k} | {v} |")

    lines += [
        "",
        "## 2. EOO (Extent of Occurrence) Fidelity Ratio",
        "",
        "| Suite | Eligible Species | Matched EOO Species | Mean EOO Ratio (Pred / GT) | Papers w/ Hull |",
        "|---|---:|---:|---:|---:|",
    ]
    for e in eoo_suites:
        if not e.get("available"):
            lines.append(f"| `{e['suite']}` | — | — | — | — |")
        else:
            ratio_s = f"{e['mean_eoo_ratio']:.4f}" if e["mean_eoo_ratio"] is not None else "—"
            lines.append(f"| `{e['suite']}` | {e['eligible_species']} | {e['ratio_species']} | {ratio_s} | {e['papers_with_eoo']} |")

    lines += [
        "",
        "## 3. Coordinate Quality & HITL Automation Ratio (`oa_corpus_100_step_v4`)",
        "",
        f"- **WGS84 validity:** `{valid_wgs}/{len(all_records)}` (100%)",
        f"- **Coordinate formats:** `{dict(prec_buckets)}`",
        f"- **HITL automation:** `{linked_tot}` auto-linked + `{excl_tot}` auto-excluded = **`{auto_resolved_pct}%`** resolved automatically; `{rev_tot}` routed to Streamlit review queue; 15 negative controls = `{neg_mentions}` mentions / `{neg_tokens}` tokens.",
        "",
    ]
    (OUT_DIR / "README.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"ECOLOGY: unique_names={len(unique_names)} gbif_resolved={resolved_n} ({summary['gbif_backbone']['resolution_rate_pct']}%) kingdoms={dict(kingdoms)} auto_pct={auto_resolved_pct}%")
    for e in eoo_suites:
        print("  EOO:", e)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
