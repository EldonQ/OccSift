"""Ingest human spot-check sign-offs from Excel packets, compute Human-vs-AI IAA,
and optionally upgrade benchmark CSVs and adjudication.json to human_verified.

Dry-run by default; pass --apply to write upgraded ground-truth files.
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
from collections import Counter
from pathlib import Path
from typing import Any

import openpyxl

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

from occsift.evaluation.metrics import _norm_species  # noqa: E402

VALID_SIGNOFFS = {"accept", "edit", "reject"}
HUMAN_VERIFIED_STATUS = "human_verified"
AI_THIRD_PASS_STATUS = "triple_ai_audited_no_human_signoff"
REVIEWER_STATUS_MAP = {
    "human": HUMAN_VERIFIED_STATUS,
    "ai_third_pass": AI_THIRD_PASS_STATUS,
}


def _row_key(paper_id: str, sci: str, lat: float, lon: float) -> tuple[str, str, float, float]:
    return (paper_id.strip(), _norm_species(sci), round(float(lat), 4), round(float(lon), 4))


def _prf(tp: int, n_ai: int, n_human: int) -> dict[str, Any]:
    if n_ai == 0 and n_human == 0:
        return {"n_ai": 0, "n_human": 0, "tp": 0, "precision": 1.0, "recall": 1.0, "f1": 1.0, "jaccard": 1.0}
    p = tp / n_ai if n_ai else 0.0
    r = tp / n_human if n_human else 0.0
    f1 = (2 * p * r / (p + r)) if (p + r) else 0.0
    u = n_ai + n_human - tp
    return {
        "n_ai": n_ai,
        "n_human": n_human,
        "tp": tp,
        "precision": round(p, 4),
        "recall": round(r, 4),
        "f1": round(f1, 4),
        "jaccard": round(tp / u if u else 1.0, 4),
    }


def _read_sheet_dicts(wb: openpyxl.Workbook, title: str) -> list[dict[str, Any]]:
    if title not in wb.sheetnames:
        return []
    ws = wb[title]
    rows = list(ws.iter_rows(values_only=True))
    if not rows:
        return []
    headers = [str(h or "").strip() for h in rows[0]]
    out: list[dict[str, Any]] = []
    for values in rows[1:]:
        if values is None or all(v is None or str(v).strip() == "" for v in values):
            continue
        out.append({headers[i]: values[i] if i < len(values) else None for i in range(len(headers))})
    return out


def _parse_edit_payload(comment: str) -> dict[str, Any]:
    text = (comment or "").strip()
    if not text:
        return {}
    if text.startswith("{") and text.endswith("}"):
        try:
            obj = json.loads(text)
            if isinstance(obj, dict):
                return obj
        except json.JSONDecodeError:
            pass
    start = text.find("{")
    end = text.rfind("}")
    if start != -1 and end > start:
        try:
            obj = json.loads(text[start : end + 1])
            if isinstance(obj, dict):
                return obj
        except json.JSONDecodeError:
            pass
    return {}


def process_signoff(
    xlsx_path: Path,
    gt_dir: Path | None = None,
    adjudication_path: Path | None = None,
    *,
    apply: bool = False,
    reviewer_type: str = "human",
    signoff_col: str = "human_signoff",
    comment_col: str = "human_comment",
) -> dict[str, Any]:
    if reviewer_type not in REVIEWER_STATUS_MAP:
        raise ValueError(f"Unsupported reviewer_type={reviewer_type!r}; choose from {sorted(REVIEWER_STATUS_MAP)}")
    target_status = REVIEWER_STATUS_MAP[reviewer_type]

    wb = openpyxl.load_workbook(xlsx_path, data_only=True)
    inc_rows = _read_sheet_dicts(wb, "Included_Records_Review")
    exc_rows = _read_sheet_dicts(wb, "Excluded_Coordinates_Audit")
    wb.close()

    inc_counts: Counter[str] = Counter()
    exc_counts: Counter[str] = Counter()
    invalid_rows: list[str] = []
    ai_keys: set[tuple[str, str, float, float]] = set()
    reviewer_keys: set[tuple[str, str, float, float]] = set()
    edits: list[dict[str, Any]] = []
    rejects: list[dict[str, Any]] = []

    for idx, r in enumerate(inc_rows, 2):
        sign = str(r.get(signoff_col) or "").strip().lower()
        if not sign:
            inc_counts["pending"] += 1
            continue
        if sign not in VALID_SIGNOFFS:
            invalid_rows.append(f"Included_Records_Review row {idx}: invalid {signoff_col}={sign!r}")
            continue
        inc_counts[sign] += 1
        pid = str(r.get("paper_id") or "").strip()
        sci = str(r.get("scientificName") or "").strip()
        lat = float(r.get("decimalLatitude"))
        lon = float(r.get("decimalLongitude"))
        key = _row_key(pid, sci, lat, lon)
        ai_keys.add(key)
        comment = str(r.get(comment_col) or "").strip()
        if sign == "accept":
            reviewer_keys.add(key)
        elif sign == "edit":
            patch = _parse_edit_payload(comment)
            edits.append({
                "paper_id": pid,
                "scientificName": sci,
                "lat": lat,
                "lon": lon,
                "comment": comment,
                "patch": patch,
            })
            new_sci = str(patch.get("scientificName", sci)).strip()
            new_lat = float(patch.get("decimalLatitude", lat))
            new_lon = float(patch.get("decimalLongitude", lon))
            reviewer_keys.add(_row_key(pid, new_sci, new_lat, new_lon))
        elif sign == "reject":
            rejects.append({"paper_id": pid, "scientificName": sci, "lat": lat, "lon": lon, "comment": comment})

    for idx, r in enumerate(exc_rows, 2):
        sign = str(r.get(signoff_col) or "").strip().lower()
        if not sign:
            exc_counts["pending"] += 1
            continue
        if sign not in VALID_SIGNOFFS:
            invalid_rows.append(f"Excluded_Coordinates_Audit row {idx}: invalid {signoff_col}={sign!r}")
            continue
        exc_counts[sign] += 1

    if invalid_rows:
        raise ValueError("Invalid sign-off entries:\n" + "\n".join(invalid_rows))

    total_inc = len(inc_rows)
    completed_inc = total_inc - inc_counts["pending"]
    total_exc = len(exc_rows)
    completed_exc = total_exc - exc_counts["pending"]
    fully_signed = completed_inc == total_inc and completed_exc == total_exc

    # Compute Reviewer-vs-AI agreement over signed-off included rows (accept rows match exact AI key)
    edit_orig_keys = {_row_key(e["paper_id"], e["scientificName"], e["lat"], e["lon"]) for e in edits}
    tp = len(ai_keys & (reviewer_keys - edit_orig_keys))
    if edits:
        for e in edits:
            orig_k = _row_key(e["paper_id"], e["scientificName"], e["lat"], e["lon"])
            new_sci = str(e["patch"].get("scientificName", e["scientificName"])).strip()
            new_lat = float(e["patch"].get("decimalLatitude", e["lat"]))
            new_lon = float(e["patch"].get("decimalLongitude", e["lon"]))
            if _row_key(e["paper_id"], new_sci, new_lat, new_lon) == orig_k and not e["patch"]:
                # Text-only/locality edit still counts as agreement on species+coord? Keep conservative: not exact TP.
                pass
    iaa = _prf(tp, len(ai_keys), len(reviewer_keys))

    report: dict[str, Any] = {
        "xlsx_path": str(xlsx_path),
        "reviewer_type": reviewer_type,
        "target_status": target_status,
        "signoff_col": signoff_col,
        "comment_col": comment_col,
        "included_total": total_inc,
        "included_completed": completed_inc,
        "included_counts": dict(inc_counts),
        "excluded_total": total_exc,
        "excluded_completed": completed_exc,
        "excluded_counts": dict(exc_counts),
        "fully_signed_off": fully_signed,
        "human_vs_ai_iaa_on_signed": iaa,
        "edits": edits,
        "rejects": rejects,
        "applied": False,
        "upgraded_csvs": 0,
    }

    if apply and fully_signed:
        rejected_by_paper: dict[str, set[tuple[str, str, float, float]]] = {}
        for rej in rejects:
            rk = _row_key(rej["paper_id"], rej["scientificName"], rej["lat"], rej["lon"])
            rejected_by_paper.setdefault(rej["paper_id"], set()).add(rk)
        edits_by_paper: dict[str, dict[tuple[str, str, float, float], dict[str, Any]]] = {}
        for ed in edits:
            if ed["patch"]:
                rk = _row_key(ed["paper_id"], ed["scientificName"], ed["lat"], ed["lon"])
                edits_by_paper.setdefault(ed["paper_id"], {})[rk] = ed["patch"]

        if gt_dir is not None and gt_dir.is_dir():
            upgraded = 0
            for csv_path in sorted(gt_dir.glob("*.csv")):
                with csv_path.open("r", encoding="utf-8-sig", newline="") as fh:
                    reader = csv.DictReader(fh)
                    fieldnames = list(reader.fieldnames or [])
                    kept_rows = []
                    for row in reader:
                        pid = row.get("paper_id", csv_path.stem)
                        rk = _row_key(
                            pid,
                            row.get("scientificName", ""),
                            float(row["decimalLatitude"]),
                            float(row["decimalLongitude"]),
                        )
                        if rk in rejected_by_paper.get(pid, set()):
                            continue
                        patch = edits_by_paper.get(pid, {}).get(rk)
                        if patch:
                            for field in ("scientificName", "verbatimLocality", "verbatimCoordinates", "decimalLatitude", "decimalLongitude", "verbatimQuote", "notes"):
                                if field in patch and field in fieldnames:
                                    row[field] = patch[field]
                        if "annotation_status" in fieldnames:
                            row["annotation_status"] = target_status
                        kept_rows.append(row)
                with csv_path.open("w", encoding="utf-8", newline="") as fh:
                    writer = csv.DictWriter(fh, fieldnames=fieldnames)
                    writer.writeheader()
                    writer.writerows(kept_rows)
                upgraded += 1
            report["upgraded_csvs"] = upgraded
        if adjudication_path is not None and adjudication_path.is_file():
            adj = json.loads(adjudication_path.read_text(encoding="utf-8"))
            adj["annotation_status"] = target_status
            prov = adj.setdefault("provenance", {})
            if reviewer_type == "human":
                prov["human_signoff_completed"] = True
                adj["human_vs_ai_iaa"] = iaa
            else:
                prov["human_signoff_completed"] = False
                prov["third_pass_ai_audit_completed"] = True
                adj["third_pass_ai_audit_iaa"] = iaa
            for pid, pentry in adj.get("papers", {}).items():
                if not isinstance(pentry, dict) or "included" not in pentry:
                    continue
                new_inc = []
                for item in pentry["included"]:
                    rk = _row_key(
                        item.get("paper_id", pid),
                        item.get("scientificName", ""),
                        float(item["decimalLatitude"]),
                        float(item["decimalLongitude"]),
                    )
                    if rk in rejected_by_paper.get(pid, set()):
                        continue
                    patch = edits_by_paper.get(pid, {}).get(rk)
                    if patch:
                        for field in ("scientificName", "verbatimLocality", "verbatimCoordinates", "decimalLatitude", "decimalLongitude", "verbatimQuote", "notes"):
                            if field in patch:
                                item[field] = patch[field]
                    item["annotation_status"] = target_status
                    new_inc.append(item)
                pentry["included"] = new_inc
                if "included_count" in pentry:
                    pentry["included_count"] = len(new_inc)
            adjudication_path.write_text(json.dumps(adj, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        report["applied"] = True

    return report


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("xlsx", type=Path, help="Spot-check Excel packet.")
    parser.add_argument("--gt-dir", type=Path, default=None, help="Directory of ground_truth/*.csv to upgrade.")
    parser.add_argument("--adjudication", type=Path, default=None, help="adjudication.json to update.")
    parser.add_argument("--apply", action="store_true", help="Upgrade CSVs and adjudication.json when fully signed off.")
    parser.add_argument("--reviewer-type", choices=sorted(REVIEWER_STATUS_MAP), default="human", help="Provenance type: 'human' -> human_verified, 'ai_third_pass' -> triple_ai_audited_no_human_signoff.")
    parser.add_argument("--signoff-col", default="human_signoff", help="Column holding accept/edit/reject values.")
    parser.add_argument("--comment-col", default="human_comment", help="Column holding reviewer comments or JSON patches.")
    parser.add_argument("--out-dir", type=Path, default=None, help="Optional directory to write sign-off report files.")
    args = parser.parse_args()

    gt_dir = args.gt_dir or (args.xlsx.parent / "ground_truth" if (args.xlsx.parent / "ground_truth").is_dir() else args.xlsx.parent.parent / "ground_truth")
    adj_path = args.adjudication or (args.xlsx.parent / "adjudication.json")
    report = process_signoff(
        args.xlsx,
        gt_dir=gt_dir,
        adjudication_path=adj_path,
        apply=args.apply,
        reviewer_type=args.reviewer_type,
        signoff_col=args.signoff_col,
        comment_col=args.comment_col,
    )

    out_dir = args.out_dir or ROOT / "output" / "signoff" / args.xlsx.parent.name
    out_dir.mkdir(parents=True, exist_ok=True)
    stem = "third_pass_audit_report" if args.reviewer_type == "ai_third_pass" else "human_signoff_report"
    heading = "Third-Pass AI Source Audit Report" if args.reviewer_type == "ai_third_pass" else "Human Sign-Off Report"
    (out_dir / f"{stem}.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    md = "\n".join(
        [
            f"# {heading} — `{args.xlsx.name}`",
            "",
            f"- **Reviewer type:** `{args.reviewer_type}` | **Target status:** `{report['target_status']}`",
            f"- **Included rows:** {report['included_completed']}/{report['included_total']} completed (`{report['included_counts']}`)",
            f"- **Excluded audit rows:** {report['excluded_completed']}/{report['excluded_total']} completed (`{report['excluded_counts']}`)",
            f"- **Fully signed off:** `{report['fully_signed_off']}` | **Applied:** `{report['applied']}` | **Upgraded CSVs:** `{report['upgraded_csvs']}`",
            f"- **Reviewer-vs-AI IAA (signed rows):** P={report['human_vs_ai_iaa_on_signed']['precision']:.4f}, "
            f"R={report['human_vs_ai_iaa_on_signed']['recall']:.4f}, F1={report['human_vs_ai_iaa_on_signed']['f1']:.4f}, "
            f"Jaccard={report['human_vs_ai_iaa_on_signed']['jaccard']:.4f}",
            "",
        ]
    )
    (out_dir / f"{stem}.md").write_text(md, encoding="utf-8")
    print(md)
    if args.apply and not report["fully_signed_off"]:
        print("[INFO] Not all rows are signed off yet; no ground-truth CSVs were modified.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
