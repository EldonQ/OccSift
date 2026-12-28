"""Tests for GBIF Backbone taxonomy resolution and YAML-driven PointAgent benchmarking."""

from __future__ import annotations

import json
from pathlib import Path

import httpx
from typer.testing import CliRunner

from occsift.cli import app
from occsift.config import OccSiftConfig, TaxonomyConfig
from occsift.evaluation import benchmark
from occsift.evaluation.benchmark import load_benchmark_matrix
from occsift.parsers.tabular import extract_tabular_file
from occsift.postprocess.qc import run_qc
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

    cfg = OccSiftConfig()
    recs = extract_tabular_file(csv_path, config=cfg)
    resolver.enrich_records(recs)
    recs = run_qc(recs, chunk_map={r.chunk_id: (r.verbatim_quote or "") for r in recs}, config=cfg.qc)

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

    # Pure-Chinese names skip GBIF HTTP lookups entirely
    assert resolver.resolve("黄腹角雉") is None
    assert len(calls) == 3

    # Re-run using disk cache: zero additional HTTP calls
    resolver_cached = GBIFTaxonomyResolver(
        TaxonomyConfig(enabled=True, cache_path=str(tmp_path / "taxon_cache.json")),
        http_client=http_client,
    )
    res_again = resolver_cached.resolve("Branchiura sowerbyi")
    assert res_again is not None and res_again.usage_key == 2308245
    assert len(calls) == 3


def test_ablation_matrix_yaml_and_cli(tmp_path: Path, monkeypatch) -> None:
    matrix_yaml = tmp_path / "ablation.yaml"
    matrix_yaml.write_text(
        "runs:\n"
        "  - name: pa_mock_a\n"
        "    provider: mock\n"
        "    resolve_taxonomy: false\n"
        "  - name: pa_mock_b\n"
        "    provider: mock\n"
        "    resolve_taxonomy: false\n",
        encoding="utf-8",
    )

    specs = load_benchmark_matrix(matrix_yaml)
    assert [s.name for s in specs] == ["pa_mock_a", "pa_mock_b"]
    assert all(s.engine == "point_agent" for s in specs)

    class _Scripted:
        last_usage = {"prompt_tokens": 50, "completion_tokens": 10, "total_tokens": 60}

        def complete_json(self, system: str, user: str) -> str:
            return json.dumps({"d": [[1, "link", ["Ginkgo biloba"], "Xitianmu Mountain"]]})

    monkeypatch.setattr(benchmark, "create_llm_client", lambda cfg: _Scripted())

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
    assert "pa_mock_a" in res.stdout
    assert "pa_mock_b" in res.stdout
