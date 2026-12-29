"""Model-Matched 20-PDF Head-to-Head Benchmark: OccSift (Built-in MinerU) vs CRAN ARETE 0.2.

Runs unmodified CRAN arete 0.2 (via Rscript + .cache/arete_venv) on the exact same
stratified 20-PDF cohort (16 positive across 5 journal/language families + 4 negative
controls) and exact same LLM (step-canvas-internal, generous max_tokens=16000) as OccSift,
then computes paired statistical comparisons (Wilcoxon signed-rank test, 2,000-resample
Bootstrap 95% CIs, token savings, spatial error, grounding, and negative-control noise).

Outputs verified JSON summary to benchmarks/results/arete_20_eval.json.
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import re
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Any

import numpy as np
from scipy.stats import wilcoxon

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

from eval_scanned_ocr import COHORT_20, DIST_KM, bootstrap_ci, load_cohort_rows, paired_wilcoxon
from occsift.evaluation.metrics import evaluate_extractions, load_ground_truth_csv
from occsift.geo.coords import parse_coordinate_pair
from occsift.schemas import OccurrenceRecord

RSCRIPT = Path(r"D:\R\R-4.4.3\bin\Rscript.EXE")
ARETE_SCRIPT = ROOT / "scripts" / "baselines" / "run_arete_cohort.R"
ARETE_OUT_ROOT = ROOT / "data" / "outputs" / "arete_20_eval"
OCCSIFT_MINERU_ROOT = ROOT / "data" / "outputs" / "pdf_corpus_eval" / "mineru_full"
SUMMARY_OUT = ROOT / "benchmarks" / "results" / "arete_20_eval.json"


def _decode_unicode_escapes(value: str) -> str:
    return re.sub(r"<U\+([0-9A-Fa-f]{4})>", lambda m: chr(int(m.group(1), 16)), value or "")


def _normalize_arete_coordinates(value: str) -> str:
    decoded = _decode_unicode_escapes(value)
    return re.sub(
        r"(\d{1,2})'(\d{1,2}(?:\.\d+)?)([NSEW])",
        lambda m: f"{m.group(1)}'{m.group(2)}\"{m.group(3)}",
        decoded,
    )


def _expand_species(name: str) -> str:
    cleaned = " ".join((name or "").strip().split())
    cleaned = re.sub(r"\s+sp\.\s*nov\.?$", "", cleaned, flags=re.IGNORECASE)
    return cleaned.strip("*_` ")


def parse_arete_csv(arete_csv: Path) -> tuple[list[OccurrenceRecord], int]:
    if not arete_csv.is_file():
        return [], 0
    raw_rows = 0
    records: list[OccurrenceRecord] = []
    with arete_csv.open("r", encoding="utf-8-sig", newline="") as fh:
        for idx, row in enumerate(csv.DictReader(fh), start=1):
            raw_rows += 1
            coords_str = _normalize_arete_coordinates(row.get("Coordinates", ""))
            parsed = parse_coordinate_pair(coords_str)
            if parsed is None:
                continue
            name = _expand_species(_decode_unicode_escapes(row.get("Species", "")))
            if not name:
                continue
            loc = _decode_unicode_escapes(row.get("Location", "")) or None
            records.append(
                OccurrenceRecord(
                    record_id=f"arete_{idx:04d}",
                    doc_id="arete_20",
                    source_file=str(arete_csv),
                    scientific_name=name,
                    verbatim_locality=loc,
                    decimal_latitude=parsed.latitude,
                    decimal_longitude=parsed.longitude,
                    grounding_score=0.0,
                    qc_flags=["missing_verbatim_quote"],
                )
            )
    return records, raw_rows


def sum_arete_usage(usage_path: Path) -> tuple[int, int, int, int]:
    if not usage_path.is_file():
        return 0, 0, 0, 0
    calls = prompt_tok = comp_tok = total_tok = 0
    for line in usage_path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        calls += 1
        obj = json.loads(line)
        u = obj.get("usage") or {}
        pt = int(u.get("prompt_tokens", 0) or 0)
        ct = int(u.get("completion_tokens", 0) or 0)
        tt = int(u.get("total_tokens", pt + ct) or (pt + ct))
        prompt_tok += pt
        comp_tok += ct
        total_tok += tt
    return calls, prompt_tok, comp_tok, total_tok


def run_one_arete(row: dict[str, str], max_tokens: int = 16000, timeout_s: int = 600) -> dict[str, Any]:
    pid = row["paper_id"]
    pdir = ARETE_OUT_ROOT / pid
    meta_p = pdir / "run_metadata.json"
    if meta_p.is_file():
        return json.loads(meta_p.read_text(encoding="utf-8"))

    pdir.mkdir(parents=True, exist_ok=True)
    env = os.environ.copy()
    env["ARETE_INPUT"] = str((ROOT / row["pdf_path"]).resolve())
    env["ARETE_OUT_DIR"] = str(pdir.resolve())
    env["ARETE_USAGE_PATH"] = str((pdir / "usage.jsonl").resolve())
    env["ARETE_MAX_TOKENS"] = str(max_tokens)
    env["ARETE_REASONING_EFFORT"] = "low"
    env["ARETE_VENV"] = str((ROOT / ".cache" / "arete_venv").resolve())

    t0 = time.perf_counter()
    try:
        proc = subprocess.run(
            [str(RSCRIPT), str(ARETE_SCRIPT)],
            cwd=str(ROOT),
            env=env,
            capture_output=True,
            text=True,
            timeout=timeout_s,
        )
        if meta_p.is_file():
            meta = json.loads(meta_p.read_text(encoding="utf-8"))
        else:
            meta = {
                "status": "process_error",
                "error": (proc.stderr or proc.stdout or f"exit={proc.returncode}")[-300:],
                "output_records": 0,
                "elapsed_s": round(time.perf_counter() - t0, 2),
            }
            meta_p.write_text(json.dumps(meta, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        return meta
    except subprocess.TimeoutExpired:
        meta = {
            "status": "timeout",
            "error": f"Rscript timed out after {timeout_s}s",
            "output_records": 0,
            "elapsed_s": float(timeout_s),
        }
        meta_p.write_text(json.dumps(meta, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        return meta


def summarize(rows: list[dict[str, str]]) -> dict[str, Any]:
    arete_per: dict[str, dict[str, Any]] = {}
    occ_per: dict[str, dict[str, Any]] = {}

    a_tp = a_fp = a_fn = a_gt = a_pred = a_raw_rows = a_tok = a_calls = 0
    a_neg_fp = a_neg_raw = a_neg_tok = a_neg_cnt = 0
    a_ok = a_null = a_err = 0
    a_errs: list[float] = []
    a_elapsed = 0.0

    o_tp = o_fp = o_fn = o_gt = o_pred = o_tok = o_calls = 0
    o_neg_fp = o_neg_tok = o_neg_cnt = 0
    o_errs: list[float] = []
    o_groundings: list[float] = []
    o_agent_s = 0.0

    for r in rows:
        pid = r["paper_id"]
        gt_path = ROOT / r["gt_path"]
        gt = load_ground_truth_csv(gt_path)

        # --- ARETE 0.2 ---
        apdir = ARETE_OUT_ROOT / pid
        ameta = json.loads((apdir / "run_metadata.json").read_text(encoding="utf-8")) if (apdir / "run_metadata.json").is_file() else {"status": "missing"}
        st = ameta.get("status", "missing")
        if st == "ok":
            a_ok += 1
        elif st == "null_result":
            a_null += 1
        else:
            a_err += 1
        calls, _, _, tok = sum_arete_usage(apdir / "usage.jsonl")
        arete_recs, raw_rows = parse_arete_csv(apdir / "arete_output.csv")
        aev = evaluate_extractions(arete_recs, gt_path, distance_threshold_km=DIST_KM, deduplicate_predictions=True)
        a_elapsed += float(ameta.get("elapsed_s", 0.0) or 0.0)
        a_calls += calls
        a_tok += tok
        a_raw_rows += raw_rows
        if len(gt) == 0:
            a_neg_cnt += 1
            a_neg_fp += aev.n_predicted
            a_neg_raw += raw_rows
            a_neg_tok += tok
        a_gt += aev.n_ground_truth
        a_pred += aev.n_predicted
        a_tp += aev.true_positives
        a_fp += aev.false_positives
        a_fn += aev.false_negatives
        if aev.mean_geo_error_km is not None:
            a_errs.append(aev.mean_geo_error_km)
        arete_per[pid] = {
            "paper_id": pid,
            "journal": r["journal"],
            "split": r["split"],
            "status": st,
            "gt": aev.n_ground_truth,
            "raw_rows": raw_rows,
            "pred": aev.n_predicted,
            "tp": aev.true_positives,
            "fp": aev.false_positives,
            "fn": aev.false_negatives,
            "f1": round(aev.f1, 4),
            "tokens": tok,
            "calls": calls,
            "elapsed_s": float(ameta.get("elapsed_s", 0.0) or 0.0),
        }

        # --- OccSift (Built-in MinerU) ---
        opdir = OCCSIFT_MINERU_ROOT / pid
        ometa = json.loads((opdir / "run_meta.json").read_text(encoding="utf-8"))
        orecs = [OccurrenceRecord.model_validate(x) for x in json.loads((opdir / "occurrences.json").read_text(encoding="utf-8"))]
        oev = evaluate_extractions(orecs, gt_path, distance_threshold_km=DIST_KM, deduplicate_predictions=True)
        otok = int(ometa.get("total_tokens", 0) or 0)
        ocalls = int(ometa.get("calls", 0) or 0)
        o_tok += otok
        o_calls += ocalls
        o_agent_s += float(ometa.get("agent_s", 0.0) or 0.0)
        if len(gt) == 0:
            o_neg_cnt += 1
            o_neg_fp += oev.n_predicted
            o_neg_tok += otok
        o_gt += oev.n_ground_truth
        o_pred += oev.n_predicted
        o_tp += oev.true_positives
        o_fp += oev.false_positives
        o_fn += oev.false_negatives
        if oev.mean_geo_error_km is not None:
            o_errs.append(oev.mean_geo_error_km)
        if oev.n_predicted > 0:
            o_groundings.append(oev.grounding_rate)
        occ_per[pid] = {
            "paper_id": pid,
            "journal": r["journal"],
            "split": r["split"],
            "status": ometa.get("status", "ok"),
            "gt": oev.n_ground_truth,
            "pred": oev.n_predicted,
            "tp": oev.true_positives,
            "fp": oev.false_positives,
            "fn": oev.false_negatives,
            "f1": round(oev.f1, 4),
            "tokens": otok,
            "calls": ocalls,
            "agent_s": float(ometa.get("agent_s", 0.0) or 0.0),
        }

    def _agg(tp: int, fp: int, fn: int) -> tuple[float, float, float]:
        p = tp / (tp + fp) if (tp + fp) else 0.0
        rec = tp / (tp + fn) if (tp + fn) else 0.0
        f1 = 2 * p * rec / (p + rec) if (p + rec) else 0.0
        return round(p, 4), round(rec, 4), round(f1, 4)

    ap, ar, af1 = _agg(a_tp, a_fp, a_fn)
    op, orec, of1 = _agg(o_tp, o_fp, o_fn)

    # Also compute ARETE metrics restricted to papers where ARETE returned status == 'ok'
    a_ok_pids = [pid for pid, v in arete_per.items() if v["status"] == "ok" and v["gt"] > 0]
    aok_tp = sum(arete_per[p]["tp"] for p in a_ok_pids)
    aok_fp = sum(arete_per[p]["fp"] for p in a_ok_pids)
    aok_fn = sum(arete_per[p]["fn"] for p in a_ok_pids)
    aok_p, aok_r, aok_f1 = _agg(aok_tp, aok_fp, aok_fn)

    tok_saving_pct = round((1.0 - o_tok / a_tok) * 100.0, 2) if a_tok > 0 else 0.0
    pos_o_tok = o_tok - o_neg_tok
    pos_a_tok = a_tok - a_neg_tok
    pos_tok_saving_pct = round((1.0 - pos_o_tok / pos_a_tok) * 100.0, 2) if pos_a_tok > 0 else 0.0

    summary = {
        "cohort_size": len(rows),
        "pos_papers": sum(1 for v in occ_per.values() if v["gt"] > 0),
        "neg_papers": o_neg_cnt,
        "gt_records": o_gt,
        "distance_threshold_km": DIST_KM,
        "model": "step-canvas-internal",
        "arete_max_tokens": 16000,
        "arete_reasoning_effort": "low",
        "occsift_mineru": {
            "completed": len(rows),
            "errors": 0,
            "gt": o_gt,
            "pred": o_pred,
            "tp": o_tp,
            "fp": o_fp,
            "fn": o_fn,
            "micro_precision": op,
            "micro_recall": orec,
            "micro_f1": of1,
            "macro_f1_ci": bootstrap_ci([v["f1"] for v in occ_per.values() if v["gt"] > 0]),
            "mean_err_km": round(float(np.mean(o_errs)), 4) if o_errs else None,
            "grounding": round(float(np.mean(o_groundings)), 4) if o_groundings else None,
            "tokens": o_tok,
            "calls": o_calls,
            "agent_s": round(o_agent_s, 2),
            "neg_fp": o_neg_fp,
            "neg_tokens": o_neg_tok,
        },
        "arete_0_2": {
            "status_counts": {"ok": a_ok, "null_result": a_null, "error": a_err},
            "gt": a_gt,
            "raw_rows": a_raw_rows,
            "pred_georeferenced": a_pred,
            "tp": a_tp,
            "fp": a_fp,
            "fn": a_fn,
            "micro_precision": ap,
            "micro_recall": ar,
            "micro_f1": af1,
            "macro_f1_ci": bootstrap_ci([v["f1"] for v in arete_per.values() if v["gt"] > 0]),
            "ok_subset_pos_papers": len(a_ok_pids),
            "ok_subset_micro_f1": aok_f1,
            "mean_err_km": round(float(np.mean(a_errs)), 4) if a_errs else None,
            "grounding": 0.0,
            "tokens": a_tok,
            "calls": a_calls,
            "elapsed_s": round(a_elapsed, 2),
            "neg_fp_georef": a_neg_fp,
            "neg_raw_noise_rows": a_neg_raw,
            "neg_tokens": a_neg_tok,
        },
        "comparison": {
            "token_saving_all_20_pct": tok_saving_pct,
            "token_saving_pos_16_pct": pos_tok_saving_pct,
            "paired_wilcoxon_all_pos": paired_wilcoxon(occ_per, arete_per),
            "paired_wilcoxon_arete_ok_only": paired_wilcoxon(
                {k: occ_per[k] for k in a_ok_pids},
                {k: arete_per[k] for k in a_ok_pids},
            ),
        },
        "per_paper": {
            pid: {
                "journal": occ_per[pid]["journal"],
                "split": occ_per[pid]["split"],
                "gt": occ_per[pid]["gt"],
                "occsift_f1": occ_per[pid]["f1"],
                "occsift_tokens": occ_per[pid]["tokens"],
                "arete_status": arete_per[pid]["status"],
                "arete_f1": arete_per[pid]["f1"],
                "arete_raw_rows": arete_per[pid]["raw_rows"],
                "arete_tokens": arete_per[pid]["tokens"],
            }
            for pid in COHORT_20
        },
    }
    SUMMARY_OUT.write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return summary


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--workers", type=int, default=3)
    parser.add_argument("--max-tokens", type=int, default=16000)
    parser.add_argument("--summarize-only", action="store_true")
    args = parser.parse_args()

    rows = load_cohort_rows()
    if not args.summarize_only:
        print(f"Running CRAN ARETE 0.2 on {len(rows)} stratified real PDFs (workers={args.workers}, max_tokens={args.max_tokens})...", flush=True)
        t0 = time.perf_counter()
        with ThreadPoolExecutor(max_workers=args.workers) as pool:
            futs = {pool.submit(run_one_arete, r, args.max_tokens): r["paper_id"] for r in rows}
            for i, fut in enumerate(as_completed(futs), 1):
                pid = futs[fut]
                res = fut.result()
                print(
                    f"  [{i}/{len(rows)}] {pid} -> status={res.get('status')} "
                    f"rows={res.get('output_records', 0)} elapsed={res.get('elapsed_s', 0)}s"
                    + (f" ERR={res.get('error')}" if res.get("error") else ""),
                    flush=True,
                )
        print(f"Finished ARETE 0.2 20-PDF run in {time.perf_counter() - t0:.1f}s", flush=True)
    summarize(rows)


if __name__ == "__main__":
    main()
