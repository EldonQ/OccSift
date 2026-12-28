"""Evaluate unified 20-file MEE benchmark (default: benchmarks/runs/mee_eval_v5) against
Acceptance Gates G3-G7, before-vs-after deltas, and head-to-head vs arete 0.2.
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from occsift.evaluation.metrics import (  # noqa: E402
    _deduplicate_records,
    _norm_species,
    evaluate_extractions,
    load_ground_truth_csv,
    load_predicted_records,
)
from occsift.geo.coords import haversine_km, parse_coordinate_pair  # noqa: E402

DEFAULT_RUN_DIR = ROOT / "benchmarks" / "runs" / "mee_eval_v5"
OA_DIR = ROOT / "benchmarks" / "datasets" / "oa_expanded"
CLEAN_DIR = ROOT / "benchmarks" / "datasets" / "multilingual_pdf"
HUMAN_DIR = ROOT / "benchmarks" / "datasets" / "human_external"
NEG_DIR = ROOT / "benchmarks" / "datasets" / "negative_controls"

DIST_KM = 1.0


def eval_one(paper_id: str, suite: str, group: str, gt_csv: Path, run_subdir: Path, dist_km: float = DIST_KM) -> dict[str, Any]:
    occ_path = run_subdir / "occurrences.json"
    pts_path = run_subdir / "points.json"
    if not occ_path.is_file() or not pts_path.is_file():
        return {"paper_id": paper_id, "suite": suite, "group": group, "missing": True}
    pred = load_predicted_records(occ_path)
    pts = json.loads(pts_path.read_text(encoding="utf-8"))
    ev = evaluate_extractions(pred, gt_csv, distance_threshold_km=dist_km, deduplicate_predictions=True)
    gt_items = load_ground_truth_csv(gt_csv)
    pred_dedup = _deduplicate_records(pred)

    # Identify unmatched FP/FN
    used_gt: set[int] = set()
    fps: list[dict[str, Any]] = []
    for rec in pred_dedup:
        ps = _norm_species(rec.scientific_name)
        best_i, best_d = None, 1e9
        for i, gt in enumerate(gt_items):
            if i in used_gt or _norm_species(gt.scientific_name) != ps:
                continue
            if rec.decimal_latitude is None or rec.decimal_longitude is None:
                continue
            if gt.decimal_latitude is None or gt.decimal_longitude is None:
                continue
            d = haversine_km(rec.decimal_latitude, rec.decimal_longitude, gt.decimal_latitude, gt.decimal_longitude)
            if d <= dist_km and d < best_d:
                best_d, best_i = d, i
        if best_i is not None:
            used_gt.add(best_i)
        else:
            fps.append({
                "scientificName": rec.scientific_name,
                "lat": rec.decimal_latitude,
                "lon": rec.decimal_longitude,
            })
    fns: list[dict[str, Any]] = []
    for i, gt in enumerate(gt_items):
        if i not in used_gt:
            # Classify FN cause from points.json
            cause = "scanner_missed_coord"
            if gt.decimal_latitude is not None and gt.decimal_longitude is not None:
                matches = [
                    p for p in pts.get("points", [])
                    if p.get("lat") is not None and p.get("lon") is not None
                    and haversine_km(gt.decimal_latitude, gt.decimal_longitude, float(p["lat"]), float(p["lon"])) <= dist_km
                ]
                if matches:
                    statuses = [p.get("status") for p in matches]
                    reasons = [p.get("reason") for p in matches]
                    if "linked" in statuses:
                        cause = "wrong_or_missing_cooccurring_species"
                    elif "excluded" in statuses:
                        cause = f"agent_excluded({reasons[statuses.index('excluded')]})"
                    else:
                        cause = f"review({reasons[0]})"
            fns.append({
                "scientificName": gt.scientific_name,
                "lat": gt.decimal_latitude,
                "lon": gt.decimal_longitude,
                "cause": cause,
            })

    mentions = len(pts.get("points", []))
    review = sum(1 for p in pts.get("points", []) if p.get("status") == "review")
    return {
        "paper_id": paper_id,
        "suite": suite,
        "group": group,
        "missing": False,
        "gt": ev.n_ground_truth,
        "pred_dedup": ev.n_predicted,
        "tp": ev.true_positives,
        "fp": ev.false_positives,
        "fn": ev.false_negatives,
        "precision": round(ev.precision, 4),
        "recall": round(ev.recall, 4),
        "f1": round(ev.f1, 4),
        "mean_err_km": round(ev.mean_geo_error_km, 4) if ev.mean_geo_error_km is not None else None,
        "grounding": round(ev.grounding_rate, 4) if ev.n_predicted > 0 else None,
        "mentions": mentions,
        "review": review,
        "calls": int(pts.get("calls", 0)),
        "tokens": int(pts.get("total_tokens", 0) or 0),
        "usage_complete": bool(pts.get("usage_complete", True)),
        "error": pts.get("error"),
        "fps": fps,
        "fns": fns,
    }


def agg(rows: list[dict[str, Any]]) -> dict[str, Any]:
    tp = sum(r["tp"] for r in rows if not r.get("missing"))
    fp = sum(r["fp"] for r in rows if not r.get("missing"))
    fn = sum(r["fn"] for r in rows if not r.get("missing"))
    gt = sum(r["gt"] for r in rows if not r.get("missing"))
    pred = sum(r["pred_dedup"] for r in rows if not r.get("missing"))
    mentions = sum(r["mentions"] for r in rows if not r.get("missing"))
    review = sum(r["review"] for r in rows if not r.get("missing"))
    calls = sum(r["calls"] for r in rows if not r.get("missing"))
    tokens = sum(r["tokens"] for r in rows if not r.get("missing"))
    p = tp / (tp + fp) if (tp + fp) else (1.0 if fn == 0 else 0.0)
    r = tp / (tp + fn) if (tp + fn) else (1.0 if fp == 0 else 0.0)
    f1 = (2 * p * r / (p + r)) if (p + r) else (1.0 if (tp == 0 and fp == 0 and fn == 0) else 0.0)
    err_vals = [x["mean_err_km"] for x in rows if not x.get("missing") and x.get("mean_err_km") is not None and x["tp"] > 0]
    err_w = [x["tp"] for x in rows if not x.get("missing") and x.get("mean_err_km") is not None and x["tp"] > 0]
    mean_err = sum(v * w for v, w in zip(err_vals, err_w)) / sum(err_w) if err_w else None
    g_vals = [x["grounding"] for x in rows if not x.get("missing") and x.get("grounding") is not None and x["pred_dedup"] > 0]
    g_w = [x["pred_dedup"] for x in rows if not x.get("missing") and x.get("grounding") is not None and x["pred_dedup"] > 0]
    grounding = sum(v * w for v, w in zip(g_vals, g_w)) / sum(g_w) if g_w else None
    return {
        "papers": len(rows),
        "gt": gt,
        "pred_dedup": pred,
        "tp": tp,
        "fp": fp,
        "fn": fn,
        "precision": round(p, 4),
        "recall": round(r, 4),
        "f1": round(f1, 4),
        "mean_err_km": round(mean_err, 4) if mean_err is not None else None,
        "grounding": round(grounding, 4) if grounding is not None else None,
        "mentions": mentions,
        "review": review,
        "calls": calls,
        "tokens": tokens,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-dir", type=Path, default=DEFAULT_RUN_DIR)
    parser.add_argument("--out-dir", type=Path, default=None, help="Optional output directory (defaults to --run-dir).")
    args = parser.parse_args()
    RUN_DIR = args.run_dir.resolve()
    OUT_DIR = args.out_dir.resolve() if args.out_dir is not None else RUN_DIR
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    run_label = RUN_DIR.name
    rel_run_dir = str(RUN_DIR.relative_to(ROOT)).replace("\\", "/") if RUN_DIR.is_relative_to(ROOT) else str(RUN_DIR)
    results: list[dict[str, Any]] = []

    # 1. oa_expanded_v1 (12 XMLs)
    with (OA_DIR / "manifest.csv").open("r", encoding="utf-8-sig", newline="") as fh:
        for row in csv.DictReader(fh):
            pid = row["paper_id"]
            results.append(eval_one(pid, "oa_expanded_v1", row["group"], OA_DIR / "ground_truth" / f"{pid}.csv", RUN_DIR / pid))

    # 2. clean_final_v1 (4 PDFs)
    clean_ids = [
        ("en_insects_megachilidae_nakhchivan_2025", "en_insects"),
        ("en_insects_melandryidae_leigong_2025", "en_insects"),
        ("en_isopods_brazil_caves_2024", "en_isopods"),
        ("es_scorpions_centruroides_2025", "es_arachnids"),
    ]
    for pid, grp in clean_ids:
        results.append(eval_one(pid, "clean_final_v1", grp, CLEAN_DIR / "ground_truth" / f"{pid}.csv", RUN_DIR / pid))

    # 3. human_external_v1 (holzapfelae)
    h_raw = eval_one("holzapfelae", "human_external_v1", "external_human_gt", HUMAN_DIR / "holzapfelae_gt.csv", RUN_DIR / "holzapfelae")
    h_rev = eval_one("holzapfelae", "human_external_v1_reviewed", "external_human_gt_rev", HUMAN_DIR / "review" / "holzapfelae_reviewed.csv", RUN_DIR / "holzapfelae")
    results.append(h_raw)

    # 4. negative_papers_v1 (3 PDFs)
    neg_ids = [
        "en_ensemble_ecosystem_2024",
        "en_gut_microbiome_2024",
        "en_probability_generating_2026",
    ]
    for pid in neg_ids:
        results.append(eval_one(pid, "negative_papers_v1", "negative_controls", NEG_DIR / "ground_truth" / f"{pid}.csv", RUN_DIR / pid))

    by_id = {r["paper_id"]: r for r in results}
    oa_rows = [r for r in results if r["suite"] == "oa_expanded_v1"]
    oa_pos = [r for r in oa_rows if r["group"] != "negative_controls"]
    oa_neg = [r for r in oa_rows if r["group"] == "negative_controls"]
    clean_rows = [r for r in results if r["suite"] == "clean_final_v1"]
    neg_pdf_rows = [r for r in results if r["suite"] == "negative_papers_v1"]
    all_neg = oa_neg + neg_pdf_rows

    oa_agg = agg(oa_rows)
    clean_agg = agg(clean_rows)
    neg_agg = agg(all_neg)
    all_agg = agg(results)

    # Load baseline before numbers from previous reports (if present)
    prev_oa_path = ROOT / "benchmarks" / "runs" / "oa_expanded_step_v1" / "summary.json"
    prev_oa = json.loads(prev_oa_path.read_text(encoding="utf-8"))["overall"] if prev_oa_path.is_file() else None

    # Head-to-head vs arete 0.2 (historical verified numbers on same papers)
    arete_cmp = [
        {"paper_id": "en_insects_megachilidae_nakhchivan_2025", "arete_f1": 0.000, "arete_tokens": 32092, "note": "arete_dev_v1"},
        {"paper_id": "en_insects_melandryidae_leigong_2025", "arete_f1": 1.000, "arete_tokens": 19685, "note": "holdout_eval_v1"},
        {"paper_id": "en_isopods_brazil_caves_2024", "arete_f1": 1.000, "arete_tokens": 22437, "note": "holdout_eval_v1"},
        {"paper_id": "holzapfelae", "arete_f1": 0.759, "arete_tokens": None, "note": "human_external_v1"},
        {"paper_id": "es_scorpions_centruroides_2025", "arete_f1": None, "arete_tokens": None, "note": "crashed: not mostly in English"},
    ]
    arete_en_tok_total = 32092 + 19685 + 22437
    pa_en_tok_total = sum(by_id[p]["tokens"] for p in (
        "en_insects_megachilidae_nakhchivan_2025",
        "en_insects_melandryidae_leigong_2025",
        "en_isopods_brazil_caves_2024",
    ))
    tok_reduction_pct = round((1.0 - pa_en_tok_total / arete_en_tok_total) * 100.0, 1) if arete_en_tok_total else 0.0

    # Gate checks (G3–G7 computed directly; G1/G2/G8 populated from run context)
    g3_pass = (
        oa_agg["f1"] >= 0.80
        and oa_agg["precision"] >= 0.85
        and (oa_agg["mean_err_km"] is not None and oa_agg["mean_err_km"] <= 0.05)
        and (oa_agg["grounding"] is not None and oa_agg["grounding"] >= 0.99)
        and agg(oa_neg)["fp"] == 0
        and agg(oa_neg)["tokens"] == 0
    )
    g4_pass = (
        clean_agg["f1"] >= 0.88
        and by_id["en_insects_megachilidae_nakhchivan_2025"]["f1"] >= 0.85
        and by_id["es_scorpions_centruroides_2025"]["f1"] >= 0.80
        and by_id["en_insects_melandryidae_leigong_2025"]["f1"] == 1.0
        and by_id["en_isopods_brazil_caves_2024"]["f1"] == 1.0
    )
    g5_pass = (
        h_raw["f1"] >= 0.76
        and h_rev["f1"] >= 0.85
        and h_raw["precision"] == 1.0
    )
    g6_pass = neg_agg["fp"] == 0 and neg_agg["calls"] == 0 and neg_agg["tokens"] == 0
    g7_pass = (
        tok_reduction_pct >= 70.0
        and by_id["es_scorpions_centruroides_2025"]["error"] is None
        and by_id["en_insects_megachilidae_nakhchivan_2025"]["f1"] > 0.0
    )

    # FN cause breakdown
    fn_causes: dict[str, int] = defaultdict(int)
    for r in results:
        for fn in r.get("fns", []):
            fn_causes[fn["cause"]] += 1

    summary = {
        "run_dir": rel_run_dir,
        "model": "step-canvas-internal",
        "provider": "air-outer",
        "distance_threshold_km": DIST_KM,
        "suites": {
            "oa_expanded_v1": oa_agg,
            "oa_expanded_v1_by_group": {
                g: agg([r for r in oa_rows if r["group"] == g])
                for g in ("plants", "fungi", "vertebrates_marine", "negative_controls")
            },
            "clean_final_v1": clean_agg,
            "holzapfelae_raw": h_raw,
            "holzapfelae_reviewed": h_rev,
            "all_negative_controls": neg_agg,
            "overall_20_files": all_agg,
        },
        "before_oa_expanded_v1": prev_oa,
        "arete_token_comparison": {
            "arete_3_en_papers_tokens": arete_en_tok_total,
            "point_agent_3_en_papers_tokens": pa_en_tok_total,
            "token_reduction_pct": tok_reduction_pct,
            "papers": arete_cmp,
        },
        "gates": {
            "G3_oa_expanded_v1": g3_pass,
            "G4_clean_final_v1": g4_pass,
            "G5_holzapfelae": g5_pass,
            "G6_negative_controls_6": g6_pass,
            "G7_vs_arete": g7_pass,
        },
        "fn_causes": dict(sorted(fn_causes.items(), key=lambda kv: (-kv[1], kv[0]))),
        "papers": results,
    }
    (OUT_DIR / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    # Write README.md
    lines = [
        f"# MEE Unified Evaluation (`{RUN_DIR.name}`) — `occsift points` (`step-canvas-internal`)",
        "",
        "- **Engine:** `occsift points` (`PointAgent` after 5 universal root-cause fixes)",
        "- **Provider / Model:** `air-outer` / `step-canvas-internal` (`--max-calls 8 --max-tokens 1024 --max-retries 1 --max-reads 2`)",
        f"- **Evaluation:** `distance_threshold_km = {DIST_KM}`, `deduplicate_predictions = True`",
        "",
        "## Acceptance Gate Scorecard (G3–G7)",
        "",
        "| Gate | Target | Actual | Status |",
        "|---|---|---|---|",
        f"| **G3 (`oa_expanded_v1`, 12 CC-BY XMLs)** | F1≥0.80, P≥0.85, Err≤0.05 km, Ground≥0.99, Neg 0 FP/tok | F1={oa_agg['f1']:.3f} (was {prev_oa['f1']:.3f}), P={oa_agg['precision']:.3f}, Err={oa_agg['mean_err_km']}, Ground={oa_agg['grounding']} | {'PASS' if g3_pass else 'FAIL'} |",
        f"| **G4 (`clean_final_v1`, 4 PDFs EN+ES)** | Micro-F1≥0.88, Megachil≥0.85, Scorp≥0.80, Meland/Iso=1.000 | Micro-F1={clean_agg['f1']:.3f}, Megachil={by_id['en_insects_megachilidae_nakhchivan_2025']['f1']:.3f}, Scorp={by_id['es_scorpions_centruroides_2025']['f1']:.3f}, Meland={by_id['en_insects_melandryidae_leigong_2025']['f1']:.3f}, Iso={by_id['en_isopods_brazil_caves_2024']['f1']:.3f} | {'PASS' if g4_pass else 'FAIL'} |",
        f"| **G5 (`holzapfelae` external human GT)** | Raw F1≥0.76, Rev F1≥0.85, P=1.000 | Raw F1={h_raw['f1']:.3f}, Rev F1={h_rev['f1']:.3f}, P={h_raw['precision']:.3f} | {'PASS' if g5_pass else 'FAIL'} |",
        f"| **G6 (All 6 Negative Controls)** | 0 FP / 0 calls / 0 tokens | FP={neg_agg['fp']}, calls={neg_agg['calls']}, tokens={neg_agg['tokens']} | {'PASS' if g6_pass else 'FAIL'} |",
        f"| **G7 (vs `arete 0.2`)** | Higher F1, ≥70% fewer tokens, ES no crash | Token reduction={tok_reduction_pct}% ({pa_en_tok_total} vs {arete_en_tok_total}), ES err={by_id['es_scorpions_centruroides_2025']['error']} | {'PASS' if g7_pass else 'FAIL'} |",
        "",
        "## Suite Summary",
        "",
        "| Suite | Papers | GT | Pred | TP | FP | FN | Precision | Recall | F1 | MeanErr (km) | Grounding | Mentions | Review | Calls | Tokens |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for label, s in [
        ("`oa_expanded_v1` (before v1)", prev_oa),
        (f"`oa_expanded_v1` ({run_label})", oa_agg),
        (f"`clean_final_v1` ({run_label})", clean_agg),
        (f"`holzapfelae` raw ({run_label})", h_raw),
        (f"`holzapfelae` reviewed ({run_label})", h_rev),
        (f"All 6 Negative Controls ({run_label})", neg_agg),
        (f"**Overall 20 Files ({run_label})**", all_agg),
    ]:
        if not s:
            continue
        me = f"{s['mean_err_km']:.4f}" if s.get("mean_err_km") is not None else "—"
        gr = f"{s['grounding']:.3f}" if s.get("grounding") is not None else "—"
        pcount = s.get("papers", 1)
        lines.append(
            f"| {label} | {pcount} | {s['gt']} | {s['pred_dedup']} | {s['tp']} | {s['fp']} | {s['fn']} | "
            f"{s['precision']:.3f} | {s['recall']:.3f} | {s['f1']:.3f} | {me} | {gr} | {s['mentions']} | {s['review']} | {s['calls']} | {s['tokens']} |"
        )

    lines += [
        "",
        "## `oa_expanded_v1` by Kingdom",
        "",
        "| Group | Papers | GT | Pred | TP | FP | FN | Precision | Recall | F1 | MeanErr (km) | Grounding | Review | Tokens |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for g in ("plants", "fungi", "vertebrates_marine", "negative_controls"):
        s = summary["suites"]["oa_expanded_v1_by_group"][g]
        me = f"{s['mean_err_km']:.4f}" if s.get("mean_err_km") is not None else "—"
        gr = f"{s['grounding']:.3f}" if s.get("grounding") is not None else "—"
        lines.append(
            f"| {g} | {s['papers']} | {s['gt']} | {s['pred_dedup']} | {s['tp']} | {s['fp']} | {s['fn']} | "
            f"{s['precision']:.3f} | {s['recall']:.3f} | {s['f1']:.3f} | {me} | {gr} | {s['review']} | {s['tokens']} |"
        )

    lines += [
        "",
        "## Per-Paper Breakdown (All 20 Files)",
        "",
        "| Suite | Group | paper_id | GT | Pred | TP | FP | FN | P | R | F1 | Mentions | Review | Calls | Tokens | Error |",
        "|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|",
    ]
    for r in results:
        lines.append(
            f"| `{r['suite']}` | {r['group']} | `{r['paper_id']}` | {r['gt']} | {r['pred_dedup']} | {r['tp']} | {r['fp']} | {r['fn']} | "
            f"{r['precision']:.3f} | {r['recall']:.3f} | {r['f1']:.3f} | {r['mentions']} | {r['review']} | {r['calls']} | {r['tokens']} | {r.get('error') or '—'} |"
        )

    lines += ["", "## Remaining Errors", "", "### FN Causes", ""]
    if fn_causes:
        for k, v in summary["fn_causes"].items():
            lines.append(f"- `{k}`: **{v}**")
    else:
        lines.append("- None (0 FN)")

    lines += ["", "### Paper FP / FN Details", ""]
    for r in results:
        if r.get("fps") or r.get("fns"):
            lines.append(f"- **`{r['paper_id']}`** ({r['suite']}):")
            for fp in r.get("fps", []):
                lines.append(f"  - FP: *{fp['scientificName']}* ({fp['lat']}, {fp['lon']})")
            for fn in r.get("fns", []):
                lines.append(f"  - FN `{fn['cause']}`: *{fn['scientificName']}* ({fn['lat']}, {fn['lon']})")

    (OUT_DIR / "README.md").write_text("\n".join(lines), encoding="utf-8")
    print(f"=== GATES ===")
    for k, v in summary["gates"].items():
        print(f"  {k}: {'PASS' if v else 'FAIL'}")
    print(f"oa_expanded_v1: TP={oa_agg['tp']} FP={oa_agg['fp']} FN={oa_agg['fn']} P={oa_agg['precision']:.3f} R={oa_agg['recall']:.3f} F1={oa_agg['f1']:.3f} (was {prev_oa['f1']:.3f})")
    print(f"clean_final_v1: TP={clean_agg['tp']} FP={clean_agg['fp']} FN={clean_agg['fn']} P={clean_agg['precision']:.3f} R={clean_agg['recall']:.3f} F1={clean_agg['f1']:.3f}")
    print(f"holzapfelae: raw F1={h_raw['f1']:.3f} P={h_raw['precision']:.3f} | rev F1={h_rev['f1']:.3f}")
    print(f"neg_controls (6): FP={neg_agg['fp']} calls={neg_agg['calls']} tokens={neg_agg['tokens']}")
    print(f"token reduction vs arete (3 EN): {tok_reduction_pct}%")
    print(f"FN causes: {dict(fn_causes)}")
    print(f"wrote: {OUT_DIR / 'README.md'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
