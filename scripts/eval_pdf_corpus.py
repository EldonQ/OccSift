#!/usr/bin/env python3
"""Run and evaluate OccSift across the 101-paper real-PDF corpus (local PyMuPDF vs MinerU,
and full PointAgent vs --no-read), saving resumable outputs and publication-grade statistics
(Bootstrap 95% CIs, paired Wilcoxon tests, per-tool call telemetry, and wall-clock timings).

Usage:
    python scripts/eval_pdf_corpus.py --mode local_full --workers 4
    python scripts/eval_pdf_corpus.py --mode local_no_read --workers 4
    python scripts/eval_pdf_corpus.py --mode mineru_full --workers 2
    python scripts/eval_pdf_corpus.py --summarize
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
import threading
import time
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Any

import numpy as np
from scipy.stats import wilcoxon

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from occsift.agents.point_agent import run_point_agent  # noqa: E402
from occsift.config import OccSiftConfig  # noqa: E402
from occsift.evaluation.metrics import (  # noqa: E402
    _deduplicate_records,
    _norm_species,
    evaluate_extractions,
    load_ground_truth_csv,
    load_predicted_records,
)
from occsift.geo.coords import haversine_km  # noqa: E402
from occsift.llm.clients import create_llm_client  # noqa: E402
from occsift.parsers.document import parse_document  # noqa: E402
from occsift.postprocess.export import export_json  # noqa: E402
from occsift.schemas import ParsedDocument  # noqa: E402

MANIFEST_PATH = ROOT / "data" / "raw" / "papers" / "oa_pdf_corpus" / "manifest.csv"
RUNS_ROOT = ROOT / "data" / "outputs" / "pdf_corpus_eval"
SUMMARY_OUT = ROOT / "benchmarks" / "results" / "pdf_corpus_101_eval.json"
DIST_KM = 1.0
_PARSE_LOCK = threading.Lock()


def load_manifest() -> list[dict[str, str]]:
    with MANIFEST_PATH.open(encoding="utf-8") as fh:
        return [r for r in csv.DictReader(fh) if r["status"] in {"downloaded", "cached", "copied"}]


def run_one_pdf(
    row: dict[str, str],
    out_root: Path,
    *,
    use_mineru: bool,
    allow_read: bool,
    bypass_proxy: bool,
) -> dict[str, Any]:
    pid = row["paper_id"]
    pdir = out_root / pid
    occ_path = pdir / "occurrences.json"
    pts_path = pdir / "points.json"
    meta_path = pdir / "run_meta.json"

    if occ_path.is_file() and pts_path.is_file() and meta_path.is_file():
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        if meta.get("status") == "ok":
            return meta

    pdir.mkdir(parents=True, exist_ok=True)
    pdf_path = ROOT / row["pdf_path"]
    cfg = OccSiftConfig()
    cfg.mineru.enabled = use_mineru
    cfg.mineru.bypass_proxy = bypass_proxy
    mineru_cfg = cfg.mineru if use_mineru else None

    parser_tag = "mineru" if use_mineru else "local_pymupdf"
    parsed_cache_dir = RUNS_ROOT / f"_parsed_{parser_tag}"
    parsed_cache_dir.mkdir(parents=True, exist_ok=True)
    parsed_cache_file = parsed_cache_dir / f"{pid}.json"
    parse_time_file = parsed_cache_dir / f"{pid}.time"

    t0 = time.perf_counter()
    try:
        if parsed_cache_file.is_file():
            doc = ParsedDocument.model_validate_json(parsed_cache_file.read_text(encoding="utf-8"))
            parse_s = float(parse_time_file.read_text(encoding="utf-8").strip()) if parse_time_file.is_file() else 0.0
        else:
            if use_mineru:
                doc = parse_document(pdf_path, mineru_config=mineru_cfg)
            else:
                with _PARSE_LOCK:
                    doc = parse_document(pdf_path, mineru_config=None)
            parse_s = time.perf_counter() - t0
            parsed_cache_file.write_text(doc.model_dump_json(), encoding="utf-8")
            parse_time_file.write_text(f"{parse_s:.4f}", encoding="utf-8")

        n_tables = sum(1 for b in doc.blocks if b.block_type == "table")
        n_headings = sum(1 for b in doc.blocks if b.block_type == "heading")

        t1 = time.perf_counter()
        llm = create_llm_client(cfg.llm)
        records, ledger = run_point_agent(
            doc,
            llm,
            max_calls=12,
            allow_read=allow_read,
            max_reads=2,
        )
        agent_s = time.perf_counter() - t1

        export_json(records, occ_path)
        pts_path.write_text(json.dumps(ledger, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

        tool_counts = Counter()
        for pt in ledger.get("points", []):
            for act in pt.get("actions") or []:
                if isinstance(act, str):
                    tool_counts[act] += 1
                elif isinstance(act, dict):
                    tool_counts[str(act.get("tool") or act.get("action") or "other")] += 1

        meta = {
            "paper_id": pid,
            "source_suite": row["source_suite"],
            "split": row["split"],
            "stratum": row["stratum"],
            "journal": row["journal"],
            "pages": len(doc.pages),
            "blocks": len(doc.blocks),
            "headings": n_headings,
            "tables": n_tables,
            "mentions": len(ledger.get("points", [])),
            "records": len(records),
            "linked": sum(1 for p in ledger.get("points", []) if p.get("status") == "linked"),
            "excluded": sum(1 for p in ledger.get("points", []) if p.get("status") == "excluded"),
            "review": sum(1 for p in ledger.get("points", []) if p.get("status") == "review"),
            "calls": int(ledger.get("calls", 0) or 0),
            "total_tokens": int(ledger.get("total_tokens", 0) or 0),
            "tool_counts": dict(tool_counts),
            "parse_s": round(parse_s, 3),
            "agent_s": round(agent_s, 3),
            "total_s": round(parse_s + agent_s, 3),
            "parser": "mineru" if use_mineru else "local_pymupdf",
            "allow_read": allow_read,
            "model": cfg.llm.model,
            "status": "ok",
            "error": None,
        }
    except Exception as exc:
        meta = {
            "paper_id": pid,
            "source_suite": row["source_suite"],
            "split": row["split"],
            "stratum": row["stratum"],
            "journal": row["journal"],
            "parser": "mineru" if use_mineru else "local_pymupdf",
            "allow_read": allow_read,
            "status": "error",
            "error": f"{type(exc).__name__}: {exc}",
            "total_s": round(time.perf_counter() - t0, 3),
        }

    meta_path.write_text(json.dumps(meta, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return meta


def bootstrap_ci(values: list[float], n_boot: int = 2000, seed: int = 42) -> dict[str, float]:
    if not values:
        return {"mean": 0.0, "sd": 0.0, "median": 0.0, "ci_low": 0.0, "ci_high": 0.0}
    arr = np.asarray(values, dtype=float)
    rng = np.random.default_rng(seed)
    idx = rng.integers(0, len(arr), size=(n_boot, len(arr)))
    means = arr[idx].mean(axis=1)
    lo, hi = np.percentile(means, [2.5, 97.5])
    return {
        "mean": round(float(arr.mean()), 4),
        "sd": round(float(arr.std(ddof=1) if len(arr) > 1 else 0.0), 4),
        "median": round(float(np.median(arr)), 4),
        "ci_low": round(float(lo), 4),
        "ci_high": round(float(hi), 4),
    }


def evaluate_mode(rows: list[dict[str, str]], mode_dir: Path) -> dict[str, Any]:
    if not mode_dir.is_dir():
        return {"available": False}

    stress = {
        "total_pdfs": len(rows),
        "completed": 0,
        "errors": 0,
        "total_pages": 0,
        "total_tables": 0,
        "mentions": 0,
        "linked": 0,
        "excluded": 0,
        "review": 0,
        "records": 0,
        "calls": 0,
        "tokens": 0,
        "parse_s": 0.0,
        "agent_s": 0.0,
        "tool_counts": Counter(),
        "neg_papers": 0,
        "neg_fp": 0,
        "neg_tokens": 0,
    }

    per_paper_eval: dict[str, dict[str, Any]] = {}
    by_split: dict[str, list[dict[str, Any]]] = defaultdict(list)

    for r in rows:
        pid = r["paper_id"]
        pdir = mode_dir / pid
        meta_p = pdir / "run_meta.json"
        if not meta_p.is_file():
            continue
        meta = json.loads(meta_p.read_text(encoding="utf-8"))
        if meta.get("status") != "ok":
            stress["errors"] += 1
            continue
        stress["completed"] += 1
        stress["total_pages"] += int(meta.get("pages", 0))
        stress["total_tables"] += int(meta.get("tables", 0))
        stress["mentions"] += int(meta.get("mentions", 0))
        stress["linked"] += int(meta.get("linked", 0))
        stress["excluded"] += int(meta.get("excluded", 0))
        stress["review"] += int(meta.get("review", 0))
        stress["records"] += int(meta.get("records", 0))
        stress["calls"] += int(meta.get("calls", 0))
        stress["tokens"] += int(meta.get("total_tokens", 0))
        stress["parse_s"] += float(meta.get("parse_s", 0.0))
        stress["agent_s"] += float(meta.get("agent_s", 0.0))
        for tk, tv in (meta.get("tool_counts") or {}).items():
            stress["tool_counts"][tk] += int(tv)

        is_neg = ("negative" in r["stratum"].lower()) or (r["source_suite"] == "negative_controls")
        if is_neg:
            stress["neg_papers"] += 1
            stress["neg_fp"] += int(meta.get("records", 0))
            stress["neg_tokens"] += int(meta.get("total_tokens", 0))

        if r["gt_path"]:
            gt_csv = ROOT / r["gt_path"]
            occ_p = pdir / "occurrences.json"
            preds = load_predicted_records(occ_p) if occ_p.is_file() else []
            ev = evaluate_extractions(preds, gt_csv, distance_threshold_km=DIST_KM, deduplicate_predictions=True)
            entry = {
                "paper_id": pid,
                "split": r["split"],
                "stratum": r["stratum"],
                "journal": r["journal"],
                "gt": ev.n_ground_truth,
                "pred": ev.n_predicted,
                "tp": ev.true_positives,
                "fp": ev.false_positives,
                "fn": ev.false_negatives,
                "precision": round(ev.precision, 4),
                "recall": round(ev.recall, 4),
                "f1": round(ev.f1, 4),
                "mean_err_km": round(ev.mean_geo_error_km, 4) if ev.mean_geo_error_km is not None else None,
                "grounding": round(ev.grounding_rate, 4) if ev.grounding_rate is not None else None,
                "tokens": int(meta.get("total_tokens", 0)),
                "review": int(meta.get("review", 0)),
                "parse_s": float(meta.get("parse_s", 0.0)),
                "agent_s": float(meta.get("agent_s", 0.0)),
                "tables": int(meta.get("tables", 0)),
                "mentions": int(meta.get("mentions", 0)),
                "tool_counts": meta.get("tool_counts") or {},
            }
            per_paper_eval[pid] = entry
            by_split[r["split"]].append(entry)

    def agg(items: list[dict[str, Any]]) -> dict[str, Any]:
        tp = sum(i["tp"] for i in items)
        fp = sum(i["fp"] for i in items)
        fn = sum(i["fn"] for i in items)
        gt = sum(i["gt"] for i in items)
        pred = sum(i["pred"] for i in items)
        p = tp / (tp + fp) if (tp + fp) else 1.0
        r = tp / (tp + fn) if (tp + fn) else 1.0
        f1 = 2 * p * r / (p + r) if (p + r) else 0.0
        pos_items = [i for i in items if i["gt"] > 0]
        errs = [i["mean_err_km"] for i in pos_items if i["pred"] > 0 and i["mean_err_km"] is not None]
        grds = [i["grounding"] for i in pos_items if i["pred"] > 0 and i["grounding"] is not None]
        return {
            "papers": len(items),
            "pos_papers": len(pos_items),
            "gt": gt,
            "pred": pred,
            "tp": tp,
            "fp": fp,
            "fn": fn,
            "micro_precision": round(p, 4),
            "micro_recall": round(r, 4),
            "micro_f1": round(f1, 4),
            "macro_f1_ci": bootstrap_ci([i["f1"] for i in pos_items]),
            "mean_err_km": round(float(np.mean(errs)), 4) if errs else None,
            "grounding": round(float(np.mean(grds)), 4) if grds else None,
            "tokens": sum(i["tokens"] for i in items),
            "review": sum(i["review"] for i in items),
            "tables": sum(i["tables"] for i in items),
        }

    stress["tool_counts"] = dict(stress["tool_counts"])
    stress["parse_s"] = round(stress["parse_s"], 2)
    stress["agent_s"] = round(stress["agent_s"], 2)
    stress["total_s"] = round(stress["parse_s"] + stress["agent_s"], 2)
    if stress["mentions"]:
        stress["auto_resolved_pct"] = round((stress["linked"] + stress["excluded"]) / stress["mentions"] * 100.0, 2)

    all_gt_items = list(per_paper_eval.values())
    oa_paired_items = [i for i in all_gt_items if i["split"] in {"val_20", "test_20", "blind_a_20", "blind_b_20", "oa_expanded"}]
    return {
        "available": True,
        "stress_101": stress,
        "overall_gt": agg(all_gt_items),
        "oa_paired_gt": agg(oa_paired_items),
        "by_split": {sp: agg(items) for sp, items in sorted(by_split.items())},
        "per_paper": per_paper_eval,
    }


def load_xml_oracle_eval(rows: list[dict[str, str]]) -> dict[str, dict[str, Any]]:
    """Load matched JATS XML predictions from oa_corpus_100_step_v4 and oa_expanded_step_v1."""
    xml_eval: dict[str, dict[str, Any]] = {}
    for r in rows:
        if not r["gt_path"] or not r["xml_path"]:
            continue
        pid = r["paper_id"]
        if r["source_suite"] == "oa_corpus_100":
            pdir = ROOT / "benchmarks" / "runs" / "oa_corpus_100_step_v4" / pid
        elif r["source_suite"] == "oa_expanded":
            pdir = ROOT / "benchmarks" / "runs" / "oa_expanded_step_v1" / pid
        else:
            continue
        occ_p = pdir / "occurrences.json"
        if not occ_p.is_file():
            continue
        preds = load_predicted_records(occ_p)
        ev = evaluate_extractions(preds, ROOT / r["gt_path"], distance_threshold_km=DIST_KM, deduplicate_predictions=True)
        pts_p = pdir / "points.json"
        pts = json.loads(pts_p.read_text(encoding="utf-8")) if pts_p.is_file() else {}
        xml_eval[pid] = {
            "paper_id": pid,
            "split": r["split"],
            "gt": ev.n_ground_truth,
            "pred": ev.n_predicted,
            "tp": ev.true_positives,
            "fp": ev.false_positives,
            "fn": ev.false_negatives,
            "f1": round(ev.f1, 4),
            "tokens": int(pts.get("total_tokens", 0) or 0),
        }
    return xml_eval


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


def summarize_all() -> dict[str, Any]:
    rows = load_manifest()
    summary: dict[str, Any] = {
        "corpus_size": len(rows),
        "gt_labeled_pdfs": sum(1 for r in rows if r["gt_path"]),
        "distance_threshold_km": DIST_KM,
        "modes": {},
        "paired_tests": {},
    }
    for mode in ("local_full", "local_no_read", "mineru_full"):
        summary["modes"][mode] = evaluate_mode(rows, RUNS_ROOT / mode)

    xml_map = load_xml_oracle_eval(rows)
    if xml_map:
        tp = sum(v["tp"] for v in xml_map.values())
        fp = sum(v["fp"] for v in xml_map.values())
        fn = sum(v["fn"] for v in xml_map.values())
        p = tp / (tp + fp) if (tp + fp) else 1.0
        r = tp / (tp + fn) if (tp + fn) else 1.0
        f1 = 2 * p * r / (p + r) if (p + r) else 0.0
        summary["xml_oracle_paired"] = {
            "papers": len(xml_map),
            "gt": sum(v["gt"] for v in xml_map.values()),
            "tp": tp, "fp": fp, "fn": fn,
            "micro_precision": round(p, 4),
            "micro_recall": round(r, 4),
            "micro_f1": round(f1, 4),
            "macro_f1_ci": bootstrap_ci([v["f1"] for v in xml_map.values() if v["gt"] > 0]),
            "tokens": sum(v["tokens"] for v in xml_map.values()),
        }

    lf = summary["modes"]["local_full"]
    ln = summary["modes"]["local_no_read"]
    mf = summary["modes"]["mineru_full"]
    if lf.get("available") and xml_map:
        summary["paired_tests"]["local_full_vs_xml_oracle"] = paired_wilcoxon(lf["per_paper"], xml_map)
    if lf.get("available") and ln.get("available"):
        summary["paired_tests"]["local_full_vs_local_no_read"] = paired_wilcoxon(lf["per_paper"], ln["per_paper"])
    if mf.get("available") and lf.get("available"):
        summary["paired_tests"]["mineru_full_vs_local_full"] = paired_wilcoxon(mf["per_paper"], lf["per_paper"])
    if mf.get("available") and xml_map:
        summary["paired_tests"]["mineru_full_vs_xml_oracle"] = paired_wilcoxon(mf["per_paper"], xml_map)

    # Strip verbose per_paper maps before saving compact benchmark JSON
    compact = json.loads(json.dumps(summary))
    for m in compact["modes"].values():
        m.pop("per_paper", None)
    SUMMARY_OUT.write_text(json.dumps(compact, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(compact, ensure_ascii=False, indent=2))
    return compact


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--mode", choices=["local_full", "local_no_read", "mineru_full"])
    parser.add_argument("--gt-only", action="store_true", help="Only run PDFs that have ground-truth CSVs.")
    parser.add_argument("--limit", type=int, default=0, help="Optional limit for smoke testing.")
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--bypass-proxy", action="store_true")
    parser.add_argument("--summarize", action="store_true")
    args = parser.parse_args()

    if args.mode:
        rows = load_manifest()
        if args.gt_only:
            rows = [r for r in rows if r["gt_path"]]
        if args.limit > 0:
            rows = rows[:args.limit]
        use_mineru = args.mode == "mineru_full"
        allow_read = args.mode != "local_no_read"
        out_root = RUNS_ROOT / args.mode
        out_root.mkdir(parents=True, exist_ok=True)
        print(f"Running mode={args.mode} on {len(rows)} PDFs (workers={args.workers})...")
        t_start = time.perf_counter()
        ok_cnt = err_cnt = 0
        with ThreadPoolExecutor(max_workers=args.workers) as pool:
            futs = {
                pool.submit(
                    run_one_pdf,
                    r,
                    out_root,
                    use_mineru=use_mineru,
                    allow_read=allow_read,
                    bypass_proxy=args.bypass_proxy,
                ): r["paper_id"]
                for r in rows
            }
            for i, fut in enumerate(as_completed(futs), 1):
                res = fut.result()
                if res.get("status") == "ok":
                    ok_cnt += 1
                else:
                    err_cnt += 1
                if i % 10 == 0 or res.get("status") != "ok" or i == len(rows):
                    print(
                        f"  [{i}/{len(rows)}] {res['paper_id']} -> {res.get('status')} "
                        f"rec={res.get('records', 0)} tok={res.get('total_tokens', 0)} "
                        f"tools={res.get('tool_counts', {})} {res.get('total_s', 0)}s"
                        + (f" ERR={res.get('error')}" if res.get("error") else ""),
                        flush=True,
                    )
        print(f"Finished mode={args.mode} in {time.perf_counter() - t_start:.1f}s (ok={ok_cnt}, err={err_cnt})")

    if args.summarize or args.mode:
        summarize_all()


if __name__ == "__main__":
    main()
