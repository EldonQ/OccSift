"""Evaluate oa_corpus_100_step_v1 (pre-fix), oa_corpus_100_step_v2 (frozen 4d0f210),
and oa_corpus_100_step_v3 (frozen Phase 2b 5bf5736) on the strictly untouched blind split
benchmarks/oa_corpus_100/final_blind_20/.
"""

from __future__ import annotations

import csv
import json
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

from occsift.evaluate import (  # noqa: E402
    _deduplicate_records,
    _norm_species,
    evaluate_extractions,
    load_ground_truth_csv,
    load_predicted_records,
)
from occsift.geo.coords import haversine_km  # noqa: E402

CORPUS_DIR = ROOT / "benchmarks" / "oa_corpus_100"
MANIFEST_PATH = CORPUS_DIR / "manifest.csv"
GT_DIR = CORPUS_DIR / "final_blind_20" / "ground_truth"
OUT_DIR = ROOT / "benchmarks" / "runs" / "final_blind_20_eval"
DIST_KM = 1.0


def eval_run(run_dir: Path, manifest_map: dict[str, dict[str, str]]) -> dict[str, Any]:
    gt_csvs = sorted(GT_DIR.glob("*.csv"))
    rows: list[dict[str, Any]] = []
    by_stratum: dict[str, list[dict[str, Any]]] = defaultdict(list)
    by_journal: dict[str, list[dict[str, Any]]] = defaultdict(list)
    fn_causes: dict[str, int] = defaultdict(int)

    for gcsv in gt_csvs:
        pid = gcsv.stem
        m = manifest_map[pid]
        pdir = run_dir / pid
        occ_path = pdir / "occurrences.json"
        pts_path = pdir / "points.json"
        preds = load_predicted_records(occ_path) if occ_path.is_file() else []
        pts = json.loads(pts_path.read_text(encoding="utf-8")) if pts_path.is_file() else {}
        ev = evaluate_extractions(preds, gcsv, distance_threshold_km=DIST_KM, deduplicate_predictions=True)
        gt_items = load_ground_truth_csv(gcsv)
        pred_dedup = _deduplicate_records(preds)

        used: set[int] = set()
        fps, fns = [], []
        for rec in pred_dedup:
            ps = _norm_species(rec.scientific_name)
            bi, bd = None, 1e9
            for i, gt in enumerate(gt_items):
                if i in used or _norm_species(gt.scientific_name) != ps:
                    continue
                if None in (rec.decimal_latitude, rec.decimal_longitude, gt.decimal_latitude, gt.decimal_longitude):
                    continue
                d = haversine_km(rec.decimal_latitude, rec.decimal_longitude, gt.decimal_latitude, gt.decimal_longitude)
                if d <= DIST_KM and d < bd:
                    bi, bd = i, d
            if bi is not None:
                used.add(bi)
            else:
                fps.append({"scientificName": rec.scientific_name, "lat": rec.decimal_latitude, "lon": rec.decimal_longitude})

        for i, gt in enumerate(gt_items):
            if i not in used:
                cause = "scanner_missed_coord"
                if gt.decimal_latitude is not None and gt.decimal_longitude is not None:
                    hits = [
                        p for p in pts.get("points", [])
                        if p.get("lat") is not None and p.get("lon") is not None
                        and haversine_km(gt.decimal_latitude, gt.decimal_longitude, float(p["lat"]), float(p["lon"])) <= DIST_KM
                    ]
                    if hits:
                        st_list = [p.get("status") for p in hits]
                        rs_list = [p.get("reason") for p in hits]
                        if "linked" in st_list:
                            cause = "wrong_or_missing_cooccurring_species"
                        elif "excluded" in st_list:
                            cause = f"agent_excluded({rs_list[st_list.index('excluded')]})"
                        else:
                            cause = f"review({rs_list[0]})"
                fn_causes[cause] += 1
                fns.append({"scientificName": gt.scientific_name, "lat": gt.decimal_latitude, "lon": gt.decimal_longitude, "cause": cause})

        entry = {
            "paper_id": pid, "stratum": m["stratum"], "journal": m["journal"],
            "gt": ev.n_ground_truth, "pred": ev.n_predicted, "tp": ev.true_positives,
            "fp": ev.false_positives, "fn": ev.false_negatives,
            "precision": round(ev.precision, 4), "recall": round(ev.recall, 4), "f1": round(ev.f1, 4),
            "mean_err_km": round(ev.mean_geo_error_km, 4) if ev.mean_geo_error_km is not None else None,
            "grounding": round(ev.grounding_rate, 4) if ev.n_predicted > 0 else None,
            "review": sum(1 for p in pts.get("points", []) if p.get("status") == "review"),
            "calls": int(pts.get("calls", 0)),
            "tokens": int(pts.get("total_tokens", 0) or 0),
            "error": pts.get("error"),
            "fps": fps, "fns": fns,
        }
        rows.append(entry)
        by_stratum[m["stratum"]].append(entry)
        by_journal[m["journal"]].append(entry)

    def agg(items: list[dict[str, Any]]) -> dict[str, Any]:
        tp = sum(x["tp"] for x in items); fp = sum(x["fp"] for x in items); fn = sum(x["fn"] for x in items)
        p = tp / (tp + fp) if (tp + fp) else (1.0 if fn == 0 else 0.0)
        r = tp / (tp + fn) if (tp + fn) else (1.0 if fp == 0 else 0.0)
        f1 = (2 * p * r / (p + r)) if (p + r) else (1.0 if (tp == 0 and fp == 0 and fn == 0) else 0.0)
        ew = [(x["mean_err_km"], x["tp"]) for x in items if x["mean_err_km"] is not None and x["tp"] > 0]
        gw = [(x["grounding"], x["pred"]) for x in items if x["grounding"] is not None and x["pred"] > 0]
        return {
            "papers": len(items), "gt": sum(x["gt"] for x in items), "pred": sum(x["pred"] for x in items),
            "tp": tp, "fp": fp, "fn": fn,
            "precision": round(p, 4), "recall": round(r, 4), "f1": round(f1, 4),
            "mean_err_km": round(sum(v * w for v, w in ew) / sum(w for _, w in ew), 4) if ew else None,
            "grounding": round(sum(v * w for v, w in gw) / sum(w for _, w in gw), 4) if gw else None,
            "review": sum(x["review"] for x in items),
            "tokens": sum(x["tokens"] for x in items),
            "calls": sum(x["calls"] for x in items),
        }

    return {
        "run_name": run_dir.name,
        "overall": agg(rows),
        "by_stratum": {k: agg(v) for k, v in sorted(by_stratum.items())},
        "by_journal": {k: agg(v) for k, v in sorted(by_journal.items())},
        "fn_causes": dict(sorted(fn_causes.items(), key=lambda kv: (-kv[1], kv[0]))),
        "papers": rows,
    }


def main() -> int:
    import argparse

    parser = argparse.ArgumentParser()
    parser.add_argument("--v4-dir", type=Path, default=None, help="Optional Phase 2c run directory.")
    args = parser.parse_args()

    with MANIFEST_PATH.open("r", encoding="utf-8-sig", newline="") as fh:
        manifest_map = {r["paper_id"]: r for r in csv.DictReader(fh)}
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    v1 = eval_run(ROOT / "benchmarks" / "runs" / "oa_corpus_100_step_v1", manifest_map)
    v2 = eval_run(ROOT / "benchmarks" / "runs" / "oa_corpus_100_step_v2", manifest_map)
    v3 = eval_run(ROOT / "benchmarks" / "runs" / "oa_corpus_100_step_v3", manifest_map)
    v4 = eval_run(args.v4_dir, manifest_map) if args.v4_dir is not None and args.v4_dir.is_dir() else None

    summary: dict[str, Any] = {
        "distance_threshold_km": DIST_KM,
        "pre_registered_split_commit": "53d7ca5",
        "frozen_commit": "5bf5736",
        "v1_pre_fix": v1,
        "v2_phase1_4d0f210": v2,
        "v3_phase2b_frozen_5bf5736": v3,
    }
    if v4 is not None:
        summary["v4_phase2c_af827cb"] = v4
    (OUT_DIR / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    o1, o2, o3 = v1["overall"], v2["overall"], v3["overall"]
    lines = [
        "# Blind Evaluation (`final_blind_20`: Frozen Phase 2b `5bf5736` → Phase 2c Diagnostic)",
        "",
        "- **Pre-registration:** `splits.json` commit `53d7ca5` (before any Phase 2b `src/` edits).",
        "- **Frozen blind baseline:** `oa_corpus_100_step_v3` at commit `5bf5736`.",
        f"- **Evaluation:** `distance_threshold_km = {DIST_KM}`, `deduplicate_predictions = True`.",
        "",
        "## Headline Comparison",
        "",
        "| Run | Papers | GT | Pred | TP | FP | FN | Precision | Recall | F1 | MeanErr (km) | Grounding | Review | Tokens |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
        f"| `oa_corpus_100_step_v1` (pre-fix) | {o1['papers']} | {o1['gt']} | {o1['pred']} | {o1['tp']} | {o1['fp']} | {o1['fn']} | {o1['precision']:.3f} | {o1['recall']:.3f} | {o1['f1']:.3f} | {o1['mean_err_km']} | {o1['grounding']} | {o1['review']} | {o1['tokens']:,} |",
        f"| `oa_corpus_100_step_v2` (Phase 1 `4d0f210`) | {o2['papers']} | {o2['gt']} | {o2['pred']} | {o2['tp']} | {o2['fp']} | {o2['fn']} | {o2['precision']:.3f} | {o2['recall']:.3f} | {o2['f1']:.3f} | {o2['mean_err_km']} | {o2['grounding']} | {o2['review']} | {o2['tokens']:,} |",
        f"| `oa_corpus_100_step_v3` (frozen blind `5bf5736`) | {o3['papers']} | {o3['gt']} | {o3['pred']} | {o3['tp']} | {o3['fp']} | {o3['fn']} | {o3['precision']:.3f} | {o3['recall']:.3f} | {o3['f1']:.3f} | {o3['mean_err_km']} | {o3['grounding']} | {o3['review']} | {o3['tokens']:,} |",
    ]
    focus = v3
    focus_label = "`v3` Frozen Blind `5bf5736`"
    if v4 is not None:
        o4 = v4["overall"]
        lines.append(
            f"| **`oa_corpus_100_step_v4` (Phase 2c `af827cb`, diagnostic)** | **{o4['papers']}** | **{o4['gt']}** | **{o4['pred']}** | **{o4['tp']}** | **{o4['fp']}** | **{o4['fn']}** | **{o4['precision']:.3f}** | **{o4['recall']:.3f}** | **{o4['f1']:.3f}** | **{o4['mean_err_km']}** | **{o4['grounding']}** | **{o4['review']}** | **{o4['tokens']:,}** |"
        )
        focus = v4
        focus_label = "`v4` Phase 2c `af827cb`"

    lines += ["", f"## By Stratum ({focus_label})", "", "| Stratum | Papers | GT | v1 F1 | v2 F1 | v3 F1 | P | R | F1 | Review |", "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|"]
    for st in sorted(focus["by_stratum"]):
        s1, s2, s3, sf = v1["by_stratum"][st], v2["by_stratum"][st], v3["by_stratum"][st], focus["by_stratum"][st]
        lines.append(f"| `{st}` | {sf['papers']} | {sf['gt']} | {s1['f1']:.3f} | {s2['f1']:.3f} | {s3['f1']:.3f} | {sf['precision']:.3f} | {sf['recall']:.3f} | {sf['f1']:.3f} | {sf['review']} |")

    lines += ["", f"## By Journal ({focus_label})", "", "| Journal | Papers | GT | v1 F1 | v2 F1 | v3 F1 | P | R | F1 |", "|---|---:|---:|---:|---:|---:|---:|---:|---:|"]
    for jn in sorted(focus["by_journal"]):
        j1, j2, j3, jf = v1["by_journal"][jn], v2["by_journal"][jn], v3["by_journal"][jn], focus["by_journal"][jn]
        lines.append(f"| {jn} | {jf['papers']} | {jf['gt']} | {j1['f1']:.3f} | {j2['f1']:.3f} | {j3['f1']:.3f} | {jf['precision']:.3f} | {jf['recall']:.3f} | {jf['f1']:.3f} |")

    lines += ["", f"## Per-Paper Breakdown ({focus_label})", "", "| paper_id | stratum | journal | GT | Pred | TP | FP | FN | P | R | F1 | Review | Tokens |", "|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|"]
    for r in focus["papers"]:
        lines.append(f"| `{r['paper_id']}` | `{r['stratum']}` | {r['journal']} | {r['gt']} | {r['pred']} | {r['tp']} | {r['fp']} | {r['fn']} | {r['precision']:.3f} | {r['recall']:.3f} | {r['f1']:.3f} | {r['review']} | {r['tokens']:,} |")

    lines += ["", f"## Remaining Error Taxonomy ({focus_label})", "", f"- FN causes: `{focus['fn_causes']}`", ""]
    for r in focus["papers"]:
        if r["fps"] or r["fns"]:
            lines.append(f"- **`{r['paper_id']}`** ({r['journal']}):")
            for fp in r["fps"]:
                lines.append(f"  - FP: *{fp['scientificName']}* ({fp['lat']}, {fp['lon']})")
            for fn in r["fns"]:
                lines.append(f"  - FN `{fn['cause']}`: *{fn['scientificName']}* ({fn['lat']}, {fn['lon']})")

    (OUT_DIR / "README.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"FINAL_BLIND_20 v3 (frozen 5bf5736): TP={o3['tp']} FP={o3['fp']} FN={o3['fn']} F1={o3['f1']:.3f}")
    if v4 is not None:
        o4 = v4["overall"]
        print(f"FINAL_BLIND_20 v4 (Phase 2c af827cb): TP={o4['tp']} FP={o4['fp']} FN={o4['fn']} P={o4['precision']:.3f} R={o4['recall']:.3f} F1={o4['f1']:.3f} err={o4['mean_err_km']} km rev={o4['review']} tok={o4['tokens']:,}")
        print(f"v4 FN causes: {v4['fn_causes']}")
    print(f"wrote: {OUT_DIR / 'README.md'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
