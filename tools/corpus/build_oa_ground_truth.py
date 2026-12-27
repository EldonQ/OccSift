"""Build adjudicated ground truth, IAA report, and human spot-check Excel packet
from immutable blind dual-subagent annotations for benchmarks/oa_expanded_v1.

Status of every generated ground-truth row:
    dual_subagent_adjudicated_pending_human_signoff
"""

from __future__ import annotations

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

CORPUS_DIR = ROOT / "benchmarks" / "oa_expanded_v1"
ANNOTATION_DIR = CORPUS_DIR / "annotation"
GT_DIR = CORPUS_DIR / "ground_truth"
MANIFEST_PATH = CORPUS_DIR / "manifest.csv"
ANNOTATOR_A_PATH = ANNOTATION_DIR / "annotator_a.json"
ANNOTATOR_B_PATH = ANNOTATION_DIR / "annotator_b.json"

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

BOUNDARY_ADJUDICATIONS = [
    {
        "paper_id": "plants_pmc13883044_2026",
        "verbatimCoordinates": "18°43'27.45\"N, 110°04'51.00\"E",
        "taxon": "Wenchengia alternifolia",
        "decision": "exclude (comparative_material)",
        "rationale": "Verified in XML under 'Additional specimens examined': 2018 Hainan herbarium voucher ZXX 18078 (KUN1437648!) of non-focal congener examined solely for morphological comparison with the new Vietnamese species W. oblongifolia.",
    },
    {
        "paper_id": "plants_pmc13887143_2026",
        "verbatimCoordinates": "22°56'23.19\"N, 106°30'30.71\"E",
        "taxon": "Breynia tsiangii",
        "decision": "exclude (comparative_material)",
        "rationale": "Verified in XML under 'Additional specimens examined': 2013 Guangxi voucher H. Z. Lü et al. 451025130315065LY (GXMG0104876) of comparative congener B. tsiangii; Jinping holotype (1959) of B. austroyunnanensis lacks printed coordinates and is omitted.",
    },
    {
        "paper_id": "fungi_pmc13839318_2026",
        "verbatimCoordinates": "30°41'N, 120°20'E; 30°42'N, 120°20'E",
        "taxon": "Ophiocordyceps sporangifera",
        "decision": "include (co-occurring focal fungal taxon)",
        "rationale": "Verified in XML: O. sporangifera is explicitly treated as a focal new Blattodea-host fungal taxon in this study with newly collected, morphologically examined, and DNA-sequenced vouchers (GMB 3220, GMB 3216, and DNA-confirmed stroma alongside P. sporangifericola holotype GMB 3221). Cockroach hosts (Margattea paratransversa, Margattea sp., Ectobiidae) and unidentified Ophiocordyceps sp. remain excluded.",
    },
    {
        "paper_id": "vertebrates_marine_pmc13831273_2026",
        "verbatimCoordinates": "00°51'N, 112°06'E; 01°03'N, 113°02'E (Distribution repeat); 7 Appendix 1 vouchers",
        "taxon": "Trimeresurus spp.",
        "decision": "exclude (distribution_only / duplicate / comparative_material)",
        "rationale": "Verified in XML: Lake Sentarum N.P. (00°51'N, 112°06'E) is speculative biogeographic discussion ('might well inhabit'); 01°03'N, 113°02'E in Distribution repeats the holotype type locality; 7 Appendix 1 coordinates belong to historical museum vouchers (among 332 preserved specimens) examined for morphological comparison (T. albolabris fario, T. hageni x3, T. sabahi sabahi, T. sumatranus x2).",
    },
]


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def norm_coord_str(val: str) -> str:
    return (
        val.replace("’", "'")
        .replace("′", "'")
        .replace("″", '"')
        .replace("”", '"')
        .replace("“", '"')
        .replace("–", "-")
        .replace("—", "-")
        .strip()
        .lower()
    )


def record_key(paper_id: str, rec: dict[str, Any]) -> tuple[str, str, float, float]:
    return (
        paper_id,
        _norm_species(rec["scientificName"]),
        round(float(rec["decimalLatitude"]), 4),
        round(float(rec["decimalLongitude"]), 4),
    )


def compute_prf(n_tp: int, n_a: int, n_b: int) -> dict[str, Any]:
    if n_a == 0 and n_b == 0:
        return {
            "n_a": 0,
            "n_b": 0,
            "tp": 0,
            "a_only": 0,
            "b_only": 0,
            "precision": 1.0,
            "recall": 1.0,
            "f1": 1.0,
            "jaccard": 1.0,
            "note": "exact_empty_agreement",
        }
    precision = n_tp / n_a if n_a else 0.0
    recall = n_tp / n_b if n_b else 0.0
    f1 = (2 * precision * recall / (precision + recall)) if (precision + recall) else 0.0
    union = n_a + n_b - n_tp
    jaccard = n_tp / union if union else 1.0
    return {
        "n_a": n_a,
        "n_b": n_b,
        "tp": n_tp,
        "a_only": n_a - n_tp,
        "b_only": n_b - n_tp,
        "precision": round(precision, 6),
        "recall": round(recall, 6),
        "f1": round(f1, 6),
        "jaccard": round(jaccard, 6),
    }


def adjudicate_excl_reason(reason_a: str | None, reason_b: str | None) -> tuple[str, str]:
    if reason_a == reason_b and reason_a is not None:
        return reason_a, ""
    if reason_a and not reason_b:
        return reason_a, f"Logged only by Annotator A ({reason_a})."
    if reason_b and not reason_a:
        return reason_b, f"Logged only by Annotator B ({reason_b}); Annotator A noted collapsed duplicates inside included notes."
    # Both present, different label
    pair = {reason_a, reason_b}
    if pair == {"duplicate", "distribution_only"}:
        return (
            "distribution_only",
            f"Label difference (A={reason_a}, B={reason_b}); adjudicated as distribution_only (study-site coordinate range spanning exact specimen points).",
        )
    if pair == {"missing_species", "host_association"}:
        return (
            "host_association",
            f"Label difference (A={reason_a}, B={reason_b}); adjudicated as host_association (associated fungal host Ophiocordyceps sp., also lacking species epithet).",
        )
    return (
        reason_a or reason_b or "other",
        f"Label difference (A={reason_a}, B={reason_b}); retained Annotator A label pending human review.",
    )


def main() -> None:
    with MANIFEST_PATH.open("r", encoding="utf-8-sig", newline="") as fh:
        manifest_rows = list(csv.DictReader(fh))

    ann_a = json.loads(ANNOTATOR_A_PATH.read_text(encoding="utf-8"))
    ann_b = json.loads(ANNOTATOR_B_PATH.read_text(encoding="utf-8"))
    papers_a = ann_a["papers"]
    papers_b = ann_b["papers"]

    manifest_ids = [r["paper_id"] for r in manifest_rows]
    assert set(manifest_ids) == set(papers_a.keys()), "Annotator A paper IDs mismatch manifest"
    assert set(manifest_ids) == set(papers_b.keys()), "Annotator B paper IDs mismatch manifest"

    all_keys_a: set[tuple[str, str, float, float]] = set()
    all_keys_b: set[tuple[str, str, float, float]] = set()
    group_counts: dict[str, dict[str, int]] = defaultdict(lambda: {"a": 0, "b": 0, "tp": 0, "papers": 0})
    locality_diffs: list[dict[str, str]] = []
    excl_diffs: list[dict[str, str]] = []

    adjudicated_papers: dict[str, Any] = {}
    GT_DIR.mkdir(parents=True, exist_ok=True)

    per_paper_summary: list[dict[str, Any]] = []
    all_included_rows: list[dict[str, Any]] = []
    all_excluded_rows: list[dict[str, Any]] = []

    for mrow in manifest_rows:
        pid = mrow["paper_id"]
        group = mrow["group"]
        xml_path = CORPUS_DIR / mrow["relative_path"]
        if not xml_path.is_file():
            raise FileNotFoundError(f"Missing XML file: {xml_path}")
        disk_sha = sha256_file(xml_path)
        if disk_sha != mrow["sha256"]:
            raise ValueError(f"SHA-256 mismatch for {pid}: disk={disk_sha} manifest={mrow['sha256']}")

        inc_a = papers_a[pid]["included"]
        inc_b = papers_b[pid]["included"]
        exc_a = papers_a[pid]["excluded_coordinates"]
        exc_b = papers_b[pid]["excluded_coordinates"]

        map_a = {record_key(pid, r): r for r in inc_a}
        map_b = {record_key(pid, r): r for r in inc_b}
        assert len(map_a) == len(inc_a), f"Duplicate key inside Annotator A for {pid}"
        assert len(map_b) == len(inc_b), f"Duplicate key inside Annotator B for {pid}"

        keys_a = set(map_a.keys())
        keys_b = set(map_b.keys())
        inter = keys_a & keys_b
        all_keys_a |= keys_a
        all_keys_b |= keys_b

        group_counts[group]["papers"] += 1
        group_counts[group]["a"] += len(keys_a)
        group_counts[group]["b"] += len(keys_b)
        group_counts[group]["tp"] += len(inter)

        if keys_a != keys_b:
            raise RuntimeError(
                f"Unexpected A/B species-coord disagreement in {pid}: A_only={keys_a - keys_b}, B_only={keys_b - keys_a}"
            )

        # Build adjudicated included records preserving Annotator A order
        adj_included: list[dict[str, Any]] = []
        for rec_a in inc_a:
            k = record_key(pid, rec_a)
            rec_b = map_b[k]
            loc_a = rec_a["verbatimLocality"].strip()
            loc_b = rec_b["verbatimLocality"].strip()
            if loc_a != loc_b:
                note_loc = (
                    f"Minor verbatimLocality phrasing difference (kept A with explicit country/site/station context): "
                    f"A='{loc_a}' | B='{loc_b}'"
                )
                locality_diffs.append(
                    {
                        "paper_id": pid,
                        "scientificName": rec_a["scientificName"],
                        "verbatimCoordinates": rec_a["verbatimCoordinates"],
                        "locality_a": loc_a,
                        "locality_b": loc_b,
                    }
                )
            else:
                note_loc = "Exact agreement on taxon, locality, and coordinates."

            row = {
                "paper_id": pid,
                "group": group,
                "scientificName": rec_a["scientificName"].strip(),
                "verbatimLocality": loc_a,
                "verbatimCoordinates": rec_a["verbatimCoordinates"].strip(),
                "decimalLatitude": round(float(rec_a["decimalLatitude"]), 6),
                "decimalLongitude": round(float(rec_a["decimalLongitude"]), 6),
                "verbatimQuote": rec_a["verbatimQuote"].strip(),
                "annotation_status": ANNOTATION_STATUS,
                "notes": rec_a.get("notes", "").strip(),
                "ab_agreement": "exact_species_coord",
                "adjudication_note": note_loc,
            }
            adj_included.append(row)
            all_included_rows.append(row)

        # Unify excluded_coordinates by (norm_coord, semantic bucket)
        # Preserve multi-reason exclusions (e.g. host_association vs duplicate vs missing_species)
        def excl_bucket(e: dict[str, Any]) -> tuple[str, str]:
            r = e["reason"]
            if r == "duplicate":
                bucket = "duplicate"
            elif r in {"comparative_material", "distribution_only"}:
                bucket = r
            elif r in {"host_association", "missing_species"}:
                if "ophiocordyceps sp." in e.get("detail", "").lower():
                    bucket = "unidentified_fungal_host"
                else:
                    bucket = "host_association"
            else:
                bucket = r
            return (norm_coord_str(e["verbatimCoordinates"]), bucket)

        excl_map_a: dict[tuple[str, str], dict[str, Any]] = {}
        for e in exc_a:
            excl_map_a[excl_bucket(e)] = e
        excl_map_b: dict[tuple[str, str], dict[str, Any]] = {}
        for e in exc_b:
            excl_map_b[excl_bucket(e)] = e

        # Special merge for fungi_pmc13839287_2026 coordinate range labeled duplicate by A vs distribution_only by B
        if pid == "fungi_pmc13839287_2026":
            range_key_a = next((k for k in excl_map_a if "–" in k[0] or "-" in k[0]), None)
            range_key_b = next((k for k in excl_map_b if "–" in k[0] or "-" in k[0]), None)
            if range_key_a and range_key_b and range_key_a != range_key_b:
                ea_item = excl_map_a.pop(range_key_a)
                eb_item = excl_map_b.pop(range_key_b)
                unified_key = (range_key_b[0], "study_site_range")
                excl_map_a[unified_key] = ea_item
                excl_map_b[unified_key] = eb_item

        # Special merge for fungi_pmc13839318_2026 Ophiocordyceps sp. noted inside host_association detail by B
        if pid == "fungi_pmc13839318_2026":
            uk = next((k for k in excl_map_a if k[1] == "unidentified_fungal_host"), None)
            hk = next((k for k in excl_map_b if k[0] == norm_coord_str("30°42'N, 120°20'E") and k[1] == "unidentified_fungal_host"), None)
            if uk and hk:
                # Already matched; also keep separate cockroach host entry for 30°42'N
                pass

        all_excl_keys = list(dict.fromkeys(list(excl_map_a.keys()) + list(excl_map_b.keys())))
        adj_excluded: list[dict[str, Any]] = []
        for ek in all_excl_keys:
            ea = excl_map_a.get(ek)
            eb = excl_map_b.get(ek)
            ra = ea["reason"] if ea else None
            rb = eb["reason"] if eb else None
            adj_reason, adj_note = adjudicate_excl_reason(ra, rb)
            if ra != rb:
                excl_diffs.append(
                    {
                        "paper_id": pid,
                        "verbatimCoordinates": (ea or eb)["verbatimCoordinates"],
                        "reason_a": ra or "(not logged separately)",
                        "reason_b": rb or "(not logged separately)",
                        "adjudicated_reason": adj_reason,
                        "note": adj_note,
                    }
                )
            detail = (ea or eb)["detail"]
            if ea and eb and ea["detail"] != eb["detail"]:
                detail = f"A: {ea['detail']} | B: {eb['detail']}"
            erow = {
                "paper_id": pid,
                "group": group,
                "verbatimCoordinates": (ea or eb)["verbatimCoordinates"],
                "reason_a": ra or "",
                "reason_b": rb or "",
                "adjudicated_reason": adj_reason,
                "detail": detail,
                "adjudication_note": adj_note or "Exact agreement on exclusion reason.",
            }
            adj_excluded.append(erow)
            all_excluded_rows.append(erow)

        adjudicated_papers[pid] = {
            "group": group,
            "pmcid": mrow["pmcid"],
            "doi": mrow["doi"],
            "title": mrow["title"],
            "relative_path": mrow["relative_path"],
            "sha256": disk_sha,
            "scanned_points_manifest": int(mrow["scanned_points"]),
            "included_count": len(adj_included),
            "excluded_count": len(adj_excluded),
            "iaa_included": compute_prf(len(inter), len(keys_a), len(keys_b)),
            "included": adj_included,
            "excluded_coordinates": adj_excluded,
        }

        per_paper_summary.append(
            {
                "paper_id": pid,
                "group": group,
                "pmcid": mrow["pmcid"],
                "doi": mrow["doi"],
                "n_a": len(keys_a),
                "n_b": len(keys_b),
                "tp": len(inter),
                "adjudicated_included": len(adj_included),
                "excluded_logged": len(adj_excluded),
                "scanned_points_manifest": int(mrow["scanned_points"]),
                "f1_ab": compute_prf(len(inter), len(keys_a), len(keys_b))["f1"],
            }
        )

        # Write ground_truth/<paper_id>.csv
        csv_path = GT_DIR / f"{pid}.csv"
        with csv_path.open("w", encoding="utf-8", newline="") as fh:
            writer = csv.DictWriter(fh, fieldnames=CSV_FIELDNAMES)
            writer.writeheader()
            for r in adj_included:
                writer.writerow({col: r[col] for col in CSV_FIELDNAMES})

    overall_iaa = compute_prf(len(all_keys_a & all_keys_b), len(all_keys_a), len(all_keys_b))
    per_group_iaa = {
        g: compute_prf(c["tp"], c["a"], c["b"]) | {"papers": c["papers"]}
        for g, c in group_counts.items()
    }

    adjudication = {
        "benchmark": "oa_expanded_v1",
        "date": "2026-12-25",
        "annotation_status": ANNOTATION_STATUS,
        "provenance": {
            "annotator_a": ann_a["metadata"],
            "annotator_b": ann_b["metadata"],
            "adjudicator": "parent_agent_xml_verified",
            "human_signoff_completed": False,
            "human_spotcheck_packet": "benchmarks/oa_expanded_v1/annotation/human_spotcheck_packet.xlsx",
        },
        "scope": (
            "Primary target-study occurrences with explicitly printed latitude-longitude pairs "
            "(matching benchmarks/clean_final_v1/source_only_audit_notes.md). Duplicate vouchers/lots "
            "sharing the same (species, coordinate) are collapsed; comparative/historical museum vouchers, "
            "distribution-only ranges or speculative mentions, and non-focal host organisms are excluded."
        ),
        "iaa": {
            "matching_key": "(paper_id, norm_species, round(decimalLatitude, 4), round(decimalLongitude, 4))",
            "overall": overall_iaa,
            "per_group": per_group_iaa,
            "minor_locality_phrasing_diffs_count": len(locality_diffs),
            "minor_locality_phrasing_diffs": locality_diffs,
            "excluded_logging_diffs_count": len(excl_diffs),
            "excluded_logging_diffs": excl_diffs,
        },
        "boundary_case_adjudications": BOUNDARY_ADJUDICATIONS,
        "papers": adjudicated_papers,
    }

    adj_path = ANNOTATION_DIR / "adjudication.json"
    adj_path.write_text(json.dumps(adjudication, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    # Write iaa_report.md
    lines = [
        "# Inter-Annotator Agreement (IAA) & Adjudication Report — `oa_expanded_v1`",
        "",
        f"- **Date:** 2026-12-25",
        f"- **Annotation Status:** `{ANNOTATION_STATUS}`",
        "- **Human Sign-Off Completed:** `false` (packet ready at `human_spotcheck_packet.xlsx`)",
        "",
        "> **MEE Scientific Integrity Caveat:** Annotator A and Annotator B are independent, blind, read-only AI subagents that were isolated from each other and from `src/`, `benchmarks/runs/`, and `output/`. High inter-annotator agreement (`F1 = 1.000`, `Jaccard = 1.000`) confirms protocol clarity and deterministic XML grounding, **but does not replace independent human-expert verification**, because two agents from the same model family can share systematic blind spots. Before citing this benchmark as human-verified in a published *Methods in Ecology and Evolution* manuscript, complete spot-check sign-off in `human_spotcheck_packet.xlsx`.",
        "",
        "## Provenance",
        "",
        "| Role | Identifier | Blind To |",
        "|---|---|---|",
        f"| Annotator A (Plants & Fungi) | `{ann_a['metadata']['subagent_ids']['plants_fungi']}` | `src/`, `benchmarks/runs/`, `output/`, Annotator B |",
        f"| Annotator A (Vertebrates/Marine & Negatives) | `{ann_a['metadata']['subagent_ids']['vertebrates_marine_negatives']}` | `src/`, `benchmarks/runs/`, `output/`, Annotator B |",
        f"| Annotator B (Plants & Fungi) | `{ann_b['metadata']['subagent_ids']['plants_fungi']}` | `src/`, `benchmarks/runs/`, `output/`, Annotator A |",
        f"| Annotator B (Vertebrates/Marine & Negatives) | `{ann_b['metadata']['subagent_ids']['vertebrates_marine_negatives']}` | `src/`, `benchmarks/runs/`, `output/`, Annotator A |",
        "| Adjudicator | Direct raw JATS XML verification | All predictions |",
        "",
        "## Overall & Per-Kingdom IAA (Exact Species + Coordinate Match)",
        "",
        "Matching key: `(paper_id, norm_species, round(decimalLatitude, 4), round(decimalLongitude, 4))`.",
        "",
        "| Group | Papers | Annotator A | Annotator B | Exact Match (TP) | A-only | B-only | Precision | Recall | F1 | Jaccard |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for g in ["plants", "fungi", "vertebrates_marine", "negative_controls"]:
        s = per_group_iaa[g]
        lines.append(
            f"| {g} | {s['papers']} | {s['n_a']} | {s['n_b']} | {s['tp']} | {s['a_only']} | {s['b_only']} | "
            f"{s['precision']:.3f} | {s['recall']:.3f} | {s['f1']:.3f} | {s['jaccard']:.3f} |"
        )
    lines.append(
        f"| **Overall** | **12** | **{overall_iaa['n_a']}** | **{overall_iaa['n_b']}** | **{overall_iaa['tp']}** | "
        f"**{overall_iaa['a_only']}** | **{overall_iaa['b_only']}** | **{overall_iaa['precision']:.3f}** | "
        f"**{overall_iaa['recall']:.3f}** | **{overall_iaa['f1']:.3f}** | **{overall_iaa['jaccard']:.3f}** |"
    )

    lines += [
        "",
        "## Per-Paper Summary",
        "",
        "| Group | paper_id | PMCID | DOI | A | B | GT Included | Excluded Logged | Manifest `scanned_points` | A/B F1 |",
        "|---|---|---|---|---:|---:|---:|---:|---:|---:|",
    ]
    for p in per_paper_summary:
        lines.append(
            f"| {p['group']} | `{p['paper_id']}` | {p['pmcid']} | {p['doi']} | {p['n_a']} | {p['n_b']} | "
            f"{p['adjudicated_included']} | {p['excluded_logged']} | {p['scanned_points_manifest']} | {p['f1_ab']:.3f} |"
        )

    lines += [
        "",
        "## Minor Non-Substantive Differences",
        "",
        f"1. **`verbatimLocality` phrasing differences ({len(locality_diffs)} records):** Exact taxon and coordinates matched on all 38 records. Minor phrasing differences involved whether contextual country (`Haiti, `), sampling-site label (`(Sampling site 1/2)`), or marine station number (`station 383/362/356/381`) appeared in `verbatimLocality` versus `notes`. Adjudication retained Annotator A's canonical strings because they preserve explicit country, site, and station context.",
        "",
    ]
    if locality_diffs:
        lines += [
            "| paper_id | scientificName | verbatimCoordinates | Annotator A | Annotator B |",
            "|---|---|---|---|---|",
        ]
        for d in locality_diffs:
            lines.append(
                f"| `{d['paper_id']}` | *{d['scientificName']}* | `{d['verbatimCoordinates']}` | {d['locality_a']} | {d['locality_b']} |"
            )
        lines.append("")

    lines += [
        f"2. **`excluded_coordinates` logging differences ({len(excl_diffs)} entries):**",
        "",
        "| paper_id | verbatimCoordinates | Reason A | Reason B | Adjudicated | Note |",
        "|---|---|---|---|---|---|",
    ]
    for d in excl_diffs:
        lines.append(
            f"| `{d['paper_id']}` | `{d['verbatimCoordinates']}` | `{d['reason_a']}` | `{d['reason_b']}` | `{d['adjudicated_reason']}` | {d['note']} |"
        )

    lines += [
        "",
        "## Boundary-Case Adjudications (Verified Against Raw JATS XML)",
        "",
        "| paper_id | Taxon | Coordinates | Decision | Rationale |",
        "|---|---|---|---|---|",
    ]
    for b in BOUNDARY_ADJUDICATIONS:
        lines.append(
            f"| `{b['paper_id']}` | {b['taxon']} | `{b['verbatimCoordinates']}` | **{b['decision']}** | {b['rationale']} |"
        )

    lines += [
        "",
        "## Files Produced",
        "",
        "- `benchmarks/oa_expanded_v1/annotation/annotator_a.json` (immutable raw Annotator A)",
        "- `benchmarks/oa_expanded_v1/annotation/annotator_b.json` (immutable raw Annotator B)",
        "- `benchmarks/oa_expanded_v1/annotation/adjudication.json` (adjudicated records + SHA-256 lock)",
        "- `benchmarks/oa_expanded_v1/annotation/human_spotcheck_packet.xlsx` (ready for human sign-off)",
        "- `benchmarks/oa_expanded_v1/ground_truth/<paper_id>.csv` (12 DwC CSVs; 38 rows total; 3 negative controls header-only)",
        "",
    ]

    iaa_path = ANNOTATION_DIR / "iaa_report.md"
    iaa_path.write_text("\n".join(lines), encoding="utf-8")

    # Write human_spotcheck_packet.xlsx
    wb = openpyxl.Workbook()
    header_font = Font(bold=True, color="FFFFFF")
    header_fill = PatternFill(start_color="1F4E78", end_color="1F4E78", fill_type="solid")
    diff_fill = PatternFill(start_color="FFF2CC", end_color="FFF2CC", fill_type="solid")
    wrap_top = Alignment(vertical="top", wrap_text=True)

    # Sheet 1: Included_Records_Review
    ws1 = wb.active
    ws1.title = "Included_Records_Review"
    s1_cols = [
        "paper_id",
        "group",
        "scientificName",
        "verbatimLocality",
        "verbatimCoordinates",
        "decimalLatitude",
        "decimalLongitude",
        "verbatimQuote",
        "ab_agreement",
        "adjudication_note",
        "human_signoff",
        "human_comment",
    ]
    ws1.append(s1_cols)
    for col_idx in range(1, len(s1_cols) + 1):
        cell = ws1.cell(row=1, column=col_idx)
        cell.font = header_font
        cell.fill = header_fill
        cell.alignment = Alignment(vertical="center", wrap_text=True)

    for r_idx, row in enumerate(all_included_rows, start=2):
        values = [row.get(c, "") for c in s1_cols[:-2]] + ["", ""]
        ws1.append(values)
        is_minor_diff = row["adjudication_note"].startswith("Minor")
        for col_idx in range(1, len(s1_cols) + 1):
            c = ws1.cell(row=r_idx, column=col_idx)
            c.alignment = wrap_top
            if is_minor_diff and col_idx in (4, 10):
                c.fill = diff_fill

    ws1.freeze_panes = "A2"
    ws1.auto_filter.ref = f"A1:{get_column_letter(len(s1_cols))}{len(all_included_rows) + 1}"
    s1_widths = [34, 18, 28, 42, 26, 14, 14, 56, 20, 44, 16, 30]
    for i, w in enumerate(s1_widths, start=1):
        ws1.column_dimensions[get_column_letter(i)].width = w

    # Sheet 2: Excluded_Coordinates_Audit
    ws2 = wb.create_sheet("Excluded_Coordinates_Audit")
    s2_cols = [
        "paper_id",
        "group",
        "verbatimCoordinates",
        "reason_a",
        "reason_b",
        "adjudicated_reason",
        "detail",
        "adjudication_note",
        "human_signoff",
        "human_comment",
    ]
    ws2.append(s2_cols)
    for col_idx in range(1, len(s2_cols) + 1):
        cell = ws2.cell(row=1, column=col_idx)
        cell.font = header_font
        cell.fill = header_fill
        cell.alignment = Alignment(vertical="center", wrap_text=True)

    for r_idx, row in enumerate(all_excluded_rows, start=2):
        values = [row.get(c, "") for c in s2_cols[:-2]] + ["", ""]
        ws2.append(values)
        is_diff = row["reason_a"] != row["reason_b"]
        for col_idx in range(1, len(s2_cols) + 1):
            c = ws2.cell(row=r_idx, column=col_idx)
            c.alignment = wrap_top
            if is_diff and col_idx in (4, 5, 6, 8):
                c.fill = diff_fill

    ws2.freeze_panes = "A2"
    ws2.auto_filter.ref = f"A1:{get_column_letter(len(s2_cols))}{len(all_excluded_rows) + 1}"
    s2_widths = [34, 18, 30, 18, 18, 20, 62, 42, 16, 30]
    for i, w in enumerate(s2_widths, start=1):
        ws2.column_dimensions[get_column_letter(i)].width = w

    # Sheet 3: Summary_and_Protocol
    ws3 = wb.create_sheet("Summary_and_Protocol")
    ws3.append(["oa_expanded_v1 Human Spot-Check Packet", ""])
    ws3.cell(row=1, column=1).font = Font(bold=True, size=14)
    ws3.append(["Annotation Status", ANNOTATION_STATUS])
    ws3.append(["Date", "2026-12-25"])
    ws3.append(["Total Papers", 12])
    ws3.append(["Total Included GT Rows", len(all_included_rows)])
    ws3.append(["Total Unified Excluded Rows", len(all_excluded_rows)])
    ws3.append(["A/B Exact Match F1", overall_iaa["f1"]])
    ws3.append(["A/B Jaccard", overall_iaa["jaccard"]])
    ws3.append(["", ""])
    ws3.append(["Human Verification Protocol", ""])
    ws3.cell(row=10, column=1).font = Font(bold=True, size=12)
    ws3.append(["1. Included_Records_Review", "For each row (especially yellow-highlighted minor phrasing diffs), verify scientificName, coordinates, and quote against the XML/article, then enter 'accept', 'edit', or 'reject' in human_signoff."])
    ws3.append(["2. Excluded_Coordinates_Audit", "Check excluded coordinates (comparative material, distribution ranges, hosts, duplicates) and mark 'accept' or 'include' in human_signoff."])
    ws3.append(["3. Key Boundary Cases", "Focus extra review on: (a) plants_pmc13883044_2026 W. alternifolia (excluded), (b) plants_pmc13887143_2026 B. tsiangii (excluded), (c) fungi_pmc13839318_2026 O. sporangifera (included), (d) vertebrates_marine_pmc13831273_2026 Appendix 1 (excluded)."])
    ws3.append(["4. Scientific Honesty", "Only after human sign-off is completed should annotation_status be promoted from dual_subagent_adjudicated_pending_human_signoff to human_verified."])
    ws3.append(["", ""])
    ws3.append(["paper_id", "group", "pmcid", "doi", "n_a", "n_b", "adjudicated_included", "excluded_logged", "scanned_points_manifest", "f1_ab"])
    hdr_row = ws3.max_row
    for col_idx in range(1, 11):
        c = ws3.cell(row=hdr_row, column=col_idx)
        c.font = header_font
        c.fill = header_fill
    for p in per_paper_summary:
        ws3.append([
            p["paper_id"], p["group"], p["pmcid"], p["doi"], p["n_a"], p["n_b"],
            p["adjudicated_included"], p["excluded_logged"], p["scanned_points_manifest"], p["f1_ab"],
        ])
    for i, w in enumerate([36, 20, 14, 30, 6, 6, 20, 16, 22, 10], start=1):
        ws3.column_dimensions[get_column_letter(i)].width = w
    for r in range(1, ws3.max_row + 1):
        for c in range(1, 3):
            ws3.cell(row=r, column=c).alignment = wrap_top

    xlsx_path = ANNOTATION_DIR / "human_spotcheck_packet.xlsx"
    wb.save(xlsx_path)

    print(f"OK: built adjudication ({len(all_included_rows)} included, {len(all_excluded_rows)} excluded)")
    print(f"    overall IAA: A={overall_iaa['n_a']} B={overall_iaa['n_b']} TP={overall_iaa['tp']} F1={overall_iaa['f1']:.3f} Jaccard={overall_iaa['jaccard']:.3f}")
    print(f"    minor locality diffs={len(locality_diffs)}, excluded logging diffs={len(excl_diffs)}")
    print(f"    wrote: {adj_path}")
    print(f"    wrote: {iaa_path}")
    print(f"    wrote: {xlsx_path}")
    print(f"    wrote: 12 CSVs under {GT_DIR}")


if __name__ == "__main__":
    main()
