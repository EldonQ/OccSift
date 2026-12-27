from __future__ import annotations

import csv
import importlib.util
import json
import sys
from pathlib import Path

from occsift.schemas import OccurrenceRecord


ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("diagnose_benchmark_run", ROOT / "tools" / "baselines" / "diagnose_benchmark_run.py")
assert SPEC and SPEC.loader
diagnose = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(diagnose)


def test_diagnose_supports_repeated_prediction_layout(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.syspath_prepend(str(ROOT / "tools" / "baselines"))
    corpus = tmp_path / "corpus"
    run_dir = tmp_path / "run"
    out_dir = tmp_path / "diagnosis"
    (corpus / "ground_truth").mkdir(parents=True)
    (run_dir / "predictions").mkdir(parents=True)
    with (corpus / "manifest.csv").open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=["paper_id", "language", "taxon_group", "split"])
        writer.writeheader()
        writer.writerow({"paper_id": "paper", "language": "en", "taxon_group": "plants", "split": "dev"})
    (corpus / "ground_truth" / "paper.csv").write_text(
        "scientific_name,verbatim_locality,decimal_latitude,decimal_longitude\nGinkgo biloba,Site A,30.0,120.0\n",
        encoding="utf-8",
    )
    record = OccurrenceRecord(
        record_id="r1",
        doc_id="paper",
        source_file="paper.pdf",
        scientific_name="Ginkgo biloba",
        verbatim_locality="Site B",
        decimal_latitude=31.0,
        decimal_longitude=121.0,
    )
    (run_dir / "predictions" / "paper_repeat_01.json").write_text(json.dumps([record.model_dump(mode="json")]), encoding="utf-8")
    (run_dir / "run_metadata.json").write_text(json.dumps({"papers": ["paper"]}), encoding="utf-8")
    monkeypatch.setattr(sys, "argv", [
        "diagnose_benchmark_run.py",
        str(run_dir),
        "--corpus", str(corpus),
        "--threshold-km", "1.0",
        "--locality-mode", "normalized",
        "--out-dir", str(out_dir),
    ])
    diagnose.main()
    with (out_dir / "diagnosis.csv").open(encoding="utf-8-sig", newline="") as fh:
        rows = list(csv.DictReader(fh))
    assert {row["issue_type"] for row in rows} == {"predicted_coordinate_mismatch", "unmatched_truth_locality"}
    assert not (run_dir / "diagnosis.csv").exists()
