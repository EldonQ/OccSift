"""Tests for GBIF Backbone taxonomy resolution and YAML-driven ablation benchmarking."""

from __future__ import annotations

from pathlib import Path

import httpx
from typer.testing import CliRunner

from occsift.evaluation.benchmark import load_benchmark_matrix
from occsift.cli import app
from occsift.config import LLMConfig, OccSiftConfig, TaxonomyConfig
from occsift.pipeline.runner import ExtractionPipeline
from occsift.postprocess.taxonomy import GBIFTaxonomyResolver, normalize_taxon_query

EXAMPLES_DIR = Path(__file__).resolve().parent.parent / "examples"


def test_gbif_taxonomy_resolver_and_cache(tmp_path: Path) -> None:
    calls: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        name = request.url.params.get("name", "")
        calls.append(name)
        if name == "Branchiura sowerbyi":
            return httpx.Response(
                200,
                json={
                    "matchType": "EXACT",
                    "canonicalName": "Branchiura sowerbyi",
                    "rank": "SPECIES",
                    "kingdom": "Animalia",
                    "usageKey": 2308245,
                },
            )
        if name == "Lipiniella sp.":
            return httpx.Response(
                200,
                json={
                    "matchType": "HIGHERRANK",
                    "canonicalName": "Lipiniella",
                    "rank": "GENUS",
                    "kingdom": "Animalia",
                    "usageKey": 1448382,
                },
            )
        return httpx.Response(200, json={"matchType": "NONE"})

    assert normalize_taxon_query("Lipiniellasp.") == "Lipiniella sp."

    http_client = httpx.Client(transport=httpx.MockTransport(handler))
    resolver = GBIFTaxonomyResolver(
        TaxonomyConfig(enabled=True, cache_path=str(tmp_path / "taxon_cache.json")),
        http_client=http_client,
    )

    csv_path = tmp_path / "taxa.csv"
    csv_path.write_text(
        "species_latin,lat,lon\n"
        "Branchiura sowerbyi,22.94,113.61\n"
        "Lipiniellasp.,31.75,111.78\n"
        "Fictionalus nonexistentus,30.00,120.00\n",
        encoding="utf-8",
    )

    pipeline = ExtractionPipeline(
        config=OccSiftConfig(llm=LLMConfig(provider="mock")),
        taxonomy_resolver=resolver,
    )
    recs = pipeline.extract_file(csv_path)
    assert len(recs) == 3
    assert recs[0].accepted_scientific_name == "Branchiura sowerbyi"
    assert recs[0].gbif_usage_key == 2308245
    assert recs[0].kingdom == "Animalia"
    assert recs[0].qc_status == "pass"

    assert recs[1].accepted_scientific_name == "Lipiniella"
    assert recs[1].taxon_match_type == "HIGHERRANK"

    assert recs[2].taxon_match_type == "NONE"
    assert "unresolved_taxon" in recs[2].qc_flags
    assert recs[2].qc_status == "warning"
    assert len(calls) == 3

    # Re-run using disk cache: zero additional HTTP calls
    resolver_cached = GBIFTaxonomyResolver(
        TaxonomyConfig(enabled=True, cache_path=str(tmp_path / "taxon_cache.json")),
        http_client=http_client,
    )
    res_again = resolver_cached.resolve("Branchiura sowerbyi")
    assert res_again is not None and res_again.usage_key == 2308245
    assert len(calls) == 3


def test_ablation_matrix_yaml_and_cli(tmp_path: Path) -> None:
    matrix_yaml = tmp_path / "ablation.yaml"
    matrix_yaml.write_text(
        "runs:\n"
        "  - name: mock_whole\n"
        "    provider: mock\n"
        "    strategy: whole_document\n"
        "    resolve_taxonomy: false\n"
        "  - name: mock_chunked\n"
        "    provider: mock\n"
        "    strategy: chunked\n"
        "    resolve_taxonomy: false\n",
        encoding="utf-8",
    )

    specs = load_benchmark_matrix(matrix_yaml)
    assert [s.name for s in specs] == ["mock_whole", "mock_chunked"]
    assert specs[0].strategy == "whole_document"
    assert specs[1].strategy == "chunked"

    out_dir = tmp_path / "bench_out"
    runner = CliRunner()
    res = runner.invoke(
        app,
        [
            "benchmark",
            str(EXAMPLES_DIR / "sample_paper_en.txt"),
            "-g",
            str(EXAMPLES_DIR / "sample_ground_truth.csv"),
            "--matrix",
            str(matrix_yaml),
            "--out-dir",
            str(out_dir),
        ],
    )
    assert res.exit_code == 0
    assert (out_dir / "benchmark_summary.csv").is_file()
    assert (out_dir / "benchmark_summary.md").is_file()
    assert (out_dir / "benchmark_results.json").is_file()
    assert "mock_whole" in res.stdout
    assert "mock_chunked" in res.stdout
