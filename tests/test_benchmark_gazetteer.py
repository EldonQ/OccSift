"""Tests for LocalGazetteerGeocoder and PointAgent benchmark runner."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from typer.testing import CliRunner

from occsift.cli import app
from occsift.config import GeocodingConfig, OccSiftConfig
from occsift.evaluation import benchmark
from occsift.evaluation.benchmark import BenchmarkRunSpec, run_benchmark
from occsift.geo.geocoder import LocalGazetteerGeocoder, create_geocoder
from occsift.parsers.tabular import extract_tabular_file

EXAMPLES_DIR = Path(__file__).resolve().parent.parent / "examples"


def test_local_gazetteer_geocoder_integration(tmp_path: Path) -> None:
    gaz_csv = tmp_path / "gazetteer.csv"
    gaz_csv.write_text(
        "name,latitude,longitude,uncertainty_m\n"
        "the Yangtze Estuary near Chongming Island,31.5200,121.9500,5000\n",
        encoding="utf-8",
    )

    geocoder = create_geocoder(
        GeocodingConfig(
            enabled=True,
            provider="gazetteer",
            gazetteer_path=str(gaz_csv),
            cache_path=str(tmp_path / "geocache.json"),
        )
    )
    assert isinstance(geocoder, LocalGazetteerGeocoder)

    survey_csv = tmp_path / "survey.csv"
    survey_csv.write_text(
        "scientificName,verbatimLocality\n"
        "Eriocheir sinensis,the Yangtze Estuary near Chongming Island\n",
        encoding="utf-8",
    )
    recs = extract_tabular_file(survey_csv, config=OccSiftConfig(), geocoder=geocoder)
    assert len(recs) == 1
    assert recs[0].coordinate_source == "geocoded"
    assert recs[0].decimal_latitude == pytest.approx(31.52, abs=1e-4)
    assert recs[0].decimal_longitude == pytest.approx(121.95, abs=1e-4)
    assert recs[0].coordinate_uncertainty_m == 5000.0


def test_run_benchmark_and_cli(tmp_path: Path, monkeypatch) -> None:
    class _Scripted:
        last_usage = {"prompt_tokens": 100, "completion_tokens": 20, "total_tokens": 120}

        def complete_json(self, system: str, user: str) -> str:
            return json.dumps(
                {
                    "d": [
                        [1, "link", ["Ginkgo biloba"], "Xitianmu Mountain"],
                        [2, "link", ["Ginkgo biloba"], "Mount Tianmu"],
                        [3, "link", ["Tragopan caboti"], "Baishanzu National Park"],
                        [4, "link", ["Tragopan caboti"], "Gutianshan Nature Reserve"],
                    ]
                }
            )

    monkeypatch.setattr(benchmark, "create_llm_client", lambda cfg: _Scripted())

    specs = [
        BenchmarkRunSpec(name="pa_a", provider="mock"),
        BenchmarkRunSpec(name="pa_b", provider="mock"),
    ]
    out_dir = tmp_path / "bench"
    rows = run_benchmark(
        inputs=[EXAMPLES_DIR / "sample_paper_en.txt"],
        ground_truth_path=EXAMPLES_DIR / "sample_ground_truth.csv",
        specs=specs,
        out_dir=out_dir,
    )
    assert len(rows) == 2
    assert rows[0].strategy == "point_agent"
    assert rows[0].true_positives == 4
    assert (out_dir / "benchmark_summary.csv").is_file()
    assert (out_dir / "benchmark_summary.md").is_file()

    runner = CliRunner()
    cli_out = tmp_path / "cli_bench"
    res = runner.invoke(
        app,
        [
            "benchmark",
            str(EXAMPLES_DIR / "sample_paper_en.txt"),
            "-g",
            str(EXAMPLES_DIR / "sample_ground_truth.csv"),
            "--providers",
            "mock",
            "--out-dir",
            str(cli_out),
        ],
    )
    assert res.exit_code == 0
    assert (cli_out / "benchmark_summary.csv").is_file()
    assert "occsift Comparative Benchmark" in res.stdout
