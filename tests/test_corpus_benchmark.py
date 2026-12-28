from __future__ import annotations

import csv
import json
from pathlib import Path
from types import SimpleNamespace

from occsift.evaluation import benchmark
from occsift.schemas import OccurrenceRecord


class _FakePipeline:
    def __init__(self, records: list[OccurrenceRecord]) -> None:
        self.records = records

    def extract_batch(self, inputs: list[Path]):
        return self.records, SimpleNamespace(model="fake", elapsed_s=0.1, total_tokens=0, failed_files=[])


def _record(source_file: Path, locality: str) -> OccurrenceRecord:
    return OccurrenceRecord(
        record_id=locality,
        doc_id=locality,
        source_file=str(source_file),
        scientific_name="Ginkgo biloba",
        verbatim_locality=locality,
        grounding_score=1.0,
    )


def test_corpus_benchmark_keeps_same_species_separate_per_paper(tmp_path: Path, monkeypatch) -> None:
    corpus = tmp_path / "corpus"
    papers = []
    records = []
    for paper_id, locality in (("paper_a", "Mount Tianmu"), ("paper_b", "Baishanzu National Park")):
        pdf = corpus / "documents" / "en" / "plants" / f"{paper_id}.pdf"
        pdf.parent.mkdir(parents=True, exist_ok=True)
        pdf.write_bytes(b"%PDF")
        truth = corpus / "ground_truth" / f"{paper_id}.csv"
        truth.parent.mkdir(parents=True, exist_ok=True)
        truth.write_text(
            "scientificName,verbatimLocality,annotation_status\nGinkgo biloba," + locality + ",source_table_draft\n",
            encoding="utf-8",
        )
        papers.append(
            {
                "paper_id": paper_id,
                "title": paper_id,
                "doi": "",
                "year": "2020",
                "language": "en",
                "taxon_group": "plants",
                "source": "test",
                "source_url": "",
                "pdf_url": "",
                "license": "CC-BY-4.0",
                "retrieved_at": "",
                "sha256": "unused",
                "pages": "1",
                "split": "dev",
                "has_coordinates": "no",
                "notes": "",
            }
        )
        records.append(_record(pdf, locality))

    with (corpus / "manifest.csv").open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(papers[0]))
        writer.writeheader()
        writer.writerows(papers)

    monkeypatch.setattr(benchmark, "_pipeline_for_spec", lambda spec, template: _FakePipeline(records))
    out_dir = tmp_path / "results"
    rows = benchmark.run_corpus_benchmark(
        corpus,
        [benchmark.BenchmarkRunSpec(name="fake", provider="mock")],
        out_dir=out_dir,
    )

    assert rows[0].true_positives == 2
    assert rows[0].n_predicted == 2
    assert rows[0].n_ground_truth == 2
    assert rows[0].precision == 1.0
    assert rows[0].recall == 1.0
    assert (out_dir / "run_metadata.json").is_file()
    assert (out_dir / "predictions_fake.json").is_file()
    metadata = json.loads((out_dir / "run_metadata.json").read_text(encoding="utf-8"))
    assert metadata["evaluator_version"] == "0.1"
    assert metadata["prediction_files"] == ["predictions_fake.json"]
    with (out_dir / "benchmark_per_paper.csv").open(encoding="utf-8-sig", newline="") as fh:
        per_paper = list(csv.DictReader(fh))
    assert [row["true_positives"] for row in per_paper] == ["1", "1"]
    assert {row["annotation_status"] for row in per_paper} == {"source_table_draft"}
