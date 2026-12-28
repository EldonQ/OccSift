"""Evaluate oa_corpus_100_step_v1..v4 progression on blind/diagnostic splits:
final_test_20, final_blind_20, and final_blind_20_b.
"""

from __future__ import annotations

import argparse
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
DEFAULT_RUNS_ROOT = ROOT / "benchmarks" / "runs"
DIST_KM = 1.0

RUN_SPECS: list[tuple[str, str, str]] = [
    ("v1_pre_fix", "oa_corpus_100_step_v1", "pre-fix"),
    ("v2_phase1_4d0f210", "oa_corpus_100_step_v2", "Phase 1 `4d0f210`"),
    ("v3_phase2b_5bf5736", "oa_corpus_100_step_v3", "Phase 2b `5bf5736`"),
    ("v4_phase2c_af827cb", "oa_corpus_100_step_v4", "Phase 2c `af827cb`"),
]

SPLIT_CONFIGS: dict[str, dict[str, Any]] = {
    "final_test_20": {
        "title": "Final Test Evaluation (`final_test_20`: Frozen `4d0f210` Blind → `v4` Diagnostic)",
        "pre_registered_split_commit": None,
        "frozen_commit": "4d0f210",
        "blind_key": "v2_phase1_4d0f210",
    },
    "final_blind_20": {
        "title": "Blind Evaluation (`final_blind_20`: Frozen Phase 2b `5bf5736` → Phase 2c Diagnostic)",
        "pre_registered_split_commit": "53d7ca5",
        "frozen_commit": "5bf5736",
        "blind_key": "v3_phase2b_5bf5736",
    },
    "final_blind_20_b": {
        "title": "Strictly Leak-Free Blind Evaluation (`final_blind_20_b`, Frozen Phase 2c `af827cb`)",
        "pre_registered_split_commit": "1f06ed5",
        "frozen_commit": "af827cb",
        "blind_key": "v4_phase2c_af827cb",
    },
}


def eval_run(gt_dir: Path, run_dir: Path, manifest_map: dict[str, dict[str, str]]) -> dict[str, Any]:
    gt_csvs = sorted(gt_dir.glob("*.csv"))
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


def evaluate_split(
    split_name: str,
    manifest_map: dict[str, dict[str, str]],
    runs_root: Path,
    out_root: Path,
) -> int:
    cfg = SPLIT_CONFIGS[split_name]
    gt_dir = CORPUS_DIR / split_name / "ground_truth"
    out_dir = out_root / f"{split_name}_eval"
    out_dir.mkdir(parents=True, exist_ok=True)

    evaluated: list[tuple[str, str, str, dict[str, Any]]] = []
    summary: dict[str, Any] = {
        "split": split_name,
        "distance_threshold_km": DIST_KM,
        "frozen_commit": cfg["frozen_commit"],
    }
    if cfg["pre_registered_split_commit"]:
        summary["pre_registered_split_commit"] = cfg["pre_registered_split_commit"]

    for key, run_name, label in RUN_SPECS:
        run_dir = runs_root / run_name
        if not run_dir.is_dir():
            continue
        res = eval_run(gt_dir, run_dir, manifest_map)
        summary[key] = res
        evaluated.append((key, run_name, label, res))

    if not evaluated:
        print(f"FAIL: no runs found under {runs_root} for {split_name}")
        return 1

    (out_dir / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    focus_key, focus_run_name, focus_label, focus = evaluated[-1]
    prev_res = evaluated[-2][3] if len(evaluated) >= 2 else None

    lines = [
        f"# {cfg['title']}",
        "",
    ]
    if cfg["pre_registered_split_commit"]:
        lines.append(f"- **Pre-registration:** `splits.json` commit `{cfg['pre_registered_split_commit']}`.")
    lines += [
        f"- **Frozen blind commit:** `{cfg['frozen_commit']}`.",
        f"- **Evaluation:** `distance_threshold_km = {DIST_KM}`, `deduplicate_predictions = True`.",
        "",
        "## Headline Comparison",
        "",
        "| Run | Papers | GT | Pred | TP | FP | FN | Precision | Recall | F1 | MeanErr (km) | Grounding | Review | Tokens |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for key, run_name, label, res in evaluated:
        o = res["overall"]
        role = "frozen blind" if key == cfg["blind_key"] else label
        row = (
            f"| `{run_name}` ({role}) | {o['papers']} | {o['gt']} | {o['pred']} | {o['tp']} | {o['fp']} | {o['fn']} | "
            f"{o['precision']:.3f} | {o['recall']:.3f} | {o['f1']:.3f} | {o['mean_err_km']} | {o['grounding']} | "
            f"{o['review']} | {o['tokens']:,} |"
        )
        lines.append(row)

    f1_cols = " | ".join(f"{res['run_name'].split('_')[-1]} F1" for _, _, _, res in evaluated[:-1])
    sep_cols = " | ".join("---:" for _ in evaluated[:-1])
    header_prefix = f"{f1_cols} | " if f1_cols else ""
    sep_prefix = f"{sep_cols} | " if sep_cols else ""

    lines += [
        "",
        f"## By Stratum (Focus: `{focus_run_name}`)",
        "",
        f"| Stratum | Papers | GT | {header_prefix}P | R | F1 | Δ prev | Review |",
        f"|---|---:|---:|{sep_prefix}---:|---:|---:|---:|---:|",
    ]
    for st in sorted(focus["by_stratum"]):
        sf = focus["by_stratum"][st]
        prev_vals = " | ".join(f"{res['by_stratum'][st]['f1']:.3f}" for _, _, _, res in evaluated[:-1])
        val_prefix = f"{prev_vals} | " if prev_vals else ""
        delta = f"{sf['f1'] - prev_res['by_stratum'][st]['f1']:+.3f}" if prev_res else "—"
        lines.append(f"| `{st}` | {sf['papers']} | {sf['gt']} | {val_prefix}{sf['precision']:.3f} | {sf['recall']:.3f} | {sf['f1']:.3f} | {delta} | {sf['review']} |")

    lines += [
        "",
        f"## By Journal (Focus: `{focus_run_name}`)",
        "",
        f"| Journal | Papers | GT | {header_prefix}P | R | F1 | Δ prev |",
        f"|---|---:|---:|{sep_prefix}---:|---:|---:|---:|",
    ]
    for jn in sorted(focus["by_journal"]):
        jf = focus["by_journal"][jn]
        prev_vals = " | ".join(f"{res['by_journal'][jn]['f1']:.3f}" for _, _, _, res in evaluated[:-1])
        val_prefix = f"{prev_vals} | " if prev_vals else ""
        delta = f"{jf['f1'] - prev_res['by_journal'][jn]['f1']:+.3f}" if prev_res else "—"
        lines.append(f"| {jn} | {jf['papers']} | {jf['gt']} | {val_prefix}{jf['precision']:.3f} | {jf['recall']:.3f} | {jf['f1']:.3f} | {delta} |")

    lines += [
        "",
        f"## Per-Paper Breakdown (`{focus_run_name}`, {focus_label})",
        "",
        "| paper_id | stratum | journal | GT | Pred | TP | FP | FN | P | R | F1 | Review | Tokens |",
        "|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for r in focus["papers"]:
        lines.append(f"| `{r['paper_id']}` | `{r['stratum']}` | {r['journal']} | {r['gt']} | {r['pred']} | {r['tp']} | {r['fp']} | {r['fn']} | {r['precision']:.3f} | {r['recall']:.3f} | {r['f1']:.3f} | {r['review']} | {r['tokens']:,} |")

    lines += ["", f"## Remaining Error Taxonomy (`{focus_run_name}`)", "", f"- FN causes: `{focus['fn_causes']}`", ""]
    for r in focus["papers"]:
        if r["fps"] or r["fns"]:
            lines.append(f"- **`{r['paper_id']}`** ({r['journal']}):")
            for fp in r["fps"]:
                lines.append(f"  - FP: *{fp['scientificName']}* ({fp['lat']}, {fp['lon']})")
            for fn in r["fns"]:
                lines.append(f"  - FN `{fn['cause']}`: *{fn['scientificName']}* ({fn['lat']}, {fn['lon']})")

    (out_dir / "README.md").write_text("\n".join(lines) + "\n", encoding="utf-8")

    print(f"=== {split_name} ===")
    for _, run_name, _, res in evaluated:
        o = res["overall"]
        print(
            f"  {run_name}: TP={o['tp']} FP={o['fp']} FN={o['fn']} "
            f"P={o['precision']:.3f} R={o['recall']:.3f} F1={o['f1']:.3f} "
            f"err={o['mean_err_km']} km ground={o['grounding']} rev={o['review']} tok={o['tokens']:,}"
        )
    print(f"  {focus_run_name} FN causes: {focus['fn_causes']}")
    print(f"  wrote: {out_dir / 'README.md'}")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--split",
        choices=["all", *SPLIT_CONFIGS.keys()],
        default="all",
        help="Split to evaluate (default: all).",
    )
    parser.add_argument("--runs-root", type=Path, default=DEFAULT_RUNS_ROOT)
    parser.add_argument("--out-root", type=Path, default=DEFAULT_RUNS_ROOT)
    args = parser.parse_args()

    with MANIFEST_PATH.open("r", encoding="utf-8-sig", newline="") as fh:
        manifest_map = {r["paper_id"]: r for r in csv.DictReader(fh)}

    splits = list(SPLIT_CONFIGS.keys()) if args.split == "all" else [args.split]
    rc = 0
    for split_name in splits:
        rc |= evaluate_split(split_name, manifest_map, args.runs_root.resolve(), args.out_root.resolve())
    return rc


if __name__ == "__main__":
    raise SystemExit(main())
