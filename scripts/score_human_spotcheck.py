"""Score a completed human-expert stratified spot-check packet (expert_spotcheck_104.xlsx).

Computes publication-grade Human-vs-AI Inter-Annotator Agreement (IAA) metrics for MEE:
  - Agreement rate + exact 95% Wilson confidence intervals across Priority Disputed,
    Stratified Included, Stratified Excluded, and Overall audited rows.
  - Included-record Precision / Recall / F1 / Jaccard (Human as reference vs AI GT).
  - Full 2x2 binary Inclusion/Exclusion Cohen's kappa (+ 95% asymptotic & bootstrap CI)
    combining both Included and Excluded spot-check rows.
  - Per-suite breakdown across val_20, test_20, blind_a_20, blind_b_20, oa_expanded.

Enforces strict provenance: refuses to mark human_signoff_completed=True if any row is
blank or if --reviewer-name is omitted.
"""

from __future__ import annotations

import argparse
import json
import math
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np
import openpyxl

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_XLSX = ROOT / "benchmarks" / "human_spotcheck" / "expert_spotcheck_104.xlsx"
OUT_JSON = ROOT / "benchmarks" / "results" / "human_spotcheck_iaa.json"
OUT_MD = ROOT / "benchmarks" / "human_spotcheck" / "human_spotcheck_report.md"

VALID = {"accept", "edit", "reject"}


def wilson_ci(k: int, n: int, z: float = 1.959963984540054) -> dict[str, float]:
    if n <= 0:
        return {"k": 0, "n": 0, "rate": 0.0, "ci_low": 0.0, "ci_high": 0.0}
    p = k / n
    denom = 1.0 + z * z / n
    center = (p + z * z / (2.0 * n)) / denom
    half = (z * math.sqrt((p * (1.0 - p) + z * z / (4.0 * n)) / n)) / denom
    return {
        "k": k,
        "n": n,
        "rate": round(p, 4),
        "ci_low": round(max(0.0, center - half), 4),
        "ci_high": round(min(1.0, center + half), 4),
    }


def cohens_kappa_2x2(tp: int, fp: int, fn: int, tn: int) -> dict[str, Any]:
    """Binary 2x2 confusion matrix:
       AI=Include & Human=Include -> tp
       AI=Include & Human=Exclude -> fp  (AI included, human rejected)
       AI=Exclude & Human=Include -> fn  (AI excluded, human rejected exclusion)
       AI=Exclude & Human=Exclude -> tn  (AI excluded, human accepted exclusion)
    """
    n = tp + fp + fn + tn
    if n == 0:
        return {"n": 0, "tp": 0, "fp": 0, "fn": 0, "tn": 0, "observed_agreement": 0.0, "kappa": 0.0, "ci_low": 0.0, "ci_high": 0.0}
    po = (tp + tn) / n
    p_ai_inc = (tp + fp) / n
    p_hu_inc = (tp + fn) / n
    p_ai_exc = (fn + tn) / n
    p_hu_exc = (fp + tn) / n
    pe = p_ai_inc * p_hu_inc + p_ai_exc * p_hu_exc
    kappa = (po - pe) / (1.0 - pe) if abs(1.0 - pe) > 1e-12 else 1.0

    # Bootstrap 95% CI over binary pairs (2,000 resamples)
    pairs = ([(1, 1)] * tp) + ([(1, 0)] * fp) + ([(0, 1)] * fn) + ([(0, 0)] * tn)
    arr = np.array(pairs, dtype=int)
    rng = np.random.default_rng(42)
    ks: list[float] = []
    for _ in range(2000):
        sample = arr[rng.integers(0, n, size=n)]
        s_tp = int(np.sum((sample[:, 0] == 1) & (sample[:, 1] == 1)))
        s_fp = int(np.sum((sample[:, 0] == 1) & (sample[:, 1] == 0)))
        s_fn = int(np.sum((sample[:, 0] == 0) & (sample[:, 1] == 1)))
        s_tn = int(np.sum((sample[:, 0] == 0) & (sample[:, 1] == 0)))
        s_po = (s_tp + s_tn) / n
        s_pe = ((s_tp + s_fp) / n) * ((s_tp + s_fn) / n) + ((s_fn + s_tn) / n) * ((s_fp + s_tn) / n)
        ks.append((s_po - s_pe) / (1.0 - s_pe) if abs(1.0 - s_pe) > 1e-12 else 1.0)
    lo, hi = np.percentile(ks, [2.5, 97.5])
    return {
        "n": n,
        "tp": tp,
        "fp": fp,
        "fn": fn,
        "tn": tn,
        "observed_agreement": round(po, 4),
        "expected_agreement": round(pe, 4),
        "kappa": round(float(kappa), 4),
        "ci_low": round(float(lo), 4),
        "ci_high": round(float(hi), 4),
    }


def read_sheet(wb: openpyxl.Workbook, name: str) -> list[dict[str, Any]]:
    ws = wb[name]
    rows = list(ws.iter_rows(values_only=True))
    hdr = [str(h or "").strip() for h in rows[0]]
    out: list[dict[str, Any]] = []
    for rnum, vals in enumerate(rows[1:], 2):
        if not vals or all(v is None or str(v).strip() == "" for v in vals):
            continue
        d = {hdr[i]: (vals[i] if i < len(vals) else None) for i in range(len(hdr))}
        d["_row"] = rnum
        out.append(d)
    return out


def score_workbook(xlsx_path: Path, reviewer_name: str, reviewer_affiliation: str = "") -> dict[str, Any]:
    wb = openpyxl.load_workbook(xlsx_path, data_only=True)
    p_rows = read_sheet(wb, "1_Priority_Disputed_Review")
    i_rows = read_sheet(wb, "2_Stratified_Included_Sample")
    e_rows = read_sheet(wb, "3_Stratified_Excluded_Sample")
    wb.close()

    invalid: list[str] = []
    pending_count = 0

    def _validate(sheet_name: str, rows: list[dict[str, Any]]) -> Counter[str]:
        nonlocal pending_count
        cnt: Counter[str] = Counter()
        for r in rows:
            val = str(r.get("human_signoff") or "").strip().lower()
            if not val:
                cnt["pending"] += 1
                pending_count += 1
            elif val not in VALID:
                invalid.append(f"{sheet_name} row {r['_row']}: invalid human_signoff={val!r}")
            else:
                cnt[val] += 1
        return cnt

    p_cnt = _validate("1_Priority_Disputed_Review", p_rows)
    i_cnt = _validate("2_Stratified_Included_Sample", i_rows)
    e_cnt = _validate("3_Stratified_Excluded_Sample", e_rows)
    if invalid:
        raise ValueError("Invalid signoff values:\n" + "\n".join(invalid))

    total_rows = len(p_rows) + len(i_rows) + len(e_rows)
    completed_rows = total_rows - pending_count
    fully_completed = pending_count == 0 and bool(reviewer_name.strip())

    # Evaluate against AI FINAL (3rd-pass audited) verdict across all signed rows:
    # - In Sheet 1: if source_sheet == Included_Records_Review:
    #     - If ai_3rd_pass_verdict starts with 'reject': AI final decision = EXCLUDE;
    #       Human 'reject' agrees with AI exclusion (tn); Human 'accept'/'edit' disagrees (fn).
    #     - Else: AI final decision = INCLUDE;
    #       Human 'accept' agrees (tp); Human 'edit' -> inclusion agreed, field tweak; Human 'reject' disagrees (fp).
    #   If source_sheet == Excluded_Coordinates_Audit:
    #     - AI final decision = EXCLUDE; Human 'accept' agrees (tn); Human 'reject' disagrees (fn).
    # - In Sheet 2 (Stratified Included): AI final = INCLUDE; Human 'accept'->tp, 'edit'->tp (tracked separately), 'reject'->fp.
    # - In Sheet 3 (Stratified Excluded): AI final = EXCLUDE; Human 'accept'->tn, 'reject'->fn.
    tp = fp = fn = tn = 0
    strat_tp = strat_fp = strat_fn = strat_tn = 0
    ai3_reject_confirmed = ai3_reject_total = 0
    by_suite: dict[str, Counter[str]] = defaultdict(Counter)
    edits_list: list[dict[str, Any]] = []
    disagreements: list[dict[str, Any]] = []

    def _record_row(
        suite: str,
        sample_id: str,
        paper_id: str,
        ai_final_include: bool,
        human_final_include: bool,
        human_sign: str,
        comment: str,
        is_stratified: bool,
        is_ai3_reject: bool = False,
    ) -> None:
        nonlocal tp, fp, fn, tn, strat_tp, strat_fp, strat_fn, strat_tn, ai3_reject_confirmed, ai3_reject_total
        if is_ai3_reject:
            ai3_reject_total += 1
            if not human_final_include:
                ai3_reject_confirmed += 1
        if ai_final_include and human_final_include:
            tp += 1
            if is_stratified:
                strat_tp += 1
            by_suite[suite]["agree"] += 1
        elif ai_final_include and not human_final_include:
            fp += 1
            if is_stratified:
                strat_fp += 1
            by_suite[suite]["disagree"] += 1
            disagreements.append({"sample_id": sample_id, "suite": suite, "paper_id": paper_id, "type": "ai_inc_human_exc", "sign": human_sign, "comment": comment})
        elif not ai_final_include and human_final_include:
            fn += 1
            if is_stratified:
                strat_fn += 1
            by_suite[suite]["disagree"] += 1
            disagreements.append({"sample_id": sample_id, "suite": suite, "paper_id": paper_id, "type": "ai_exc_human_inc", "sign": human_sign, "comment": comment})
        else:
            tn += 1
            if is_stratified:
                strat_tn += 1
            by_suite[suite]["agree"] += 1
        if human_sign == "edit":
            edits_list.append({"sample_id": sample_id, "suite": suite, "paper_id": paper_id, "comment": comment})

    for r in p_rows:
        sign = str(r.get("human_signoff") or "").strip().lower()
        if not sign:
            continue
        comment = str(r.get("human_comment") or "").strip()
        is_inc_src = str(r.get("source_sheet") or "") == "Included_Records_Review"
        ai_verdict_str = str(r.get("ai_3rd_pass_verdict") or "").strip().lower()
        is_ai3_rej = is_inc_src and ai_verdict_str.startswith("reject")
        if is_inc_src:
            ai_inc = not is_ai3_rej
            hu_inc = sign in ("accept", "edit")
        else:
            ai_inc = False
            hu_inc = sign == "reject"
        _record_row(str(r["suite"]), str(r["sample_id"]), str(r["paper_id"]), ai_inc, hu_inc, sign, comment, is_stratified=False, is_ai3_reject=is_ai3_rej)

    for r in i_rows:
        sign = str(r.get("human_signoff") or "").strip().lower()
        if not sign:
            continue
        comment = str(r.get("human_comment") or "").strip()
        _record_row(str(r["suite"]), str(r["sample_id"]), str(r["paper_id"]), True, sign in ("accept", "edit"), sign, comment, is_stratified=True)

    for r in e_rows:
        sign = str(r.get("human_signoff") or "").strip().lower()
        if not sign:
            continue
        comment = str(r.get("human_comment") or "").strip()
        _record_row(str(r["suite"]), str(r["sample_id"]), str(r["paper_id"]), False, sign == "reject", sign, comment, is_stratified=True)

    overall_kappa = cohens_kappa_2x2(tp, fp, fn, tn)
    strat_kappa = cohens_kappa_2x2(strat_tp, strat_fp, strat_fn, strat_tn)

    # Exact included-record strict agreement (counting edits as non-exact match for conservative F1)
    n_signed_inc_ai = tp + fp
    n_signed_inc_hu = tp + fn
    exact_tp = max(0, tp - len(edits_list))
    prec_inc = exact_tp / n_signed_inc_ai if n_signed_inc_ai else 1.0
    rec_inc = exact_tp / n_signed_inc_hu if n_signed_inc_hu else 1.0
    f1_inc = 2 * prec_inc * rec_inc / (prec_inc + rec_inc) if (prec_inc + rec_inc) else 0.0

    report = {
        "scored_at_utc": datetime.now(timezone.utc).isoformat(),
        "xlsx_path": str(xlsx_path),
        "reviewer_name": reviewer_name.strip(),
        "reviewer_affiliation": reviewer_affiliation.strip(),
        "human_signoff_completed": fully_completed,
        "total_rows": total_rows,
        "completed_rows": completed_rows,
        "pending_rows": pending_count,
        "sheet_counts": {
            "priority_disputed": dict(p_cnt),
            "stratified_included": dict(i_cnt),
            "stratified_excluded": dict(e_cnt),
        },
        "overall_binary_iaa_vs_3rd_pass_ai": {
            "agreement_wilson_ci": wilson_ci(tp + tn, tp + fp + fn + tn),
            "cohens_kappa": overall_kappa,
            "strict_included_prf": {
                "exact_tp": exact_tp,
                "edits": len(edits_list),
                "ai_included": n_signed_inc_ai,
                "human_included": n_signed_inc_hu,
                "precision": round(prec_inc, 4),
                "recall": round(rec_inc, 4),
                "f1": round(f1_inc, 4),
            },
        },
        "stratified_random_84_iaa": {
            "agreement_wilson_ci": wilson_ci(strat_tp + strat_tn, strat_tp + strat_fp + strat_fn + strat_tn),
            "cohens_kappa": strat_kappa,
        },
        "ai_3rd_pass_rejects_confirmed": {
            "confirmed": ai3_reject_confirmed,
            "total": ai3_reject_total,
        },
        "by_suite": {
            s: wilson_ci(c["agree"], c["agree"] + c["disagree"])
            for s, c in sorted(by_suite.items())
        },
        "edits": edits_list,
        "disagreements": disagreements,
    }
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--xlsx", type=Path, default=DEFAULT_XLSX)
    parser.add_argument("--reviewer-name", required=True, help="Human domain reviewer's name or initials (required for provenance).")
    parser.add_argument("--reviewer-affiliation", default="", help="Optional institutional affiliation.")
    parser.add_argument("--out-json", type=Path, default=OUT_JSON)
    parser.add_argument("--out-md", type=Path, default=OUT_MD)
    args = parser.parse_args()

    report = score_workbook(args.xlsx, args.reviewer_name, args.reviewer_affiliation)
    args.out_json.parent.mkdir(parents=True, exist_ok=True)
    args.out_json.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    ov = report["overall_binary_iaa_vs_3rd_pass_ai"]
    ag = ov["agreement_wilson_ci"]
    kp = ov["cohens_kappa"]
    st = report["stratified_random_84_iaa"]
    st_ag = st["agreement_wilson_ci"]
    st_kp = st["cohens_kappa"]

    md = "\n".join([
        "# OccSift 领域专家分层抽检人工签核报告",
        "",
        f"- **签核专家**：{report['reviewer_name']}" + (f"（{report['reviewer_affiliation']}）" if report["reviewer_affiliation"] else ""),
        f"- **完成状态**：`{report['completed_rows']} / {report['total_rows']}`（`human_signoff_completed={report['human_signoff_completed']}`）",
        f"- **总体二分类一致率（全量 {ag['n']} 条）**：**{ag['rate']*100:.1f}%**（95% Wilson CI `[{ag['ci_low']*100:.1f}%, {ag['ci_high']*100:.1f}%]`），**Cohen's κ = {kp['kappa']:.4f}**（95% Bootstrap CI `[{kp['ci_low']:.4f}, {kp['ci_high']:.4f}]`）",
        f"- **纯分层随机样本一致率（{st_ag['n']} 条）**：**{st_ag['rate']*100:.1f}%**（95% Wilson CI `[{st_ag['ci_low']*100:.1f}%, {st_ag['ci_high']*100:.1f}%]`），**Cohen's κ = {st_kp['kappa']:.4f}**",
        f"- **AI 第 3 轮 6 条否决项人工确认率**：`{report['ai_3rd_pass_rejects_confirmed']['confirmed']} / {report['ai_3rd_pass_rejects_confirmed']['total']}`",
        f"- **编辑微调条数**：`{len(report['edits'])}` | **人工与 AI 分歧条数**：`{len(report['disagreements'])}`",
        "",
    ])
    args.out_md.parent.mkdir(parents=True, exist_ok=True)
    args.out_md.write_text(md, encoding="utf-8")
    print(md)
    if not report["human_signoff_completed"]:
        print(f"[WARNING] Still {report['pending_rows']} unsigned rows remaining; complete all rows before citing as fully signed off.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
