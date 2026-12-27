from __future__ import annotations

import csv
import hashlib
import json
from pathlib import Path

import pytest
from openpyxl import load_workbook

from tools.corpus.build_annotation_packet import BLINDED_FIELDS, build_rows, build_workbook, main, read_csv


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_blinded_annotation_packet_omits_key_and_validates_sheets(tmp_path: Path, monkeypatch) -> None:
    corpus = tmp_path / "corpus"
    corpus.mkdir()
    pdf = corpus / "paper.pdf"
    pdf.write_bytes(b"%PDF-1.4\n")
    truth = corpus / "truth.csv"
    with truth.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(
            fh,
            fieldnames=["scientificName", "verbatimLocality", "decimalLatitude", "decimalLongitude", "page", "annotation_status", "source_table", "notes"],
        )
        writer.writeheader()
        writer.writerow(
            {
                "scientificName": "Ginkgo biloba",
                "verbatimLocality": "Site A",
                "decimalLatitude": "30.0",
                "decimalLongitude": "120.0",
                "page": "1",
                "annotation_status": "ai_assisted_source_audit",
                "source_table": "Type material",
                "notes": "Secret audit rationale",
            }
        )
    freeze = {
        "dataset": "synthetic",
        "files": [
            {"path": "paper.pdf", "sha256": _sha256(pdf)},
            {"path": "truth.csv", "sha256": _sha256(truth)},
        ],
        "papers": [{"paper_id": "paper", "pdf": "paper.pdf", "pdf_sha256": _sha256(pdf), "ground_truth": "truth.csv", "ground_truth_sha256": _sha256(truth), "records": 1}],
    }
    (corpus / "freeze.json").write_text(json.dumps(freeze), encoding="utf-8")
    blinded, key = build_rows(corpus, "TEST")
    assert len(blinded) == len(key) == 1
    assert blinded[0]["packet_id"] == key[0]["packet_id"] == "TEST-001"
    assert "Secret audit rationale" not in json.dumps(blinded)
    assert "annotation_status" not in blinded[0] and "audit_notes" not in blinded[0]
    assert key[0]["audit_notes"] == "Secret audit rationale"
    workbook_path = tmp_path / "packet.xlsx"
    build_workbook(workbook_path, blinded)
    workbook = load_workbook(workbook_path)
    assert workbook.sheetnames == ["Instructions", "Annotator_1", "Annotator_2"]
    for sheet_name in ["Annotator_1", "Annotator_2"]:
        sheet = workbook[sheet_name]
        assert [cell.value for cell in sheet[1]] == BLINDED_FIELDS
        assert len(sheet.data_validations.dataValidation) == 3
        assert all(validation.showErrorMessage for validation in sheet.data_validations.dataValidation)
        assert all("Secret" not in str(cell.value) for row in sheet.iter_rows() for cell in row)
    workbook.close()
    second_workbook = tmp_path / "packet2.xlsx"
    build_workbook(second_workbook, blinded)
    assert second_workbook.read_bytes() == workbook_path.read_bytes()
    out_dir = tmp_path / "packet"
    monkeypatch.setattr("sys.argv", ["build_annotation_packet.py", "--corpus", str(corpus), "--out-dir", str(out_dir), "--prefix", "TEST"])
    main()
    receipt = json.loads((out_dir / "packet_receipt.json").read_text(encoding="utf-8"))
    assert receipt["records"] == 1 and receipt["independent_human_annotation"] is False
    assert receipt["blinded_sha256"] == _sha256(out_dir / "annotation_packet_blinded.csv")
    with pytest.raises(SystemExit, match="Refusing to overwrite"):
        main()


def test_malformed_csv_is_rejected_instead_of_truncating_notes(tmp_path: Path) -> None:
    path = tmp_path / "malformed.csv"
    path.write_text('packet_id,notes\n1,"unescaped "quote", remainder\n', encoding="utf-8")
    with pytest.raises(RuntimeError, match="Malformed CSV row"):
        read_csv(path)
