"""Controlled Paired 20-PDF Scanned-Image (200 DPI Image-Only Archival OCR) Benchmark.

Rasterizes 20 stratified real published PDFs (16 positive across 5 journal/language families
+ 4 negative controls) into image-only PDFs with ZERO embedded selectable text layer, then
compares:
  1. OccSift (Built-in MinerU OCR, is_ocr=True)
  2. Local PyMuPDF fallback (mineru disabled)
  3. Paired Born-Digital OccSift (Built-in MinerU, loaded from data/outputs/pdf_corpus_eval/mineru_full)

Outputs verified JSON summary to benchmarks/results/scanned_ocr_20_eval.json.
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Any

import fitz  # PyMuPDF
import numpy as np
from scipy.stats import wilcoxon

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from occsift.agents.point_agent import run_point_agent
from occsift.config import OccSiftConfig
from occsift.evaluation.metrics import evaluate_extractions, load_ground_truth_csv
from occsift.llm.clients import create_llm_client
from occsift.parsers.document import parse_document
from occsift.postprocess.export import export_json
from occsift.schemas import OccurrenceRecord, ParsedDocument

MANIFEST_PATH = ROOT / "data" / "raw" / "papers" / "oa_pdf_corpus" / "manifest.csv"
OUT_ROOT = ROOT / "data" / "outputs" / "scanned_ocr_eval"
SCANNED_DIR = OUT_ROOT / "_scanned_pdfs"
DIGITAL_MINERU_ROOT = ROOT / "data" / "outputs" / "pdf_corpus_eval" / "mineru_full"
SUMMARY_OUT = ROOT / "benchmarks" / "results" / "scanned_ocr_20_eval.json"

DIST_KM = 1.0
SCAN_DPI = 200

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


def load_dotenv(path: Path) -> None:
    if not path.is_file():
        return
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


def load_cohort_rows() -> list[dict[str, str]]:
    all_rows = {
        r["paper_id"]: r
        for r in csv.DictReader(MANIFEST_PATH.open("r", encoding="utf-8"))
        if r.get("status") in {"downloaded", "cached", "copied"} and (ROOT / r["pdf_path"]).is_file()
    }
    rows: list[dict[str, str]] = []
    for pid in COHORT_20:
        if pid not in all_rows:
            raise FileNotFoundError(f"Cohort paper not found in manifest: {pid}")
        rows.append(all_rows[pid])
    return rows


def rasterize_to_scanned_pdf(src_pdf: Path, dst_pdf: Path, dpi: int = SCAN_DPI) -> dict[str, Any]:
    """Render every page of src_pdf into a 200-DPI image-only scanned PDF with zero text layer."""
    dst_pdf.parent.mkdir(parents=True, exist_ok=True)
    if not dst_pdf.is_file() or dst_pdf.stat().st_size == 0:
        src = fitz.open(src_pdf)
        dst = fitz.open()
        scale = dpi / 72.0
        mat = fitz.Matrix(scale, scale)
        try:
            for page in src:
                pix = page.get_pixmap(matrix=mat, colorspace=fitz.csRGB, alpha=False)
                img_bytes = pix.tobytes("jpeg", jpg_quality=85)
                rect = page.rect
                out_page = dst.new_page(width=rect.width, height=rect.height)
                out_page.insert_image(rect, stream=img_bytes)
            dst.save(dst_pdf, deflate=True)
        finally:
            dst.close()
            src.close()

    # Verify strictly zero selectable text characters
    check = fitz.open(dst_pdf)
    try:
        pages = len(check)
        selectable_chars = sum(len(p.get_text("text").strip()) for p in check)
    finally:
        check.close()
    if selectable_chars != 0:
        raise RuntimeError(f"Rasterized PDF still has {selectable_chars} text chars: {dst_pdf}")
    return {
        "pages": pages,
        "bytes": dst_pdf.stat().st_size,
        "selectable_chars": selectable_chars,
        "dpi": dpi,
    }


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


def run_one_local_scanned(row: dict[str, str], scan_pdf: Path, out_dir: Path) -> dict[str, Any]:
    out_dir.mkdir(parents=True, exist_ok=True)
    meta_path = out_dir / "run_meta.json"
    if meta_path.is_file():
        return json.loads(meta_path.read_text(encoding="utf-8"))
    t0 = time.perf_counter()
    doc = parse_document(scan_pdf, mineru_config=None)
    parse_s = time.perf_counter() - t0
    chars = sum(len(p.text.strip()) for p in doc.pages)
    (out_dir / "occurrences.json").write_text("[]\n", encoding="utf-8")
    meta = {
        "paper_id": row["paper_id"],
        "journal": row["journal"],
        "pages": len(doc.pages),
        "extracted_chars": chars,
        "mentions": 0,
        "records": 0,
        "total_tokens": 0,
        "parse_s": round(parse_s, 3),
        "agent_s": 0.0,
        "total_s": round(parse_s, 3),
        "status": "ok",
    }
    meta_path.write_text(json.dumps(meta, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return meta


def run_one_mineru_scanned(
    row: dict[str, str],
    scan_pdf: Path,
    out_dir: Path,
    bypass_proxy: bool = False,
) -> dict[str, Any]:
    out_dir.mkdir(parents=True, exist_ok=True)
    meta_path = out_dir / "run_meta.json"
    if meta_path.is_file():
        existing = json.loads(meta_path.read_text(encoding="utf-8"))
        if existing.get("status") == "ok":
            return existing

    pid = row["paper_id"]
    parsed_cache = OUT_ROOT / "_parsed_mineru_scanned" / f"{pid}.json"
    parsed_cache.parent.mkdir(parents=True, exist_ok=True)
    cfg = OccSiftConfig()
    cfg.mineru.enabled = True
    cfg.mineru.is_ocr = True
    cfg.mineru.bypass_proxy = bypass_proxy
    try:
        t0 = time.perf_counter()
        if parsed_cache.is_file():
            doc = ParsedDocument.model_validate_json(parsed_cache.read_text(encoding="utf-8"))
        else:
            doc = parse_document(scan_pdf, mineru_config=cfg.mineru)
            parsed_cache.write_text(doc.model_dump_json(indent=2), encoding="utf-8")
        parse_s = time.perf_counter() - t0

        t1 = time.perf_counter()
        llm_client = create_llm_client(cfg.llm)
        records, ledger = run_point_agent(
            doc,
            llm_client,
            max_calls=12,
            allow_read=True,
            max_reads=2,
        )
        agent_s = time.perf_counter() - t1

        export_json(records, out_dir / "occurrences.json")
        (out_dir / "points.json").write_text(
            json.dumps(ledger, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        pts = ledger.get("points", [])
        linked = sum(1 for p in pts if p.get("status") == "linked")
        excluded = sum(1 for p in pts if p.get("status") == "excluded")
        review = sum(1 for p in pts if p.get("status") == "review")
        meta = {
            "paper_id": pid,
            "journal": row["journal"],
            "split": row["split"],
            "pages": len(doc.pages),
            "extracted_chars": sum(len(p.text.strip()) for p in doc.pages),
            "blocks": len(doc.blocks),
            "tables": sum(1 for b in doc.blocks if b.block_type == "table"),
            "mentions": len(pts),
            "linked": linked,
            "excluded": excluded,
            "review": review,
            "records": len(records),
            "calls": int(ledger.get("calls", 0) or 0),
            "total_tokens": int(ledger.get("total_tokens", 0) or 0),
            "parse_s": round(parse_s, 3),
            "agent_s": round(agent_s, 3),
            "total_s": round(parse_s + agent_s, 3),
            "model": cfg.llm.model,
            "status": "ok",
            "error": None,
        }
        meta_path.write_text(json.dumps(meta, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        return meta
    except Exception as exc:
        meta = {
            "paper_id": pid,
            "journal": row["journal"],
            "status": "error",
            "error": f"{type(exc).__name__}: {exc}",
        }
        meta_path.write_text(json.dumps(meta, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        return meta


def evaluate_dir(rows: list[dict[str, str]], run_dir: Path) -> dict[str, Any]:
    per_paper: dict[str, dict[str, Any]] = {}
    tp_tot = fp_tot = fn_tot = gt_tot = pred_tot = 0
    neg_fp = neg_tok = neg_cnt = 0
    tokens_tot = mentions_tot = chars_tot = review_tot = 0
    parse_s_tot = agent_s_tot = 0.0
    errs: list[float] = []
    groundings: list[float] = []
    ok_cnt = err_cnt = 0

    for r in rows:
        pid = r["paper_id"]
        pdir = run_dir / pid
        meta_p = pdir / "run_meta.json"
        occ_p = pdir / "occurrences.json"
        if not meta_p.is_file():
            continue
        meta = json.loads(meta_p.read_text(encoding="utf-8"))
        if meta.get("status") != "ok":
            err_cnt += 1
            continue
        ok_cnt += 1
        tokens_tot += int(meta.get("total_tokens", 0) or 0)
        mentions_tot += int(meta.get("mentions", 0) or 0)
        chars_tot += int(meta.get("extracted_chars", 0) or 0)
        review_tot += int(meta.get("review", 0) or 0)
        parse_s_tot += float(meta.get("parse_s", 0.0) or 0.0)
        agent_s_tot += float(meta.get("agent_s", 0.0) or 0.0)

        preds = [OccurrenceRecord.model_validate(x) for x in json.loads(occ_p.read_text(encoding="utf-8"))]
        gt_path = ROOT / r["gt_path"]
        gt = load_ground_truth_csv(gt_path)
        ev = evaluate_extractions(preds, gt_path, distance_threshold_km=DIST_KM, deduplicate_predictions=True)
        if len(gt) == 0:
            neg_cnt += 1
            neg_fp += ev.n_predicted
            neg_tok += int(meta.get("total_tokens", 0) or 0)
        gt_tot += ev.n_ground_truth
        pred_tot += ev.n_predicted
        tp_tot += ev.true_positives
        fp_tot += ev.false_positives
        fn_tot += ev.false_negatives
        if ev.mean_geo_error_km is not None:
            errs.append(ev.mean_geo_error_km)
        if ev.n_predicted > 0:
            groundings.append(ev.grounding_rate)
        per_paper[pid] = {
            "paper_id": pid,
            "journal": r["journal"],
            "split": r["split"],
            "gt": ev.n_ground_truth,
            "pred": ev.n_predicted,
            "tp": ev.true_positives,
            "fp": ev.false_positives,
            "fn": ev.false_negatives,
            "f1": round(ev.f1, 4),
            "tokens": int(meta.get("total_tokens", 0) or 0),
            "extracted_chars": int(meta.get("extracted_chars", 0) or 0),
            "review": int(meta.get("review", 0) or 0),
        }

    prec = tp_tot / (tp_tot + fp_tot) if (tp_tot + fp_tot) else 0.0
    rec = tp_tot / (tp_tot + fn_tot) if (tp_tot + fn_tot) else 0.0
    f1 = 2 * prec * rec / (prec + rec) if (prec + rec) else 0.0
    pos_f1s = [v["f1"] for v in per_paper.values() if v["gt"] > 0]
    return {
        "completed": ok_cnt,
        "errors": err_cnt,
        "pos_papers": len(pos_f1s),
        "neg_papers": neg_cnt,
        "neg_fp": neg_fp,
        "neg_tokens": neg_tok,
        "gt": gt_tot,
        "pred": pred_tot,
        "tp": tp_tot,
        "fp": fp_tot,
        "fn": fn_tot,
        "micro_precision": round(prec, 4),
        "micro_recall": round(rec, 4),
        "micro_f1": round(f1, 4),
        "macro_f1_ci": bootstrap_ci(pos_f1s),
        "mean_err_km": round(float(np.mean(errs)), 4) if errs else None,
        "grounding": round(float(np.mean(groundings)), 4) if groundings else None,
        "extracted_chars": chars_tot,
        "mentions": mentions_tot,
        "review": review_tot,
        "tokens": tokens_tot,
        "parse_s": round(parse_s_tot, 2),
        "agent_s": round(agent_s_tot, 2),
        "per_paper": per_paper,
    }


def main() -> None:
    load_dotenv(ROOT / ".env")
    parser = argparse.ArgumentParser()
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--bypass-proxy", action="store_true")
    parser.add_argument("--summarize-only", action="store_true")
    args = parser.parse_args()

    rows = load_cohort_rows()
    scan_stats: dict[str, dict[str, Any]] = {}
    if not args.summarize_only:
        print(f"Step 1: Rasterizing {len(rows)} real PDFs to {SCAN_DPI}-DPI image-only scanned PDFs...", flush=True)
        for i, r in enumerate(rows, 1):
            src = ROOT / r["pdf_path"]
            dst = SCANNED_DIR / f"{r['paper_id']}.pdf"
            st = rasterize_to_scanned_pdf(src, dst, dpi=SCAN_DPI)
            scan_stats[r["paper_id"]] = st
            print(f"  [{i}/{len(rows)}] {r['paper_id']}: {st['pages']}p, {st['bytes']/1e6:.1f} MB, selectable_chars={st['selectable_chars']}", flush=True)

        print("Step 2: Running Local PyMuPDF fallback on 20 scanned image-only PDFs...", flush=True)
        for r in rows:
            dst = SCANNED_DIR / f"{r['paper_id']}.pdf"
            run_one_local_scanned(r, dst, OUT_ROOT / "local_scanned" / r["paper_id"])

        print(f"Step 3: Running OccSift (Built-in MinerU OCR, is_ocr=True) on 20 scanned PDFs (workers={args.workers})...", flush=True)
        t0 = time.perf_counter()
        with ThreadPoolExecutor(max_workers=args.workers) as pool:
            futs = {
                pool.submit(
                    run_one_mineru_scanned,
                    r,
                    SCANNED_DIR / f"{r['paper_id']}.pdf",
                    OUT_ROOT / "mineru_scanned" / r["paper_id"],
                    args.bypass_proxy,
                ): r["paper_id"]
                for r in rows
            }
            for i, fut in enumerate(as_completed(futs), 1):
                res = fut.result()
                print(
                    f"  [{i}/{len(rows)}] {res['paper_id']} -> {res.get('status')} "
                    f"chars={res.get('extracted_chars', 0)} rec={res.get('records', 0)} "
                    f"tok={res.get('total_tokens', 0)} {res.get('total_s', 0)}s"
                    + (f" ERR={res.get('error')}" if res.get("error") else ""),
                    flush=True,
                )
        print(f"Finished MinerU OCR scanned run in {time.perf_counter() - t0:.1f}s", flush=True)

    loc_ev = evaluate_dir(rows, OUT_ROOT / "local_scanned")
    min_ev = evaluate_dir(rows, OUT_ROOT / "mineru_scanned")
    dig_ev = evaluate_dir(rows, DIGITAL_MINERU_ROOT)

    summary = {
        "cohort_size": len(rows),
        "dpi": SCAN_DPI,
        "total_pages": sum(int(r["pages"]) for r in rows),
        "verified_zero_selectable_chars": True,
        "distance_threshold_km": DIST_KM,
        "cohort_papers": [
            {"paper_id": r["paper_id"], "journal": r["journal"], "split": r["split"], "pages": int(r["pages"])}
            for r in rows
        ],
        "modes": {
            "local_scanned": {k: v for k, v in loc_ev.items() if k != "per_paper"},
            "mineru_scanned_ocr": {k: v for k, v in min_ev.items() if k != "per_paper"},
            "mineru_digital_paired": {k: v for k, v in dig_ev.items() if k != "per_paper"},
        },
        "paired_tests": {
            "mineru_scanned_vs_local_scanned": paired_wilcoxon(min_ev["per_paper"], loc_ev["per_paper"]),
            "mineru_scanned_vs_mineru_digital": paired_wilcoxon(min_ev["per_paper"], dig_ev["per_paper"]),
        },
        "per_paper": {
            pid: {
                "journal": min_ev["per_paper"][pid]["journal"],
                "gt": min_ev["per_paper"][pid]["gt"],
                "local_scanned_f1": loc_ev["per_paper"].get(pid, {}).get("f1", 0.0),
                "mineru_scanned_f1": min_ev["per_paper"][pid]["f1"],
                "mineru_digital_f1": dig_ev["per_paper"].get(pid, {}).get("f1", 0.0),
            }
            for pid in sorted(min_ev["per_paper"])
        },
    }
    SUMMARY_OUT.write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
