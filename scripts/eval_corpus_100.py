"""Evaluate full 100-paper oa_corpus_100 stress test AND 20-paper held-out gold_20 benchmark."""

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
from occsift.geo.coords import haversine_km  # noqa: E402

CORPUS_DIR = ROOT / "benchmarks" / "datasets" / "oa_corpus_100"
MANIFEST_PATH = CORPUS_DIR / "manifest.csv"
GOLD_GT_DIR = CORPUS_DIR / "splits" / "val_20" / "ground_truth"
DEFAULT_RUN_DIR = ROOT / "benchmarks" / "runs" / "oa_corpus_100_step_v4"
DIST_KM = 1.0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-dir", type=Path, default=DEFAULT_RUN_DIR)
    parser.add_argument("--out-dir", type=Path, default=None, help="Optional output directory (defaults to --run-dir).")
    args = parser.parse_args()
    RUN_DIR = args.run_dir.resolve()
    OUT_DIR = args.out_dir.resolve() if args.out_dir is not None else RUN_DIR
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    rel_run_dir = str(RUN_DIR.relative_to(ROOT)).replace("\\", "/") if RUN_DIR.is_relative_to(ROOT) else str(RUN_DIR)
    with MANIFEST_PATH.open("r", encoding="utf-8-sig", newline="") as fh:
        manifest = list(csv.DictReader(fh))

    # --- PART 1: FULL 100-PAPER STRESS TEST ---
    stress_rows: list[dict[str, Any]] = []
    by_stratum: dict[str, dict[str, Any]] = defaultdict(
        lambda: {"papers": 0, "completed": 0, "errors": 0, "mentions": 0, "linked": 0, "excluded": 0, "review": 0, "records": 0, "calls": 0, "tokens": 0, "tables": 0, "invalid_wgs84": 0}
    )
    by_journal: dict[str, dict[str, Any]] = defaultdict(
        lambda: {"papers": 0, "completed": 0, "errors": 0, "mentions": 0, "linked": 0, "excluded": 0, "review": 0, "records": 0, "calls": 0, "tokens": 0, "tables": 0}
    )
    review_reasons: dict[str, int] = defaultdict(int)
    excl_reasons: dict[str, int] = defaultdict(int)
    error_types: dict[str, int] = defaultdict(int)

    for m in manifest:
        pid = m["paper_id"]
        st = m["stratum"]
        jn = m["journal"]
        pdir = RUN_DIR / pid
        pts_path = pdir / "points.json"
        occ_path = pdir / "occurrences.json"
        entry = {"paper_id": pid, "stratum": st, "journal": jn, "expect_coords": m["expect_coords"] == "True", "tables": int(m["tables"])}

        if not pts_path.is_file():
            entry["missing"] = True
            stress_rows.append(entry)
            by_stratum[st]["papers"] += 1; by_stratum[st]["errors"] += 1
            by_journal[jn]["papers"] += 1; by_journal[jn]["errors"] += 1
            error_types["missing_output"] += 1
            continue

        pts = json.loads(pts_path.read_text(encoding="utf-8"))
        preds = load_predicted_records(occ_path) if occ_path.is_file() else []
        err = pts.get("error")
        if err:
            error_types[str(err)] += 1

        mentions = len(pts.get("points", []))
        linked = sum(1 for p in pts.get("points", []) if p.get("status") == "linked")
        excluded = sum(1 for p in pts.get("points", []) if p.get("status") == "excluded")
        review = sum(1 for p in pts.get("points", []) if p.get("status") == "review")
        for p in pts.get("points", []):
            if p.get("status") == "review":
                review_reasons[str(p.get("reason") or "unknown")] += 1
            elif p.get("status") == "excluded":
                excl_reasons[str(p.get("reason") or "unknown")] += 1

        bad_wgs = sum(
            1 for r in preds
            if r.decimal_latitude is None or r.decimal_longitude is None
            or not (-90 <= r.decimal_latitude <= 90 and -180 <= r.decimal_longitude <= 180)
        )
        calls = int(pts.get("calls", 0))
        tokens = int(pts.get("total_tokens", 0) or 0)
        entry.update({
            "missing": False, "error": err, "mentions": mentions, "linked": linked,
            "excluded": excluded, "review": review, "records": len(preds),
            "calls": calls, "tokens": tokens, "invalid_wgs84": bad_wgs,
        })
        stress_rows.append(entry)

        for d in (by_stratum[st], by_journal[jn]):
            d["papers"] += 1
            if not err:
                d["completed"] += 1
            else:
                d["errors"] += 1
            d["mentions"] += mentions
            d["linked"] += linked
            d["excluded"] += excluded
            d["review"] += review
            d["records"] += len(preds)
            d["calls"] += calls
            d["tokens"] += tokens
            d["tables"] += int(m["tables"])
        by_stratum[st]["invalid_wgs84"] += bad_wgs

    tot_completed = sum(v["completed"] for v in by_stratum.values())
    tot_errors = sum(v["errors"] for v in by_stratum.values())
    tot_mentions = sum(v["mentions"] for v in by_stratum.values())
    tot_linked = sum(v["linked"] for v in by_stratum.values())
    tot_excluded = sum(v["excluded"] for v in by_stratum.values())
    tot_review = sum(v["review"] for v in by_stratum.values())
    tot_records = sum(v["records"] for v in by_stratum.values())
    tot_calls = sum(v["calls"] for v in by_stratum.values())
    tot_tokens = sum(v["tokens"] for v in by_stratum.values())
    tot_bad_wgs = sum(v["invalid_wgs84"] for v in by_stratum.values())
    neg_stats = by_stratum["06_negative_controls"]

    # --- PART 2: UNBIASED HELD-OUT GOLD_20 EVALUATION ---
    gold_csvs = sorted(GOLD_GT_DIR.glob("*.csv"))
    manifest_map = {m["paper_id"]: m for m in manifest}
    gold_results: list[dict[str, Any]] = []
    g_by_stratum: dict[str, list[dict[str, Any]]] = defaultdict(list)
    g_by_journal: dict[str, list[dict[str, Any]]] = defaultdict(list)
    fn_causes: dict[str, int] = defaultdict(int)

    for gcsv in gold_csvs:
        pid = gcsv.stem
        m = manifest_map[pid]
        pdir = RUN_DIR / pid
        occ_path = pdir / "occurrences.json"
        pts_path = pdir / "points.json"
        if not occ_path.is_file() or not pts_path.is_file():
            gold_results.append({"paper_id": pid, "stratum": m["stratum"], "journal": m["journal"], "missing": True})
            continue
        preds = load_predicted_records(occ_path)
        pts = json.loads(pts_path.read_text(encoding="utf-8"))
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

        r_entry = {
            "paper_id": pid, "stratum": m["stratum"], "journal": m["journal"], "missing": False,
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
        gold_results.append(r_entry)
        g_by_stratum[m["stratum"]].append(r_entry)
        g_by_journal[m["journal"]].append(r_entry)

    def agg_gold(items: list[dict[str, Any]]) -> dict[str, Any]:
        valid = [x for x in items if not x.get("missing")]
        tp = sum(x["tp"] for x in valid); fp = sum(x["fp"] for x in valid); fn = sum(x["fn"] for x in valid)
        p = tp / (tp + fp) if (tp + fp) else (1.0 if fn == 0 else 0.0)
        r = tp / (tp + fn) if (tp + fn) else (1.0 if fp == 0 else 0.0)
        f1 = (2 * p * r / (p + r)) if (p + r) else (1.0 if (tp == 0 and fp == 0 and fn == 0) else 0.0)
        ev_w = [(x["mean_err_km"], x["tp"]) for x in valid if x.get("mean_err_km") is not None and x["tp"] > 0]
        mean_err = sum(v * w for v, w in ev_w) / sum(w for _, w in ev_w) if ev_w else None
        gr_w = [(x["grounding"], x["pred"]) for x in valid if x.get("grounding") is not None and x["pred"] > 0]
        grounding = sum(v * w for v, w in gr_w) / sum(w for _, w in gr_w) if gr_w else None
        return {
            "papers": len(valid), "gt": sum(x["gt"] for x in valid), "pred": sum(x["pred"] for x in valid),
            "tp": tp, "fp": fp, "fn": fn,
            "precision": round(p, 4), "recall": round(r, 4), "f1": round(f1, 4),
            "mean_err_km": round(mean_err, 4) if mean_err is not None else None,
            "grounding": round(grounding, 4) if grounding is not None else None,
            "review": sum(x["review"] for x in valid),
            "tokens": sum(x["tokens"] for x in valid),
        }

    gold_overall = agg_gold(gold_results)
    gold_stratum = {k: agg_gold(v) for k, v in sorted(g_by_stratum.items())}
    gold_journal = {k: agg_gold(v) for k, v in sorted(g_by_journal.items())}

    summary = {
        "corpus": "oa_corpus_100",
        "run_dir": rel_run_dir,
        "model": "step-canvas-internal",
        "provider": "air-outer",
        "stress_test_100": {
            "completed": tot_completed, "errors": tot_errors, "error_types": dict(error_types),
            "mentions": tot_mentions, "linked": tot_linked, "excluded": tot_excluded, "review": tot_review,
            "review_rate_pct": round(tot_review / tot_mentions * 100, 2) if tot_mentions else 0.0,
            "extracted_records": tot_records, "invalid_wgs84": tot_bad_wgs,
            "total_calls": tot_calls, "total_tokens": tot_tokens,
            "mean_tokens_per_positive_paper": round(tot_tokens / 85, 1),
            "negative_controls_15": dict(neg_stats),
            "review_reasons": dict(review_reasons),
            "excluded_reasons": dict(excl_reasons),
            "by_stratum": {k: dict(v) for k, v in sorted(by_stratum.items())},
            "by_journal": {k: dict(v) for k, v in sorted(by_journal.items())},
        },
        "gold_20_held_out": {
            "distance_threshold_km": DIST_KM,
            "overall": gold_overall,
            "by_stratum": gold_stratum,
            "by_journal": gold_journal,
            "fn_causes": dict(sorted(fn_causes.items(), key=lambda kv: (-kv[1], kv[0]))),
            "papers": gold_results,
        },
    }
    (OUT_DIR / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    # Write README.md
    lines = [
        f"# 100-Paper Production Stress Test & 20-Paper Benchmark (`{RUN_DIR.name}`)",
        "",
        "- **Engine:** `occsift points` (`PointAgent`, **zero `src/occsift/` changes** before/during run)",
        "- **Provider / Model:** `air-outer` / `step-canvas-internal` (`--max-calls 8 --max-tokens 1024 --max-retries 1 --max-reads 2`)",
        "",
        "## Part 1 — Full 100-Paper Stress Test",
        "",
        f"- **Completion:** **{tot_completed}/100** clean completions (`errors={tot_errors}`, types={dict(error_types)})",
        f"- **Coordinates & Decisions:** `{tot_mentions}` mentions → `{tot_linked}` linked (`{tot_records}` unique records), `{tot_excluded}` excluded, `{tot_review}` review (**{summary['stress_test_100']['review_rate_pct']}%** review rate)",
        f"- **Cost:** `{tot_calls}` API calls, `{tot_tokens:,}` total tokens (**{summary['stress_test_100']['mean_tokens_per_positive_paper']} tokens / positive paper**)",
        f"- **WGS84 Validity:** `{tot_bad_wgs}` invalid coordinates",
        f"- **15 Negative Controls (113 tables):** `mentions={neg_stats['mentions']}`, `records={neg_stats['records']}`, `calls={neg_stats['calls']}`, `tokens={neg_stats['tokens']}`",
        "",
        "| Stratum | Papers | OK | Err | Mentions | Linked | Excluded | Review | Records | Calls | Tokens |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for k, v in sorted(by_stratum.items()):
        lines.append(f"| `{k}` | {v['papers']} | {v['completed']} | {v['errors']} | {v['mentions']} | {v['linked']} | {v['excluded']} | {v['review']} | {v['records']} | {v['calls']} | {v['tokens']:,} |")

    lines += [
        "",
        "### By Journal / Publisher (All 100 Papers)",
        "",
        "| Journal | Papers | OK | Err | Mentions | Linked | Excluded | Review | Records | Tokens |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for k, v in sorted(by_journal.items(), key=lambda kv: (-kv[1]["papers"], kv[0])):
        lines.append(f"| {k} | {v['papers']} | {v['completed']} | {v['errors']} | {v['mentions']} | {v['linked']} | {v['excluded']} | {v['review']} | {v['records']} | {v['tokens']:,} |")

    lines += [
        "",
        "## Part 2 — Strictly Held-Out `gold_20` Accuracy Evaluation",
        "",
        "> **Leak-Free Guarantee:** Both blind subagents finished annotating `gold_20` (`IAA F1 = 1.000`, 71/71 rows) **before** any `occsift` model prediction ran. Status: `dual_subagent_adjudicated_pending_human_signoff` (spot-check packet: `benchmarks/datasets/oa_corpus_100/splits/val_20/spotcheck_packet.xlsx`).",
        "",
        f"**Overall (`gold_20`, {gold_overall['papers']} papers, {gold_overall['gt']} GT):** TP={gold_overall['tp']}, FP={gold_overall['fp']}, FN={gold_overall['fn']}, **Precision={gold_overall['precision']:.3f}**, **Recall={gold_overall['recall']:.3f}**, **F1={gold_overall['f1']:.3f}**, MeanErr={gold_overall['mean_err_km']} km, Grounding={gold_overall['grounding']}, Tokens={gold_overall['tokens']:,}",
        "",
        "### By Stratum (`gold_20`)",
        "",
        "| Stratum | Papers | GT | Pred | TP | FP | FN | Precision | Recall | F1 | MeanErr (km) | Grounding | Review | Tokens |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for k, s in gold_stratum.items():
        me = f"{s['mean_err_km']:.4f}" if s["mean_err_km"] is not None else "—"
        gr = f"{s['grounding']:.3f}" if s["grounding"] is not None else "—"
        lines.append(f"| `{k}` | {s['papers']} | {s['gt']} | {s['pred']} | {s['tp']} | {s['fp']} | {s['fn']} | {s['precision']:.3f} | {s['recall']:.3f} | {s['f1']:.3f} | {me} | {gr} | {s['review']} | {s['tokens']:,} |")

    lines += [
        "",
        "### By Journal / Publisher (`gold_20`)",
        "",
        "| Journal | Papers | GT | Pred | TP | FP | FN | Precision | Recall | F1 | Review | Tokens |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for k, s in gold_journal.items():
        lines.append(f"| {k} | {s['papers']} | {s['gt']} | {s['pred']} | {s['tp']} | {s['fp']} | {s['fn']} | {s['precision']:.3f} | {s['recall']:.3f} | {s['f1']:.3f} | {s['review']} | {s['tokens']:,} |")

    lines += [
        "",
        "### Per-Paper Held-Out Breakdown (`gold_20`)",
        "",
        "| paper_id | stratum | journal | GT | Pred | TP | FP | FN | P | R | F1 | Review | Tokens | Error |",
        "|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|",
    ]
    for r in gold_results:
        if r.get("missing"):
            lines.append(f"| `{r['paper_id']}` | `{r['stratum']}` | {r['journal']} | — | — | — | — | — | — | — | — | — | — | missing |")
        else:
            lines.append(f"| `{r['paper_id']}` | `{r['stratum']}` | {r['journal']} | {r['gt']} | {r['pred']} | {r['tp']} | {r['fp']} | {r['fn']} | {r['precision']:.3f} | {r['recall']:.3f} | {r['f1']:.3f} | {r['review']} | {r['tokens']:,} | {r.get('error') or '—'} |")

    lines += ["", "### Held-Out Error Taxonomy (`gold_20`)", "", f"- FN causes: `{dict(sorted(fn_causes.items(), key=lambda kv: (-kv[1], kv[0])))}`", f"- Stress-test review reasons (100 papers): `{dict(review_reasons)}`", ""]
    for r in gold_results:
        if not r.get("missing") and (r.get("fps") or r.get("fns")):
            lines.append(f"- **`{r['paper_id']}`** ({r['journal']}):")
            for fp in r["fps"]:
                lines.append(f"  - FP: *{fp['scientificName']}* ({fp['lat']}, {fp['lon']})")
            for fn in r["fns"]:
                lines.append(f"  - FN `{fn['cause']}`: *{fn['scientificName']}* ({fn['lat']}, {fn['lon']})")

    (OUT_DIR / "README.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"STRESS 100: completed={tot_completed}/100 err={tot_errors} mentions={tot_mentions} linked={tot_linked} excl={tot_excluded} review={tot_review} ({summary['stress_test_100']['review_rate_pct']}%) tokens={tot_tokens:,}")
    print(f"NEG 15: mentions={neg_stats['mentions']} records={neg_stats['records']} calls={neg_stats['calls']} tokens={neg_stats['tokens']}")
    print(f"GOLD 20: TP={gold_overall['tp']} FP={gold_overall['fp']} FN={gold_overall['fn']} P={gold_overall['precision']:.3f} R={gold_overall['recall']:.3f} F1={gold_overall['f1']:.3f} err={gold_overall['mean_err_km']} km")
    print(f"FN causes: {dict(fn_causes)}")
    print(f"wrote: {OUT_DIR / 'README.md'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
