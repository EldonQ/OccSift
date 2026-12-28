"""Unified model-matched (step-canvas-internal) ablation & baseline comparison report.

Compares:
  1. PointAgent (full, mee_eval_v3)
  2. PointAgent (--no-read, ablation_no_read_v1)
  3. Standard Pipeline (occsift extract, ablation_pipeline_v1)
  4. ARETE 0.2 (model-matched step-canvas-internal, ablation_arete_step_v1)
  5. MinerU vs PyMuPDF status note (mineru_comparison_v1)
"""

from __future__ import annotations

import argparse
import csv
import json
import re
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from occsift.evaluation.metrics import evaluate_extractions, load_predicted_records  # noqa: E402
from occsift.geo.coords import parse_coordinate_pair  # noqa: E402
from occsift.schemas import OccurrenceRecord  # noqa: E402

DIST_KM = 1.0
DEFAULT_OUT_DIR = ROOT / "benchmarks" / "runs" / "model_matched_ablation_v1"

MEE_PAPERS = [
    ("en_insects_megachilidae_nakhchivan_2025", "clean_final_v1", ROOT / "benchmarks/datasets/multilingual_pdf/ground_truth/en_insects_megachilidae_nakhchivan_2025.csv"),
    ("en_insects_melandryidae_leigong_2025", "clean_final_v1", ROOT / "benchmarks/datasets/multilingual_pdf/ground_truth/en_insects_melandryidae_leigong_2025.csv"),
    ("en_isopods_brazil_caves_2024", "clean_final_v1", ROOT / "benchmarks/datasets/multilingual_pdf/ground_truth/en_isopods_brazil_caves_2024.csv"),
    ("es_scorpions_centruroides_2025", "clean_final_v1", ROOT / "benchmarks/datasets/multilingual_pdf/ground_truth/es_scorpions_centruroides_2025.csv"),
    ("holzapfelae", "human_external_v1_raw", ROOT / "benchmarks/datasets/human_external/holzapfelae_gt.csv"),
    ("en_ensemble_ecosystem_2024", "negative_papers_v1", ROOT / "benchmarks/datasets/negative_controls/ground_truth/en_ensemble_ecosystem_2024.csv"),
    ("en_gut_microbiome_2024", "negative_papers_v1", ROOT / "benchmarks/datasets/negative_controls/ground_truth/en_gut_microbiome_2024.csv"),
    ("en_probability_generating_2026", "negative_papers_v1", ROOT / "benchmarks/datasets/negative_controls/ground_truth/en_probability_generating_2026.csv"),
]

OA_DIR = ROOT / "benchmarks" / "datasets" / "oa_expanded"
HOLZ_REV = ROOT / "benchmarks" / "datasets" / "human_external" / "review" / "holzapfelae_reviewed.csv"


def _decode_arete_unicode(value: str) -> str:
    return re.sub(r"<U\+([0-9A-Fa-f]{4})>", lambda m: chr(int(m.group(1), 16)), value or "")


def _load_arete_records(csv_path: Path) -> list[OccurrenceRecord]:
    out: list[OccurrenceRecord] = []
    with csv_path.open("r", encoding="utf-8-sig", newline="") as fh:
        for i, row in enumerate(csv.DictReader(fh), 1):
            raw_coord = _decode_arete_unicode(row.get("Coordinates", ""))
            raw_coord = re.sub(r"(\d{1,2})'(\d{1,2}(?:\.\d+)?)([NSEW])", lambda m: f"{m.group(1)}'{m.group(2)}\"{m.group(3)}", raw_coord)
            parsed = parse_coordinate_pair(raw_coord)
            if parsed is None:
                continue  # points-only comparison
            sci = re.sub(r"\s+sp\.\s*nov\.?$", "", " ".join(_decode_arete_unicode(row.get("Species", "")).split()), flags=re.I).strip("*_` ")
            out.append(
                OccurrenceRecord(
                    record_id=f"arete_{i}",
                    doc_id="arete",
                    source_file=str(csv_path),
                    scientific_name=sci,
                    verbatim_locality=_decode_arete_unicode(row.get("Location", "")) or None,
                    decimal_latitude=parsed.latitude,
                    decimal_longitude=parsed.longitude,
                    grounding_score=0.0,
                    qc_flags=["missing_verbatim_quote"],
                )
            )
    return out


def _arete_tokens(usage_path: Path) -> int:
    if not usage_path.is_file():
        return 0
    total = 0
    for line in usage_path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        obj = json.loads(line)
        usage = obj.get("usage") or {}
        total += int(usage.get("total_tokens", 0) or 0)
    return total


def _score_point_agent_dir(base_dir: Path, papers: list[tuple[str, str, Path]], *, subdir: str = "") -> dict[str, Any]:
    rows = []
    tp = fp = fn = tokens = calls = review = 0
    for pid, suite, gt in papers:
        pdir = (base_dir / pid / subdir) if subdir else (base_dir / pid)
        occ = pdir / "occurrences.json"
        pts_p = pdir / "points.json"
        if not occ.is_file() or not pts_p.is_file():
            rows.append({"paper_id": pid, "suite": suite, "missing": True})
            continue
        preds = load_predicted_records(occ)
        pts = json.loads(pts_p.read_text(encoding="utf-8"))
        ev = evaluate_extractions(preds, gt, distance_threshold_km=DIST_KM, deduplicate_predictions=True)
        rev_c = sum(1 for p in pts.get("points", []) if p.get("status") == "review")
        tk = int(pts.get("total_tokens", 0) or 0)
        cl = int(pts.get("calls", 0) or 0)
        tp += ev.true_positives; fp += ev.false_positives; fn += ev.false_negatives
        tokens += tk; calls += cl; review += rev_c
        rows.append({
            "paper_id": pid, "suite": suite, "missing": False,
            "gt": ev.n_ground_truth, "pred": ev.n_predicted, "tp": ev.true_positives,
            "fp": ev.false_positives, "fn": ev.false_negatives,
            "p": round(ev.precision, 4), "r": round(ev.recall, 4), "f1": round(ev.f1, 4),
            "review": rev_c, "calls": cl, "tokens": tk,
        })
    p = tp / (tp + fp) if (tp + fp) else 1.0
    r = tp / (tp + fn) if (tp + fn) else 1.0
    f1 = 2 * p * r / (p + r) if (p + r) else 0.0
    return {"tp": tp, "fp": fp, "fn": fn, "p": round(p, 4), "r": round(r, 4), "f1": round(f1, 4), "review": review, "calls": calls, "tokens": tokens, "rows": rows}


def _score_pipeline_dir(base_dir: Path, papers: list[tuple[str, str, Path]]) -> dict[str, Any]:
    rows = []
    tp = fp = fn = tokens = total_recs = 0
    elapsed = 0.0
    for pid, suite, gt in papers:
        pdir = base_dir / pid
        occ = pdir / "occurrences.json"
        meta_p = pdir / "run_metadata.json"
        if not occ.is_file():
            rows.append({"paper_id": pid, "suite": suite, "missing": True})
            continue
        meta = json.loads(meta_p.read_text(encoding="utf-8")) if meta_p.is_file() else {}
        if meta.get("failed_files"):
            rows.append({"paper_id": pid, "suite": suite, "missing": True, "failed_files": meta["failed_files"]})
            continue
        all_preds = load_predicted_records(occ)
        preds = [r for r in all_preds if r.decimal_latitude is not None and r.decimal_longitude is not None]
        ev = evaluate_extractions(preds, gt, distance_threshold_km=DIST_KM, deduplicate_predictions=True)
        rec_c = int(meta.get("total_records", len(all_preds)) or 0)
        tk = int(meta.get("total_tokens", 0) or 0)
        el = float(meta.get("elapsed_s", 0.0) or 0.0)
        tp += ev.true_positives; fp += ev.false_positives; fn += ev.false_negatives
        tokens += tk; elapsed += el; total_recs += rec_c
        rows.append({
            "paper_id": pid, "suite": suite, "missing": False,
            "gt": ev.n_ground_truth, "pred": ev.n_predicted, "total_records": rec_c,
            "tp": ev.true_positives, "fp": ev.false_positives, "fn": ev.false_negatives,
            "p": round(ev.precision, 4), "r": round(ev.recall, 4), "f1": round(ev.f1, 4),
            "tokens": tk, "elapsed_s": round(el, 2),
        })
    p = tp / (tp + fp) if (tp + fp) else 1.0
    r = tp / (tp + fn) if (tp + fn) else 1.0
    f1 = 2 * p * r / (p + r) if (p + r) else 0.0
    return {"tp": tp, "fp": fp, "fn": fn, "p": round(p, 4), "r": round(r, 4), "f1": round(f1, 4), "total_records": total_recs, "tokens": tokens, "elapsed_s": round(elapsed, 2), "rows": rows}


def _count_csv_rows(csv_path: Path) -> int:
    with csv_path.open("r", encoding="utf-8-sig", newline="") as fh:
        return sum(1 for _ in csv.DictReader(fh))


def _score_arete_dir(base_dir: Path, papers: list[tuple[str, str, Path]]) -> dict[str, Any]:
    rows = []
    for pid, suite, gt in papers:
        pdir = base_dir / pid
        if pid == "holzapfelae" and not (pdir / "arete_output.csv").is_file():
            pdir = base_dir / "holzapfelae_16k"
        csv_p = pdir / "arete_output.csv"
        meta_p = pdir / "run_metadata.json"
        meta = json.loads(meta_p.read_text(encoding="utf-8")) if meta_p.is_file() else {}
        tk = _arete_tokens(pdir / "usage.jsonl")
        if not csv_p.is_file():
            rows.append({"paper_id": pid, "suite": suite, "status": meta.get("status", "missing"), "error": meta.get("error"), "tokens": tk, "raw_rows": 0})
            continue
        raw_rows = _count_csv_rows(csv_p)
        preds = _load_arete_records(csv_p)
        ev = evaluate_extractions(preds, gt, distance_threshold_km=DIST_KM, deduplicate_predictions=True)
        rows.append({
            "paper_id": pid, "suite": suite, "status": "ok",
            "gt": ev.n_ground_truth, "pred": ev.n_predicted, "raw_rows": raw_rows,
            "tp": ev.true_positives, "fp": ev.false_positives, "fn": ev.false_negatives,
            "p": round(ev.precision, 4), "r": round(ev.recall, 4), "f1": round(ev.f1, 4),
            "tokens": tk,
        })
    default_fail = None
    fail_meta_p = base_dir / "holzapfelae" / "run_metadata.json"
    fail_usage_p = base_dir / "holzapfelae" / "usage.jsonl"
    if fail_meta_p.is_file():
        fm = json.loads(fail_meta_p.read_text(encoding="utf-8"))
        usage_entry: dict[str, Any] = {}
        if fail_usage_p.is_file():
            lines = [ln for ln in fail_usage_p.read_text(encoding="utf-8").splitlines() if ln.strip()]
            if lines:
                usage_entry = json.loads(lines[0])
        u = usage_entry.get("usage") or {}
        det = u.get("completion_tokens_details") or {}
        default_fail = {
            "paper_id": "holzapfelae",
            "status": fm.get("status"),
            "error": fm.get("error"),
            "max_tokens": usage_entry.get("max_tokens"),
            "reasoning_effort": usage_entry.get("reasoning_effort"),
            "finish_reason": usage_entry.get("finish_reason"),
            "completion_characters": usage_entry.get("completion_characters"),
            "prompt_tokens": u.get("prompt_tokens"),
            "completion_tokens": u.get("completion_tokens"),
            "reasoning_tokens": det.get("reasoning_tokens"),
            "total_tokens": u.get("total_tokens"),
        }
    return {"rows": rows, "default_budget_failure": default_fail}


def _score_single(preds: list[OccurrenceRecord], gt: Path) -> dict[str, Any]:
    ev = evaluate_extractions(preds, gt, distance_threshold_km=DIST_KM, deduplicate_predictions=True)
    return {
        "gt": ev.n_ground_truth, "pred": ev.n_predicted, "tp": ev.true_positives,
        "fp": ev.false_positives, "fn": ev.false_negatives,
        "p": round(ev.precision, 4), "r": round(ev.recall, 4), "f1": round(ev.f1, 4),
    }


def _holzapfelae_reviewed_comparison() -> dict[str, Any]:
    out: dict[str, Any] = {}
    for label, path, kind in [
        ("point_agent_full", ROOT / "benchmarks/runs/mee_eval_v3/holzapfelae/occurrences.json", "json"),
        ("point_agent_no_read", ROOT / "benchmarks/runs/ablation_no_read_v1/holzapfelae/no_read/occurrences.json", "json"),
        ("standard_pipeline", ROOT / "benchmarks/runs/ablation_pipeline_v1/holzapfelae/occurrences.json", "json"),
        ("arete_0_2_16k", ROOT / "benchmarks/runs/ablation_arete_step_v1/holzapfelae_16k/arete_output.csv", "arete"),
    ]:
        if not path.is_file():
            out[label] = {"missing": True}
            continue
        if kind == "json":
            preds = [r for r in load_predicted_records(path) if r.decimal_latitude is not None and r.decimal_longitude is not None]
        else:
            preds = _load_arete_records(path)
        out[label] = _score_single(preds, HOLZ_REV)
    return out


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out-dir", type=Path, default=DEFAULT_OUT_DIR)
    args = parser.parse_args()
    OUT_DIR = args.out_dir.resolve()
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    oa_papers = []
    with (OA_DIR / "manifest.csv").open("r", encoding="utf-8-sig", newline="") as fh:
        for r in csv.DictReader(fh):
            pid = r["paper_id"]
            oa_papers.append((pid, "oa_expanded_v1", OA_DIR / "ground_truth" / f"{pid}.csv"))
    all_20 = oa_papers + MEE_PAPERS

    pa_full_20 = _score_point_agent_dir(ROOT / "benchmarks/runs/mee_eval_v3", all_20)
    pa_noread_20 = _score_point_agent_dir(ROOT / "benchmarks/runs/ablation_no_read_v1", all_20, subdir="no_read")
    pa_full_8 = _score_point_agent_dir(ROOT / "benchmarks/runs/mee_eval_v3", MEE_PAPERS)
    pipe_8 = _score_pipeline_dir(ROOT / "benchmarks/runs/ablation_pipeline_v1", MEE_PAPERS)
    arete_6 = _score_arete_dir(
        ROOT / "benchmarks/runs/ablation_arete_step_v1",
        MEE_PAPERS[:6],  # 4 clean_final_v1 + holzapfelae + en_ensemble_ecosystem_2024
    )
    holz_rev = _holzapfelae_reviewed_comparison()

    summary = {
        "model": "step-canvas-internal",
        "provider": "air-outer",
        "distance_threshold_km": DIST_KM,
        "point_agent_full_20": pa_full_20,
        "point_agent_no_read_20": pa_noread_20,
        "point_agent_full_8_shared": pa_full_8,
        "standard_pipeline_8_shared": pipe_8,
        "arete_0_2_model_matched": arete_6,
        "holzapfelae_reviewed_gt": holz_rev,
    }
    (OUT_DIR / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    lines = [
        "# Model-Matched Ablation & Head-to-Head Comparison (`step-canvas-internal`)",
        "",
        "All systems below ran on the **exact same LLM** (`step-canvas-internal` via `air-outer`) and scored with `distance_threshold_km = 1.0`, `deduplicate_predictions = True`, points-only.",
        "",
        "## 1. Ablation: `PointAgent` (full) vs `PointAgent` (`--no-read`) — 20 files",
        "",
        "| Variant | Papers | TP | FP | FN | Precision | Recall | F1 | Review | Calls | Tokens |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
        f"| `PointAgent` (full, `max_reads=2`) | 20 | {pa_full_20['tp']} | {pa_full_20['fp']} | {pa_full_20['fn']} | {pa_full_20['p']:.3f} | {pa_full_20['r']:.3f} | {pa_full_20['f1']:.3f} | {pa_full_20['review']} | {pa_full_20['calls']} | {pa_full_20['tokens']:,} |",
        f"| `PointAgent` (`--no-read`) | 20 | {pa_noread_20['tp']} | {pa_noread_20['fp']} | {pa_noread_20['fn']} | {pa_noread_20['p']:.3f} | {pa_noread_20['r']:.3f} | {pa_noread_20['f1']:.3f} | {pa_noread_20['review']} | {pa_noread_20['calls']} | {pa_noread_20['tokens']:,} |",
        "",
        "## 2. Architecture Comparison: `PointAgent` vs `Standard Pipeline` (8 shared PDF/TXT files incl. 3 negatives)",
        "",
        "| Engine | TP | FP | FN | Precision | Recall | F1 | Total Records | Tokens |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|",
        f"| **`PointAgent` (flagship)** | {pa_full_8['tp']} | {pa_full_8['fp']} | {pa_full_8['fn']} | {pa_full_8['p']:.3f} | {pa_full_8['r']:.3f} | **{pa_full_8['f1']:.3f}** | {pa_full_8['tp'] + pa_full_8['fp']} | **{pa_full_8['tokens']:,}** |",
        f"| `Standard Pipeline` (`occsift extract`) | {pipe_8['tp']} | {pipe_8['fp']} | {pipe_8['fn']} | {pipe_8['p']:.3f} | {pipe_8['r']:.3f} | {pipe_8['f1']:.3f} | {pipe_8['total_records']} | {pipe_8['tokens']:,} |",
        "",
        "### Per-Paper: `PointAgent` vs `Standard Pipeline` vs `ARETE 0.2` (same model: `step-canvas-internal`)",
        "",
        "| Paper | GT | PointAgent F1 / FP (tok) | Standard Pipeline F1 / FP (tok; all recs) | ARETE 0.2 F1 / FP (tok; raw rows / status) |",
        "|---|---:|---|---|---|",
    ]
    pa_map = {r["paper_id"]: r for r in pa_full_8["rows"]}
    pi_map = {r["paper_id"]: r for r in pipe_8["rows"]}
    ar_map = {r["paper_id"]: r for r in arete_6["rows"]}
    for pid, suite, gt_p in MEE_PAPERS:
        pa_r = pa_map.get(pid, {})
        pi_r = pi_map.get(pid, {})
        ar_r = ar_map.get(pid)
        gt_val = pa_r.get("gt", 0)
        is_neg = gt_val == 0
        if pa_r.get("missing"):
            pa_s = "—"
        elif is_neg:
            pa_s = f"{pa_r['fp']} FP ({pa_r['tokens']:,} tok)"
        else:
            pa_s = f"{pa_r['f1']:.3f} ({pa_r['tokens']:,})"
        if pi_r.get("missing"):
            pi_s = "—"
        elif is_neg:
            pi_s = f"{pi_r['fp']} georef / {pi_r['total_records']} raw FP ({pi_r['tokens']:,} tok)"
        else:
            pi_s = f"{pi_r['f1']:.3f} ({pi_r['tokens']:,}; {pi_r['total_records']} recs)"
        if ar_r is None:
            ar_s = "not run"
        elif ar_r.get("status") == "ok":
            if is_neg:
                ar_s = f"{ar_r['fp']} georef / {ar_r['raw_rows']} raw FP ({ar_r['tokens']:,} tok)"
            else:
                ar_s = f"{ar_r['f1']:.3f} ({ar_r['tokens']:,}; {ar_r['raw_rows']} rows)"
        else:
            ar_s = f"FAILED ({ar_r.get('status')}: {ar_r.get('tokens', 0):,} tok)"
        lines.append(f"| `{pid}` | {gt_val} | {pa_s} | {pi_s} | {ar_s} |")

    lines.extend([
        "",
        "## 3. `holzapfelae` Reviewed GT Comparison (`holzapfelae_reviewed.csv`)",
        "",
        "| System | GT | Pred | TP | FP | FN | Precision | Recall | F1 |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|",
    ])
    for label, row in holz_rev.items():
        if row.get("missing"):
            lines.append(f"| `{label}` | — | — | — | — | — | — | — | — |")
        else:
            lines.append(f"| `{label}` | {row['gt']} | {row['pred']} | {row['tp']} | {row['fp']} | {row['fn']} | {row['p']:.3f} | {row['r']:.3f} | {row['f1']:.3f} |")

    df = arete_6.get("default_budget_failure")
    if df:
        lines.extend([
            "",
            "## 4. `ARETE 0.2` Default-Budget Failure on `step-canvas-internal`",
            "",
            f"- **`{df['paper_id']}` (default `max_tokens={df['max_tokens']}`, `reasoning_effort={df['reasoning_effort']}`):** "
            f"`status={df['status']}`, `error={df['error']}`, `finish_reason={df['finish_reason']}`, "
            f"`completion_characters={df['completion_characters']}`, `prompt_tokens={df['prompt_tokens']}`, "
            f"`completion_tokens={df['completion_tokens']}`, `reasoning_tokens={df['reasoning_tokens']}`, "
            f"`total_tokens={df['total_tokens']}`. Retrying with `ARETE_REASONING_EFFORT=low` and `ARETE_MAX_TOKENS=16000` (`holzapfelae_16k`) succeeded.",
        ])

    (OUT_DIR / "README.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"PA FULL 20: F1={pa_full_20['f1']:.3f} tok={pa_full_20['tokens']:,}")
    print(f"PA NOREAD 20: F1={pa_noread_20['f1']:.3f} tok={pa_noread_20['tokens']:,}")
    print(f"PA FULL 8: TP={pa_full_8['tp']} FP={pa_full_8['fp']} FN={pa_full_8['fn']} F1={pa_full_8['f1']:.3f} tok={pa_full_8['tokens']:,}")
    print(f"PIPELINE 8: TP={pipe_8['tp']} FP={pipe_8['fp']} FN={pipe_8['fn']} F1={pipe_8['f1']:.3f} recs={pipe_8['total_records']} tok={pipe_8['tokens']:,}")
    print("ARETE 0.2:", [(r["paper_id"], r.get("status"), r.get("f1"), r.get("raw_rows"), r.get("tokens")) for r in arete_6["rows"]])
    print("HOLZ_REV:", {k: v.get("f1") for k, v in holz_rev.items()})
    print(f"wrote: {OUT_DIR / 'README.md'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
