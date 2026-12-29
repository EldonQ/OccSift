#!/usr/bin/env python3
"""Compute reviewer-grade statistics (Bootstrap 95% CIs, paired tests, blind-set error
breakdown, EOO full-denominator analysis) across existing OccSift benchmark results.

Outputs ``benchmarks/results/paper_statistics.json``.
"""

from __future__ import annotations

import json
from collections import Counter
from pathlib import Path
from typing import Any

import numpy as np
from scipy.stats import wilcoxon

ROOT = Path(__file__).resolve().parents[1]
RESULTS = ROOT / "benchmarks" / "results"
OUT_PATH = RESULTS / "paper_statistics.json"


def bootstrap_ci(values: list[float], n_boot: int = 2000, seed: int = 42) -> dict[str, float]:
    if not values:
        return {"n": 0, "mean": 0.0, "sd": 0.0, "median": 0.0, "iqr_low": 0.0, "iqr_high": 0.0, "ci_low": 0.0, "ci_high": 0.0}
    arr = np.asarray(values, dtype=float)
    rng = np.random.default_rng(seed)
    idx = rng.integers(0, len(arr), size=(n_boot, len(arr)))
    means = arr[idx].mean(axis=1)
    ci_lo, ci_hi = np.percentile(means, [2.5, 97.5])
    q25, q75 = np.percentile(arr, [25, 75])
    return {
        "n": len(values),
        "mean": round(float(arr.mean()), 4),
        "sd": round(float(arr.std(ddof=1) if len(arr) > 1 else 0.0), 4),
        "median": round(float(np.median(arr)), 4),
        "iqr_low": round(float(q25), 4),
        "iqr_high": round(float(q75), 4),
        "ci_low": round(float(ci_lo), 4),
        "ci_high": round(float(ci_hi), 4),
    }


def main() -> None:
    stats: dict[str, Any] = {}

    # 1. Per-paper Bootstrap 95% CI across splits (positive papers with GT > 0)
    splits_ci: dict[str, Any] = {}

    c20 = json.loads((RESULTS / "core_20_eval.json").read_text(encoding="utf-8"))
    pos_c20 = [p for p in c20["papers"] if p.get("gt", 0) > 0]
    splits_ci["core_20"] = {
        "f1": bootstrap_ci([p["f1"] for p in pos_c20]),
        "precision": bootstrap_ci([p["precision"] for p in pos_c20]),
        "recall": bootstrap_ci([p["recall"] for p in pos_c20]),
    }

    for sp_name, fname, key in [
        ("test_20", "split_test_20.json", "v3_phase2b"),
        ("blind_a_20", "split_blind_a_20.json", "v4_phase2c_af827cb"),
        ("blind_b_20", "split_blind_b_20.json", "v4_phase2c_frozen_af827cb"),
    ]:
        d = json.loads((RESULTS / fname).read_text(encoding="utf-8"))[key]
        rows = [p for p in d.get("papers", []) if p.get("gt", 0) > 0]
        splits_ci[sp_name] = {
            "f1": bootstrap_ci([p["f1"] for p in rows]),
            "precision": bootstrap_ci([p["precision"] for p in rows]),
            "recall": bootstrap_ci([p["recall"] for p in rows]),
            "fn_causes": d.get("fn_causes", {}),
        }

    # val_20 per-paper from oa_corpus_100.json if present
    oa100 = json.loads((RESULTS / "oa_corpus_100.json").read_text(encoding="utf-8"))
    val_papers = [p for p in oa100.get("gold_20_held_out", {}).get("papers", []) if p.get("gt", 0) > 0]
    if val_papers:
        splits_ci["val_20"] = {
            "f1": bootstrap_ci([p["f1"] for p in val_papers]),
            "precision": bootstrap_ci([p["precision"] for p in val_papers]),
            "recall": bootstrap_ci([p["recall"] for p in val_papers]),
        }
    stats["splits_bootstrap_ci"] = splits_ci

    # 2. Stress test 100-paper breakdown of review reasons & excluded roles
    st = oa100["stress_test_100"]
    stats["oa_corpus_100_decisions"] = {
        "mentions": st["mentions"],
        "linked": st["linked"],
        "excluded": st["excluded"],
        "review": st["review"],
        "excluded_reasons": st.get("excluded_reasons", {}),
        "review_reasons": st.get("review_reasons", {}),
    }

    # 3. EOO full-denominator (treating eligible species missing EOO as 0.0) vs eligible-only
    eco = json.loads((RESULTS / "ecological_impact.json").read_text(encoding="utf-8"))
    eoo_audit = []
    for e in eco["eoo_fidelity"]:
        elig = int(e["eligible_species"])
        rat_sp = int(e["ratio_species"])
        mean_r = float(e["mean_eoo_ratio"])
        full_denom = round(mean_r * rat_sp / elig, 4) if elig else None
        eoo_audit.append({
            "suite": e["suite"],
            "eligible_species": elig,
            "ratio_species": rat_sp,
            "missing_eoo_species": elig - rat_sp,
            "mean_eoo_ratio_computed_only": round(mean_r, 4),
            "mean_eoo_ratio_full_denominator_zero_imputed": full_denom,
        })
    stats["eoo_full_denominator_audit"] = eoo_audit

    # 4. ARETE 0.2 vs OccSift paired per-paper F1 & token tests (5 positive + 1 neg)
    mma = json.loads((RESULTS / "model_matched_ablation.json").read_text(encoding="utf-8"))
    occ_map = {r["paper_id"]: r for r in mma["point_agent_full_8_shared"]["rows"]}
    ar_map = {r["paper_id"]: r for r in mma["arete_0_2_model_matched"]["rows"]}
    hz_rev = mma["holzapfelae_reviewed_gt"]
    pos_ids = [
        "en_insects_megachilidae_nakhchivan_2025",
        "en_insects_melandryidae_leigong_2025",
        "en_isopods_brazil_caves_2024",
        "es_scorpions_centruroides_2025",
        "holzapfelae",
    ]
    occ_f1s = [hz_rev["point_agent_full"]["f1"] if pid == "holzapfelae" else occ_map[pid]["f1"] for pid in pos_ids]
    ar_f1s = [hz_rev["arete_0_2_16k"]["f1"] if pid == "holzapfelae" else (0.0 if ar_map[pid].get("status") != "ok" else ar_map[pid]["f1"]) for pid in pos_ids]
    all_6_ids = pos_ids + ["en_ensemble_ecosystem_2024"]
    occ_toks = [occ_map[pid]["tokens"] for pid in all_6_ids]
    ar_toks = [ar_map[pid]["tokens"] for pid in all_6_ids]
    # Note: ES paper ARETE failed with 0 tokens; compare tokens on 5 completed papers too
    comp_5_ids = [pid for pid in all_6_ids if pid != "es_scorpions_centruroides_2025"]
    occ_t5 = [occ_map[pid]["tokens"] for pid in comp_5_ids]
    ar_t5 = [ar_map[pid]["tokens"] for pid in comp_5_ids]

    w_tok = wilcoxon(occ_t5, ar_t5)
    stats["arete_paired_summary"] = {
        "n_positive_papers": len(pos_ids),
        "occsift_macro_f1_ci": bootstrap_ci(occ_f1s),
        "arete_macro_f1_ci": bootstrap_ci(ar_f1s),
        "token_5_completed_wilcoxon_p": round(float(w_tok.pvalue), 4),
        "token_ratio_5_completed": round(sum(occ_t5) / sum(ar_t5), 4),
    }

    OUT_PATH.write_text(json.dumps(stats, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(stats, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
