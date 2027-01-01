"""Shared document pairs, matching distance, and statistics for PDF evaluations."""

from __future__ import annotations

import csv
from pathlib import Path
from typing import Any

import numpy as np
from scipy.stats import wilcoxon

ROOT = Path(__file__).resolve().parents[2]
MANIFEST_PATH = ROOT / "data" / "raw" / "papers" / "oa_pdf_corpus" / "manifest.csv"
DIST_KM = 1.0

# Stratified 20-PDF cohort: 16 positive (BDJ 3, PhytoKeys 3, MycoKeys 3, ZooKeys 4, Multilingual EN/ES 3) + 4 negative controls
COHORT_20: list[str] = [
    # Biodiversity Data Journal (3 positive)
    "03_invertebrates_pmc13421426_2026",
    "05_marine_ecological_surveys_pmc13482321_2026",
    "01_plants_pmc13531027_2026",
    # PhytoKeys (3 positive)
    "01_plants_pmc13871199_2026",
    "01_plants_pmc13768863_2026",
    "01_plants_pmc13768834_2026",
    # MycoKeys (3 positive)
    "02_fungi_lichens_pmc13839321_2026",
    "02_fungi_lichens_pmc13815777_2026",
    "02_fungi_lichens_pmc13797744_2026",
    # ZooKeys (4 positive: invertebrates + vertebrates across val/blind_a/blind_b)
    "03_invertebrates_pmc13740958_2026",
    "04_vertebrates_pmc13601919_2026",
    "03_invertebrates_pmc13778582_2026",
    "03_invertebrates_pmc13812795_2026",
    # Multilingual PDFs (3 positive: English + Spanish)
    "en_insects_megachilidae_nakhchivan_2025",
    "en_isopods_brazil_caves_2024",
    "es_scorpions_centruroides_2025",
    # Negative controls (4 negative: PLOS One 2, Computational Ecology 1, BDJ neg 1)
    "06_negative_controls_pmc13880822_2026",
    "06_negative_controls_pmc13847360_2026",
    "en_gut_microbiome_2024",
    "03_invertebrates_pmc13421427_2026",
]


def load_cohort_rows() -> list[dict[str, str]]:
    with MANIFEST_PATH.open(encoding="utf-8-sig", newline="") as fh:
        all_rows = {
            r["paper_id"]: r for r in csv.DictReader(fh)
            if r.get("status") in {"downloaded", "cached", "copied"} and (ROOT / r["pdf_path"]).is_file()
        }
    rows: list[dict[str, str]] = []
    for pid in COHORT_20:
        if pid not in all_rows:
            raise FileNotFoundError(f"Cohort paper not found in manifest: {pid}")
        rows.append(all_rows[pid])
    return rows


def bootstrap_ci(values: list[float], n_boot: int = 2000, seed: int = 42) -> dict[str, float]:
    arr = np.array(values, dtype=float)
    if len(arr) == 0:
        return {"mean": 0.0, "sd": 0.0, "median": 0.0, "ci_low": 0.0, "ci_high": 0.0}
    rng = np.random.default_rng(seed)
    idx = rng.integers(0, len(arr), size=(n_boot, len(arr)))
    means = arr[idx].mean(axis=1)
    lo, hi = np.percentile(means, [2.5, 97.5])
    return {
        "mean": round(float(arr.mean()), 4),
        "sd": round(float(arr.std(ddof=1)) if len(arr) > 1 else 0.0, 4),
        "median": round(float(np.median(arr)), 4),
        "ci_low": round(float(lo), 4),
        "ci_high": round(float(hi), 4),
    }


def paired_wilcoxon(a_map: dict[str, dict[str, Any]], b_map: dict[str, dict[str, Any]]) -> dict[str, Any]:
    common = sorted(pid for pid in (set(a_map) & set(b_map)) if a_map[pid]["gt"] > 0)
    if not common:
        return {"n_pairs": 0}
    fa = np.array([a_map[p]["f1"] for p in common], dtype=float)
    fb = np.array([b_map[p]["f1"] for p in common], dtype=float)
    diff = fa - fb
    nonzero = diff[np.abs(diff) > 1e-9]
    if len(nonzero) == 0:
        stat, pval = 0.0, 1.0
    else:
        res = wilcoxon(fa, fb, zero_method="wilcox")
        stat, pval = float(res.statistic), float(res.pvalue)
    return {
        "n_pairs": len(common),
        "mean_a": round(float(fa.mean()), 4),
        "mean_b": round(float(fb.mean()), 4),
        "mean_diff": round(float(diff.mean()), 4),
        "diff_ci": bootstrap_ci(diff.tolist()),
        "a_better": int(np.sum(diff > 1e-9)),
        "b_better": int(np.sum(diff < -1e-9)),
        "ties": int(np.sum(np.abs(diff) <= 1e-9)),
        "wilcoxon_stat": round(stat, 4),
        "wilcoxon_p": round(pval, 6),
    }
