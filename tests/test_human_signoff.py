"""Offline tests for scripts/review/apply_signoff.py and configs/benchmark_matrix.yaml."""

from __future__ import annotations

import csv
import importlib.util
import json
from pathlib import Path

import openpyxl
import pytest

from occsift.evaluation.benchmark import load_benchmark_matrix

ROOT = Path(__file__).resolve().parents[1]


def _load_signoff_module(name: str = "apply_signoff"):
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / "review" / f"{name}.py")
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_new_spotcheck_is_unsigned_and_refuses_overwrites(tmp_path: Path) -> None:
    builder = _load_signoff_module("build_spotcheck")
    scorer = _load_signoff_module("score_spotcheck")
    builder.build_workbook(tmp_path)
    workbook = tmp_path / "expert_spotcheck_104.xlsx"
    report = scorer.score_workbook(workbook, "test")
    assert report["pending_rows"] == report["total_rows"] == 104
    assert not report["human_signoff_completed"]
    assert builder.DEFAULT_OUT == scorer.DEFAULT_XLSX.parent == ROOT / "output" / "spotcheck"
    original = workbook.read_bytes()
    with pytest.raises(FileExistsError):
        builder.build_workbook(tmp_path)
    assert workbook.read_bytes() == original


def test_apply_human_signoff_computes_iaa_and_upgrades_status(tmp_path: Path) -> None:
    mod = _load_signoff_module()
    gt_dir = tmp_path / "ground_truth"
    ann_dir = tmp_path / "annotation"
    gt_dir.mkdir()
    ann_dir.mkdir()

    csv_path = gt_dir / "p1.csv"
    with csv_path.open("w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(
            fh,
            fieldnames=["paper_id", "scientificName", "decimalLatitude", "decimalLongitude", "annotation_status"],
        )
        w.writeheader()
        w.writerow({"paper_id": "p1", "scientificName": "Apis mellifera", "decimalLatitude": "30.0", "decimalLongitude": "120.0", "annotation_status": "dual_subagent_adjudicated_pending_human_signoff"})
        w.writerow({"paper_id": "p1", "scientificName": "Apis cerana", "decimalLatitude": "31.0", "decimalLongitude": "121.0", "annotation_status": "dual_subagent_adjudicated_pending_human_signoff"})

    adj_path = ann_dir / "adjudication.json"
    adj_path.write_text(json.dumps({"annotation_status": "dual_subagent_adjudicated_pending_human_signoff", "provenance": {"human_signoff_completed": False}}), encoding="utf-8")

    wb = openpyxl.Workbook()
    ws1 = wb.active
    ws1.title = "Included_Records_Review"
    ws1.append(["paper_id", "scientificName", "decimalLatitude", "decimalLongitude", "human_signoff", "human_comment"])
    ws1.append(["p1", "Apis mellifera", 30.0, 120.0, "accept", ""])
    ws1.append(["p1", "Apis cerana", 31.0, 121.0, "reject", "background"])
    ws2 = wb.create_sheet("Excluded_Coordinates_Audit")
    ws2.append(["paper_id", "verbatimCoordinates", "human_signoff", "human_comment"])
    ws2.append(["p1", "20N, 100E", "accept", ""])
    xlsx_path = ann_dir / "packet.xlsx"
    wb.save(xlsx_path)

    dry = mod.process_signoff(xlsx_path, gt_dir=gt_dir, adjudication_path=adj_path, apply=False)
    assert dry["fully_signed_off"] is True
    assert dry["applied"] is False
    assert dry["human_vs_ai_iaa_on_signed"]["tp"] == 1
    assert dry["human_vs_ai_iaa_on_signed"]["precision"] == 0.5
    assert dry["human_vs_ai_iaa_on_signed"]["recall"] == 1.0

    applied = mod.process_signoff(xlsx_path, gt_dir=gt_dir, adjudication_path=adj_path, apply=True)
    assert applied["applied"] is True
    assert applied["upgraded_csvs"] == 1
    with csv_path.open("r", encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
    assert len(rows) == 1
    assert rows[0]["scientificName"] == "Apis mellifera"
    assert rows[0]["annotation_status"] == "human_verified"
    adj = json.loads(adj_path.read_text(encoding="utf-8"))
    assert adj["annotation_status"] == "human_verified"
    assert adj["provenance"]["human_signoff_completed"] is True


def test_multi_model_matrix_yaml_loads_cleanly() -> None:
    specs = load_benchmark_matrix(ROOT / "configs" / "benchmark_matrix.yaml")
    assert len(specs) == 6
    assert all(s.engine == "point_agent" for s in specs)


def test_apply_third_pass_ai_audit_keeps_human_signoff_false(tmp_path: Path) -> None:
    mod = _load_signoff_module()
    gt_dir = tmp_path / "ground_truth"
    ann_dir = tmp_path / "annotation"
    gt_dir.mkdir()
    ann_dir.mkdir()

    csv_path = gt_dir / "p1.csv"
    with csv_path.open("w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(
            fh,
            fieldnames=["paper_id", "scientificName", "verbatimLocality", "decimalLatitude", "decimalLongitude", "annotation_status"],
        )
        w.writeheader()
        w.writerow({"paper_id": "p1", "scientificName": "Apis mellifera", "verbatimLocality": "Hill", "decimalLatitude": "30.0", "decimalLongitude": "120.0", "annotation_status": "dual_subagent_adjudicated_pending_human_signoff"})
        w.writerow({"paper_id": "p1", "scientificName": "Bombus wrong", "verbatimLocality": "Valley", "decimalLatitude": "31.0", "decimalLongitude": "121.0", "annotation_status": "dual_subagent_adjudicated_pending_human_signoff"})

    adj_path = ann_dir / "adjudication.json"
    adj_path.write_text(
        json.dumps(
            {
                "annotation_status": "dual_subagent_adjudicated_pending_human_signoff",
                "provenance": {"human_signoff_completed": False},
                "papers": {
                    "p1": {
                        "included_count": 2,
                        "included": [
                            {"paper_id": "p1", "scientificName": "Apis mellifera", "verbatimLocality": "Hill", "decimalLatitude": 30.0, "decimalLongitude": 120.0, "annotation_status": "dual_subagent_adjudicated_pending_human_signoff"},
                            {"paper_id": "p1", "scientificName": "Bombus wrong", "verbatimLocality": "Valley", "decimalLatitude": 31.0, "decimalLongitude": 121.0, "annotation_status": "dual_subagent_adjudicated_pending_human_signoff"},
                        ],
                    }
                },
            }
        ),
        encoding="utf-8",
    )

    wb = openpyxl.Workbook()
    ws1 = wb.active
    ws1.title = "Included_Records_Review"
    ws1.append(["paper_id", "scientificName", "decimalLatitude", "decimalLongitude", "human_signoff", "human_comment", "ai_3rd_pass_audit", "ai_3rd_pass_comment"])
    ws1.append(["p1", "Apis mellifera", 30.0, 120.0, "", "", "accept", "verified"])
    ws1.append(["p1", "Bombus wrong", 31.0, 121.0, "", "", "edit", '{"scientificName": "Bombus terrestris"}'])
    ws2 = wb.create_sheet("Excluded_Coordinates_Audit")
    ws2.append(["paper_id", "verbatimCoordinates", "human_signoff", "human_comment", "ai_3rd_pass_audit", "ai_3rd_pass_comment"])
    ws2.append(["p1", "20N, 100E", "", "", "accept", "confirmed range"])
    xlsx_path = ann_dir / "packet.xlsx"
    wb.save(xlsx_path)

    applied = mod.process_signoff(
        xlsx_path,
        gt_dir=gt_dir,
        adjudication_path=adj_path,
        apply=True,
        reviewer_type="ai_third_pass",
        signoff_col="ai_3rd_pass_audit",
        comment_col="ai_3rd_pass_comment",
    )
    assert applied["applied"] is True
    assert applied["target_status"] == "triple_ai_audited_no_human_signoff"
    with csv_path.open("r", encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
    assert rows[0]["annotation_status"] == "triple_ai_audited_no_human_signoff"
    assert rows[1]["scientificName"] == "Bombus terrestris"
    adj = json.loads(adj_path.read_text(encoding="utf-8"))
    assert adj["annotation_status"] == "triple_ai_audited_no_human_signoff"
    assert adj["provenance"]["human_signoff_completed"] is False
    assert adj["provenance"]["third_pass_ai_audit_completed"] is True
    assert adj["papers"]["p1"]["included"][1]["scientificName"] == "Bombus terrestris"
