"""Build adjudicated ground truth, IAA report, and human spot-check Excel packet
for an oa_corpus_100 split (gold_20, final_test_20, final_blind_20, final_blind_20_b).

NOTE: Do NOT run in-place against splits that already carry 3rd-pass AI audit verdicts
(`triple_ai_audited_no_human_signoff`). Pass --out-dir to write to a separate directory.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any

import openpyxl
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

from occsift.evaluate import _norm_species  # noqa: E402

CORPUS_DIR = ROOT / "benchmarks" / "oa_corpus_100"
MANIFEST_PATH = CORPUS_DIR / "manifest.csv"
SPLITS_PATH = CORPUS_DIR / "splits.json"

ANNOTATION_STATUS = "dual_subagent_adjudicated_pending_human_signoff"

CSV_FIELDNAMES = [
    "paper_id",
    "scientificName",
    "verbatimLocality",
    "verbatimCoordinates",
    "decimalLatitude",
    "decimalLongitude",
    "verbatimQuote",
    "annotation_status",
    "notes",
]

SPLIT_CONFIGS: dict[str, dict[str, Any]] = {
    "gold_20": {
        "splits_key": "val_20",
        "xlsx": "human_spotcheck_packet_20.xlsx",
        "date": "2026-12-25",
        "annotators": "Annotator A and Annotator B",
        "pre_registered_commit": None,
        "frozen_commit": None,
        "allow_overrides": False,
        "leak_note": (
            "All 20 papers are strictly held out from `clean_final_v1` / `oa_expanded_v1`, "
            "and **both blind subagents completed annotation BEFORE any `occsift` model prediction was executed**."
        ),
    },
    "final_test_20": {
        "splits_key": "final_test_20",
        "xlsx": "human_spotcheck_packet_final_20.xlsx",
        "date": "2026-12-26",
        "annotators": "Annotator A and Annotator B",
        "pre_registered_commit": None,
        "frozen_commit": "4d0f210",
        "allow_overrides": True,
        "leak_note": (
            "All 20 papers were pre-registered in `splits.json` (`final_test_20`) and strictly untouched "
            "prior to freezing commit `4d0f210`. Both blind subagents annotated the raw XMLs BEFORE any predictions were scored."
        ),
    },
    "final_blind_20": {
        "splits_key": "final_blind_20",
        "xlsx": "human_spotcheck_packet_blind_20.xlsx",
        "date": "2026-12-27",
        "annotators": "Annotator C and Annotator D",
        "pre_registered_commit": "53d7ca5",
        "frozen_commit": "5bf5736",
        "allow_overrides": True,
        "leak_note": (
            "All 20 papers were pre-registered in `splits.json` (`final_blind_20`, commit `53d7ca5`) "
            "BEFORE any Phase 2b code edit (`5bf5736`), and NEVER inspected prior to freezing `5bf5736`. "
            "Both blind subagents annotated the raw XMLs BEFORE any predictions were scored."
        ),
    },
    "final_blind_20_b": {
        "splits_key": "final_blind_20_b",
        "xlsx": "human_spotcheck_packet_blind_20_b.xlsx",
        "date": "2026-12-27",
        "annotators": "Annotator E and Annotator F",
        "pre_registered_commit": "1f06ed5",
        "frozen_commit": "af827cb",
        "allow_overrides": True,
        "leak_note": (
            "Pre-registered in `splits.json` (`final_blind_20_b`, commit `1f06ed5`) "
            "BEFORE any Phase 2c `src/` edit (`af827cb`), and NEVER inspected prior to freezing `af827cb`."
        ),
    },
}


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def norm_coord(s: str) -> str:
    return (
        s.replace("’", "'")
        .replace("′", "'")
        .replace("''", '"')
        .replace("″", '"')
        .replace("”", '"')
        .replace("“", '"')
        .strip()
        .lower()
    )


def rec_key(paper_id: str, rec: dict[str, Any]) -> tuple[str, str, float, float]:
    return (
        paper_id,
        _norm_species(rec["scientificName"]),
        round(float(rec["decimalLatitude"]), 4),
        round(float(rec["decimalLongitude"]), 4),
    )


def prf(tp: int, na: int, nb: int) -> dict[str, Any]:
    if na == 0 and nb == 0:
        return {"n_a": 0, "n_b": 0, "tp": 0, "a_only": 0, "b_only": 0, "precision": 1.0, "recall": 1.0, "f1": 1.0, "jaccard": 1.0}
    p = tp / na if na else 0.0
    r = tp / nb if nb else 0.0
    f1 = (2 * p * r / (p + r)) if (p + r) else 0.0
    u = na + nb - tp
    return {
        "n_a": na, "n_b": nb, "tp": tp, "a_only": na - tp, "b_only": nb - tp,
        "precision": round(p, 6), "recall": round(r, 6), "f1": round(f1, 6), "jaccard": round(tp / u if u else 1.0, 6),
    }


def _extract_included(entry: dict[str, Any]) -> list[dict[str, Any]]:
    return entry.get("included", entry.get("records", []))


def build_split(split_name: str, out_dir: Path | None = None) -> int:
    cfg = SPLIT_CONFIGS[split_name]
    src_ann_dir = CORPUS_DIR / split_name / "annotation"
    dest_dir = out_dir.resolve() if out_dir is not None else (CORPUS_DIR / split_name)
    dest_ann_dir = dest_dir / "annotation"
    dest_gt_dir = dest_dir / "ground_truth"
    dest_ann_dir.mkdir(parents=True, exist_ok=True)
    dest_gt_dir.mkdir(parents=True, exist_ok=True)

    with MANIFEST_PATH.open("r", encoding="utf-8-sig", newline="") as fh:
        manifest_map = {r["paper_id"]: r for r in csv.DictReader(fh)}

    splits = json.loads(SPLITS_PATH.read_text(encoding="utf-8"))
    splits_key = str(cfg["splits_key"])
    ann_a = json.loads((src_ann_dir / "annotator_a.json").read_text(encoding="utf-8"))
    ann_b = json.loads((src_ann_dir / "annotator_b.json").read_text(encoding="utf-8"))
    papers_a = ann_a["papers"]
    papers_b = ann_b["papers"]

    expected_ids = sorted(splits[splits_key]) if splits_key in splits else sorted(papers_a.keys())
    overrides_path = src_ann_dir / "adjudication_overrides.json"
    overrides: dict[str, Any] = {}
    if cfg["allow_overrides"] and overrides_path.is_file():
        overrides = json.loads(overrides_path.read_text(encoding="utf-8")).get("papers", {})

    assert sorted(papers_a.keys()) == expected_ids, f"A keys mismatch: {set(papers_a) ^ set(expected_ids)}"
    assert sorted(papers_b.keys()) == expected_ids, f"B keys mismatch: {set(papers_b) ^ set(expected_ids)}"

    all_keys_a: set[tuple[str, str, float, float]] = set()
    all_keys_b: set[tuple[str, str, float, float]] = set()
    stratum_stats: dict[str, dict[str, int]] = defaultdict(lambda: {"papers": 0, "a": 0, "b": 0, "tp": 0})
    journal_stats: dict[str, dict[str, int]] = defaultdict(lambda: {"papers": 0, "a": 0, "b": 0, "tp": 0})
    disagreements: list[dict[str, Any]] = []
    locality_diffs: list[dict[str, str]] = []
    excl_diffs: list[dict[str, str]] = []
    all_inc_rows: list[dict[str, Any]] = []
    all_exc_rows: list[dict[str, Any]] = []
    paper_summary: list[dict[str, Any]] = []
    adj_papers: dict[str, Any] = {}

    for pid in expected_ids:
        mrow = manifest_map[pid]
        stratum = mrow["stratum"]
        journal = mrow["journal"]
        xml_path = CORPUS_DIR / mrow["relative_path"]
        disk_sha = sha256_file(xml_path)
        if disk_sha != mrow["sha256"]:
            raise ValueError(f"SHA-256 mismatch for {pid}")

        inc_a = _extract_included(papers_a[pid])
        inc_b = _extract_included(papers_b[pid])
        exc_a = papers_a[pid].get("excluded_coordinates", [])
        exc_b = papers_b[pid].get("excluded_coordinates", [])

        map_a: dict[tuple[str, str, float, float], dict[str, Any]] = {}
        for r in inc_a:
            map_a.setdefault(rec_key(pid, r), r)
        map_b: dict[tuple[str, str, float, float], dict[str, Any]] = {}
        for r in inc_b:
            map_b.setdefault(rec_key(pid, r), r)

        ka, kb = set(map_a), set(map_b)
        inter = ka & kb
        a_only = sorted(ka - kb)
        b_only = sorted(kb - ka)
        all_keys_a |= ka
        all_keys_b |= kb

        for bucket_map, bucket_key in ((stratum_stats, stratum), (journal_stats, journal)):
            bucket_map[bucket_key]["papers"] += 1
            bucket_map[bucket_key]["a"] += len(ka)
            bucket_map[bucket_key]["b"] += len(kb)
            bucket_map[bucket_key]["tp"] += len(inter)

        if a_only or b_only:
            disagreements.append({
                "paper_id": pid,
                "stratum": stratum,
                "journal": journal,
                "a_only": [map_a[k] for k in a_only],
                "b_only": [map_b[k] for k in b_only],
                "resolved_by_override": pid in overrides,
            })

        adj_inc: list[dict[str, Any]] = []
        if pid in overrides:
            for rec in _extract_included(overrides[pid]):
                row = {
                    "paper_id": pid, "stratum": stratum, "journal": journal,
                    "scientificName": rec["scientificName"].strip(),
                    "verbatimLocality": (rec.get("verbatimLocality") or "").strip(),
                    "verbatimCoordinates": rec["verbatimCoordinates"].strip(),
                    "decimalLatitude": round(float(rec["decimalLatitude"]), 6),
                    "decimalLongitude": round(float(rec["decimalLongitude"]), 6),
                    "verbatimQuote": (rec.get("verbatimQuote") or "").strip(),
                    "annotation_status": ANNOTATION_STATUS,
                    "notes": (rec.get("notes") or "").strip(),
                    "ab_agreement": "adjudicated_override",
                    "adjudication_note": overrides[pid].get("note", "Adjudicated strictly against raw JATS XML."),
                }
                adj_inc.append(row)
                all_inc_rows.append(row)
        else:
            if a_only or b_only:
                raise RuntimeError(
                    f"Unresolved A/B disagreement in {pid}: A_only={a_only} B_only={b_only}. "
                    f"Adjudicate strictly against raw XML in {overrides_path} first."
                )
            for k in sorted(inter):
                ra, rb = map_a[k], map_b[k]
                la = (ra.get("verbatimLocality") or "").strip()
                lb = (rb.get("verbatimLocality") or "").strip()
                if la != lb:
                    locality_diffs.append({
                        "paper_id": pid, "scientificName": ra["scientificName"],
                        "verbatimCoordinates": ra["verbatimCoordinates"], "a": la, "b": lb,
                    })
                    note = f"Minor verbatimLocality phrasing diff (kept A): A='{la}' | B='{lb}'"
                else:
                    note = "Exact agreement on taxon, locality, and coordinates."
                row = {
                    "paper_id": pid, "stratum": stratum, "journal": journal,
                    "scientificName": ra["scientificName"].strip(),
                    "verbatimLocality": la,
                    "verbatimCoordinates": ra["verbatimCoordinates"].strip(),
                    "decimalLatitude": round(float(ra["decimalLatitude"]), 6),
                    "decimalLongitude": round(float(ra["decimalLongitude"]), 6),
                    "verbatimQuote": (ra.get("verbatimQuote") or "").strip(),
                    "annotation_status": ANNOTATION_STATUS,
                    "notes": (ra.get("notes") or "").strip(),
                    "ab_agreement": "exact_species_coord",
                    "adjudication_note": note,
                }
                adj_inc.append(row)
                all_inc_rows.append(row)

        seen_exc: dict[tuple[str, str], dict[str, Any]] = {}
        for side, items in (("a", exc_a), ("b", exc_b)):
            for e in items:
                vc = e.get("verbatimCoordinates", "")
                rs = e.get("reason", "")
                dt = e.get("detail", "")
                ek = (norm_coord(vc), rs)
                if ek not in seen_exc:
                    seen_exc[ek] = {
                        "paper_id": pid, "stratum": stratum, "journal": journal,
                        "verbatimCoordinates": vc, "reason_a": "", "reason_b": "",
                        "adjudicated_reason": rs, "detail": dt,
                    }
                seen_exc[ek][f"reason_{side}"] = rs
        adj_exc = list(seen_exc.values())
        for er in adj_exc:
            if er["reason_a"] != er["reason_b"]:
                excl_diffs.append(er)
            all_exc_rows.append(er)

        adj_papers[pid] = {
            "stratum": stratum, "journal": journal, "pmcid": mrow["pmcid"], "doi": mrow["doi"],
            "relative_path": mrow["relative_path"], "sha256": disk_sha,
            "included_count": len(adj_inc), "excluded_count": len(adj_exc),
            "iaa": prf(len(inter), len(ka), len(kb)),
            "included": adj_inc, "excluded_coordinates": adj_exc,
        }
        paper_summary.append({
            "paper_id": pid, "stratum": stratum, "journal": journal, "pmcid": mrow["pmcid"],
            "doi": mrow["doi"], "n_a": len(ka), "n_b": len(kb), "gt": len(adj_inc),
            "excluded": len(adj_exc), "scanned_points": int(mrow["scanned_points"]),
            "tables": int(mrow["tables"]), "f1_ab": prf(len(inter), len(ka), len(kb))["f1"],
        })

        with (dest_gt_dir / f"{pid}.csv").open("w", encoding="utf-8", newline="") as fh:
            w = csv.DictWriter(fh, fieldnames=CSV_FIELDNAMES)
            w.writeheader()
            for r in adj_inc:
                w.writerow({c: r[c] for c in CSV_FIELDNAMES})

    overall_iaa = prf(len(all_keys_a & all_keys_b), len(all_keys_a), len(all_keys_b))
    per_stratum = {k: prf(v["tp"], v["a"], v["b"]) | {"papers": v["papers"]} for k, v in sorted(stratum_stats.items())}
    per_journal = {k: prf(v["tp"], v["a"], v["b"]) | {"papers": v["papers"]} for k, v in sorted(journal_stats.items())}

    adjudication: dict[str, Any] = {
        "benchmark": f"oa_corpus_100/{split_name}",
        "date": cfg["date"],
        "annotation_status": ANNOTATION_STATUS,
        "annotated_before_viewing_predictions": True,
        "provenance": {
            "annotator_a": ann_a.get("metadata", {}),
            "annotator_b": ann_b.get("metadata", {}),
            "human_signoff_completed": False,
        },
        "iaa": {
            "overall": overall_iaa, "by_stratum": per_stratum, "by_journal": per_journal,
            "disagreements_count": len(disagreements),
            "minor_locality_diffs_count": len(locality_diffs), "excluded_logging_diffs_count": len(excl_diffs),
        },
        "disagreements": disagreements,
        "papers": adj_papers,
    }
    if cfg["frozen_commit"]:
        adjudication["strictly_untouched_frozen_model_commit"] = cfg["frozen_commit"]
    if cfg["pre_registered_commit"]:
        adjudication["pre_registered_split_commit"] = cfg["pre_registered_commit"]
    (dest_ann_dir / "adjudication.json").write_text(json.dumps(adjudication, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    lines = [
        f"# Inter-Annotator Agreement (IAA) Report — `oa_corpus_100/{split_name}`",
        "",
        f"- **Date:** {cfg['date']} | **Status:** `{ANNOTATION_STATUS}`",
        f"- **Leak-Free Guarantee:** {cfg['leak_note']}",
        "",
        f"> **MEE Scientific Integrity Caveat:** {cfg['annotators']} are independent, blind, read-only AI subagents. Agreement confirms protocol clarity and deterministic XML grounding, **but does not replace independent human-expert verification**.",
        "",
        "## Raw Overall & Per-Stratum IAA (Before Adjudication)",
        "",
        "| Stratum | Papers | A | B | TP | Precision | Recall | F1 | Jaccard |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for st, s in per_stratum.items():
        lines.append(f"| `{st}` | {s['papers']} | {s['n_a']} | {s['n_b']} | {s['tp']} | {s['precision']:.3f} | {s['recall']:.3f} | {s['f1']:.3f} | {s['jaccard']:.3f} |")
    lines.append(f"| **Overall** | **{len(expected_ids)}** | **{overall_iaa['n_a']}** | **{overall_iaa['n_b']}** | **{overall_iaa['tp']}** | **{overall_iaa['precision']:.3f}** | **{overall_iaa['recall']:.3f}** | **{overall_iaa['f1']:.3f}** | **{overall_iaa['jaccard']:.3f}** |")

    lines += ["", "## By Journal / Publisher", "", "| Journal | Papers | A | B | TP | F1 |", "|---|---:|---:|---:|---:|---:|"]
    for j, s in per_journal.items():
        lines.append(f"| {j} | {s['papers']} | {s['n_a']} | {s['n_b']} | {s['tp']} | {s['f1']:.3f} |")

    lines += ["", "## Per-Paper Summary", "", "| paper_id | stratum | journal | A | B | GT | excl | scanned_pts | tables | A/B F1 |", "|---|---|---|---:|---:|---:|---:|---:|---:|---:|"]
    for p in paper_summary:
        lines.append(f"| `{p['paper_id']}` | `{p['stratum']}` | {p['journal']} | {p['n_a']} | {p['n_b']} | {p['gt']} | {p['excluded']} | {p['scanned_points']} | {p['tables']} | {p['f1_ab']:.3f} |")

    lines += ["", f"Substantive disagreements adjudicated via raw XML: `{len(disagreements)}` | minor `verbatimLocality` phrasing diffs: `{len(locality_diffs)}` | `excluded_coordinates` logging diffs: `{len(excl_diffs)}`.", ""]
    (dest_ann_dir / "iaa_report.md").write_text("\n".join(lines), encoding="utf-8")

    wb = openpyxl.Workbook()
    hfont = Font(bold=True, color="FFFFFF")
    hfill = PatternFill(start_color="1F4E78", end_color="1F4E78", fill_type="solid")
    dfill = PatternFill(start_color="FFF2CC", end_color="FFF2CC", fill_type="solid")
    wrap = Alignment(vertical="top", wrap_text=True)

    ws1 = wb.active
    ws1.title = "Included_Records_Review"
    c1 = ["paper_id", "stratum", "journal", "scientificName", "verbatimLocality", "verbatimCoordinates", "decimalLatitude", "decimalLongitude", "verbatimQuote", "adjudication_note", "human_signoff", "human_comment"]
    ws1.append(c1)
    for i in range(1, len(c1) + 1):
        cell = ws1.cell(1, i); cell.font = hfont; cell.fill = hfill; cell.alignment = Alignment(vertical="center", wrap_text=True)
    for ri, r in enumerate(all_inc_rows, 2):
        ws1.append([r.get(k, "") for k in c1[:-2]] + ["", ""])
        highlight = r["ab_agreement"] != "exact_species_coord" or r["adjudication_note"].startswith("Minor")
        for ci in range(1, len(c1) + 1):
            c = ws1.cell(ri, ci); c.alignment = wrap
            if highlight and ci in (5, 10):
                c.fill = dfill
    ws1.freeze_panes = "A2"
    ws1.auto_filter.ref = f"A1:{get_column_letter(len(c1))}{len(all_inc_rows) + 1}"
    for i, w in enumerate([34, 24, 24, 26, 40, 26, 13, 13, 52, 40, 14, 28], 1):
        ws1.column_dimensions[get_column_letter(i)].width = w

    ws2 = wb.create_sheet("Excluded_Coordinates_Audit")
    c2 = ["paper_id", "stratum", "journal", "verbatimCoordinates", "reason_a", "reason_b", "adjudicated_reason", "detail", "human_signoff", "human_comment"]
    ws2.append(c2)
    for i in range(1, len(c2) + 1):
        cell = ws2.cell(1, i); cell.font = hfont; cell.fill = hfill
    for ri, r in enumerate(all_exc_rows, 2):
        ws2.append([r.get(k, "") for k in c2[:-2]] + ["", ""])
        for ci in range(1, len(c2) + 1):
            ws2.cell(ri, ci).alignment = wrap
    ws2.freeze_panes = "A2"
    ws2.auto_filter.ref = f"A1:{get_column_letter(len(c2))}{len(all_exc_rows) + 1}"
    for i, w in enumerate([34, 24, 24, 30, 16, 16, 18, 56, 14, 28], 1):
        ws2.column_dimensions[get_column_letter(i)].width = w

    ws3 = wb.create_sheet("Summary_and_Protocol")
    ws3.append([f"oa_corpus_100/{split_name} Human Spot-Check Packet", ""])
    ws3.cell(1, 1).font = Font(bold=True, size=14)
    ws3.append(["Annotation Status", ANNOTATION_STATUS])
    ws3.append(["Total Papers", len(expected_ids)])
    ws3.append(["Total Included GT Rows", len(all_inc_rows)])
    ws3.append(["Total Excluded Audit Rows", len(all_exc_rows)])
    ws3.append(["Raw A/B Exact Match F1", overall_iaa["f1"]])
    ws3.append(["Instructions", "Mark 'accept', 'edit', or 'reject' in human_signoff on both review sheets, then run tools/verify/apply_human_signoff.py --apply."])
    ws3.append(["", ""])
    ws3.append(["paper_id", "stratum", "journal", "pmcid", "doi", "gt", "excluded", "scanned_points", "tables", "f1_ab"])
    hr = ws3.max_row
    for i in range(1, 11):
        c = ws3.cell(hr, i); c.font = hfont; c.fill = hfill
    for p in paper_summary:
        ws3.append([p["paper_id"], p["stratum"], p["journal"], p["pmcid"], p["doi"], p["gt"], p["excluded"], p["scanned_points"], p["tables"], p["f1_ab"]])
    for i, w in enumerate([36, 26, 24, 14, 30, 6, 10, 15, 8, 8], 1):
        ws3.column_dimensions[get_column_letter(i)].width = w

    xlsx_path = dest_ann_dir / str(cfg["xlsx"])
    wb.save(xlsx_path)

    print(f"OK: {split_name} built ({len(all_inc_rows)} included, {len(all_exc_rows)} excluded, {len(expected_ids)} CSVs)")
    print(f"    Raw IAA: A={overall_iaa['n_a']} B={overall_iaa['n_b']} TP={overall_iaa['tp']} F1={overall_iaa['f1']:.3f} Jaccard={overall_iaa['jaccard']:.3f}")
    print(f"    disagreements={len(disagreements)}, minor locality diffs={len(locality_diffs)}, excl diffs={len(excl_diffs)}")
    print(f"    wrote: {xlsx_path}")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--split",
        required=True,
        choices=list(SPLIT_CONFIGS.keys()),
        help="Split to build from its annotation/{annotator_a,annotator_b}.json files.",
    )
    parser.add_argument(
        "--out-dir",
        type=Path,
        default=None,
        help="Optional output directory (defaults to benchmarks/oa_corpus_100/<split>).",
    )
    args = parser.parse_args()
    return build_split(args.split, out_dir=args.out_dir)


if __name__ == "__main__":
    raise SystemExit(main())
