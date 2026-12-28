"""Tests for LocalGazetteerGeocoder and multi-model benchmark runner."""

from __future__ import annotations

from pathlib import Path

import pytest
from typer.testing import CliRunner

from occsift.evaluation.benchmark import BenchmarkRunSpec, run_benchmark
from occsift.cli import app
from occsift.config import GeocodingConfig, LLMConfig, OccSiftConfig
from occsift.geo.geocoder import LocalGazetteerGeocoder, create_geocoder
from occsift.pipeline.runner import ExtractionPipeline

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

    pipeline = ExtractionPipeline(
        config=OccSiftConfig(llm=LLMConfig(provider="mock")),
        geocoder=geocoder,
    )
    recs = pipeline.extract_file(EXAMPLES_DIR / "sample_paper_en.txt")
    eriocheir = [r for r in recs if r.scientific_name == "Eriocheir sinensis"]
    assert len(eriocheir) == 1
    assert eriocheir[0].coordinate_source == "geocoded"
    assert eriocheir[0].decimal_latitude == pytest.approx(31.52, abs=1e-4)
    assert eriocheir[0].decimal_longitude == pytest.approx(121.95, abs=1e-4)
    assert eriocheir[0].coordinate_uncertainty_m == 5000.0


def test_run_benchmark_and_cli(tmp_path: Path) -> None:
    specs = [
        BenchmarkRunSpec(name="mock_a", provider="mock"),
        BenchmarkRunSpec(name="mock_b", provider="mock"),
    ]
    out_dir = tmp_path / "bench"
    rows = run_benchmark(
        inputs=[EXAMPLES_DIR / "sample_paper_en.txt"],
        ground_truth_path=EXAMPLES_DIR / "sample_ground_truth.csv",
        specs=specs,
        out_dir=out_dir,
    )
    assert len(rows) == 2
    assert rows[0].f1 == 1.0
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
