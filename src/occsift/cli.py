"""Typer CLI for occsift."""

from __future__ import annotations

import hashlib
import json
import subprocess
import sys
from pathlib import Path
from typing import Optional

import typer

from occsift.benchmark import (
    BenchmarkRunSpec,
    format_benchmark_markdown,
    load_benchmark_matrix,
    run_benchmark,
    run_corpus_benchmark,
)
from occsift.config import LLMConfig, MinerUConfig, OccSiftConfig, PROVIDER_PRESETS
from occsift.evaluate import (
    evaluate_extractions,
    format_evaluation_markdown,
    load_predicted_records,
)
from occsift.export import export_darwin_core_csv, export_geojson, export_json
from occsift.llm.clients import create_llm_client
from occsift.mineru import MinerUClient
from occsift.pipeline import ExtractionPipeline, discover_input_files
from occsift.taxonomy import GBIFTaxonomyResolver

app = typer.Typer(
    name="occsift",
    help="Taxon-agnostic species occurrence extraction, grounding, QC, and benchmarking.",
    no_args_is_help=True,
)


def _build_config(
    config_path: Optional[Path],
    provider: Optional[str],
    model: Optional[str],
    base_url: Optional[str],
    api_key: Optional[str],
    geocode: Optional[bool],
    mineru: Optional[bool] = None,
    mineru_model: Optional[str] = None,
    strategy: Optional[str] = None,
    resolve_taxonomy: Optional[bool] = None,
) -> OccSiftConfig:
    cfg = OccSiftConfig.from_yaml(config_path) if config_path else OccSiftConfig()
    if provider:
        cfg.llm.provider = provider
    if model:
        cfg.llm.model = model
    if base_url:
        cfg.llm.base_url = base_url
    if api_key:
        cfg.llm.api_key = api_key
    if geocode is not None:
        cfg.geocoding.enabled = geocode
    if mineru is not None:
        cfg.mineru.enabled = mineru
    if mineru_model:
        cfg.mineru.model_version = mineru_model  # type: ignore[assignment]
    if strategy:
        cfg.chunking.strategy = strategy  # type: ignore[assignment]
    if resolve_taxonomy is not None:
        cfg.taxonomy.enabled = resolve_taxonomy
    return cfg


@app.command("init-config")
def init_config(
    output: Path = typer.Option(Path("occsift.yaml"), "--output", "-o", help="Path to write config YAML."),
    overwrite: bool = typer.Option(False, "--overwrite", help="Overwrite if file already exists."),
) -> None:
    """Write a starter occsift.yaml configuration file."""
    if output.exists() and not overwrite:
        typer.echo(f"[FAIL] File already exists: {output} (pass --overwrite to replace)")
        raise typer.Exit(code=1)
    cfg = OccSiftConfig()
    cfg.to_yaml(output)
    typer.echo(f"[OK] Wrote starter configuration to {output}")


@app.command("providers")
def list_providers() -> None:
    """List built-in cloud and local LLM provider presets."""
    typer.echo(f"{'Provider':<12} {'Protocol':<18} {'Default Model':<28} {'Env Key':<20} {'Default Base URL'}")
    typer.echo("-" * 115)
    for preset in PROVIDER_PRESETS.values():
        env_key = preset.env_key or "(none)"
        base_url = preset.base_url or "(custom/offline)"
        typer.echo(
            f"{preset.name:<12} {preset.protocol:<18} {preset.default_model:<28} {env_key:<20} {base_url}"
        )


@app.command("doctor")
def doctor(
    config: Optional[Path] = typer.Option(None, "--config", "-c", help="Path to YAML config."),
    provider: Optional[str] = typer.Option(None, "--provider", "-p", help="Override LLM provider preset."),
    model: Optional[str] = typer.Option(None, "--model", "-m", help="Override model name."),
    base_url: Optional[str] = typer.Option(None, "--base-url", help="Override endpoint base URL."),
    api_key: Optional[str] = typer.Option(None, "--api-key", help="Override API key."),
    check_mineru: bool = typer.Option(False, "--check-mineru", help="Also verify MinerU API token and connectivity."),
) -> None:
    """Test LLM (and optional MinerU) endpoint connectivity and credential resolution."""
    try:
        cfg = _build_config(config, provider, model, base_url, api_key, None)
        client = create_llm_client(cfg.llm)
        ok, msg = client.test_connection()
    except Exception as exc:
        typer.echo(f"[FAIL] Configuration/connection error: {exc}")
        raise typer.Exit(code=1)

    if ok:
        typer.echo(f"[OK] {msg}")
    else:
        typer.echo(f"[FAIL] {msg}")
        raise typer.Exit(code=1)

    if check_mineru or cfg.mineru.enabled:
        m_ok, m_msg = MinerUClient(cfg.mineru).test_connection()
        if m_ok:
            typer.echo(f"[OK] {m_msg}")
        else:
            typer.echo(f"[FAIL] {m_msg}")
            raise typer.Exit(code=1)


@app.command("study")
def study(
    source: Path = typer.Argument(..., exists=True, dir_okay=False),
    out_dir: Path = typer.Option(Path("output/studies"), "--out-dir", "-o"),
    config: Optional[Path] = typer.Option(None, "--config", "-c", help="Path to YAML config."),
    provider: Optional[str] = typer.Option(None, "--provider", "-p", help="LLM provider preset (defaults to air-outer)."),
    model: Optional[str] = typer.Option(None, "--model", "-m", help="Model name override."),
    base_url: Optional[str] = typer.Option(None, "--base-url", help="Endpoint base URL override."),
    local: bool = typer.Option(False, "--local", help="Use local rules only, no network calls."),
    allow_mineru: bool = typer.Option(False, "--allow-mineru", help="Allow one PDF table page to be sent to MinerU."),
) -> None:
    """Plan and audit collection events from JATS, adjacent XLSX supplements and optional PDF."""
    from occsift.study_agent import run_study

    if local and allow_mineru:
        raise typer.BadParameter("--local cannot be combined with --allow-mineru.")
    dest = out_dir / source.stem
    if local:
        dest = dest / "local"
    try:
        cfg = _build_config(config, provider or (None if config else "air-outer"), model, base_url, None, None)
        cfg.llm.max_tokens = min(cfg.llm.max_tokens, 256)
        cfg.llm.max_retries = 0
        client = None if local else create_llm_client(cfg.llm)
        mineru = MinerUClient(MinerUConfig(enabled=True, language="en", timeout_s=100)) if allow_mineru else None
        report = run_study(source, dest, client, mineru)
    except (ValueError, FileNotFoundError) as exc:
        raise typer.BadParameter(str(exc)) from exc
    typer.echo(json.dumps({k: report[k] for k in ("summary", "usage", "pdf")}, indent=2))
    for item in report["trace"]:
        typer.echo(f"{item['stage']} ({item['mode']}): {item.get('fallback', item.get('decision', {}))}")
    typer.echo(str(dest / "study.json"))


@app.command("points")
def points(
    sources: list[Path] = typer.Argument(..., help="One or more files or directories to scan and link."),
    out_dir: Path = typer.Option(Path("output/points"), "--out-dir", "-o"),
    config: Optional[Path] = typer.Option(None, "--config", "-c", help="Path to YAML config."),
    provider: Optional[str] = typer.Option(None, "--provider", "-p", help="LLM provider preset (defaults to air-outer)."),
    model: Optional[str] = typer.Option(None, "--model", "-m", help="Model name override."),
    base_url: Optional[str] = typer.Option(None, "--base-url", help="Endpoint base URL override."),
    scan_only: bool = typer.Option(False, "--scan-only", help="Skip the LLM. Parsing is local unless --mineru is set."),
    mineru: bool = typer.Option(False, "--mineru", help="Use MinerU cloud OCR and tables. Uploads the PDF on cache miss."),
    max_calls: int = typer.Option(4, "--max-calls", min=1, help="Maximum requests per document."),
    max_tokens: int = typer.Option(512, "--max-tokens", min=64, help="Maximum output tokens per request."),
    max_retries: int = typer.Option(0, "--max-retries", min=0, help="HTTP retry limit per request."),
    max_reads: int = typer.Option(1, "--max-reads", min=0, help="Maximum extra evidence reads per point."),
    batch_size: int = typer.Option(10, "--batch-size", min=1, help="Maximum coordinate mentions per request."),
    resolve_taxonomy: Optional[bool] = typer.Option(None, "--resolve-taxonomy/--no-resolve-taxonomy", help="Resolve linked names against GBIF Backbone."),
    no_read: bool = typer.Option(False, "--no-read", help="Disable extra evidence reads for comparison."),
    refresh: bool = typer.Option(False, "--refresh", help="Rerun even when an identical result exists."),
) -> None:
    """Resolve printed coordinates to species using any configured cloud or local LLM."""
    from occsift.ingest import parse_document
    from occsift.point_agent import run_point_agent

    files = discover_input_files(list(sources))
    if not files:
        raise typer.BadParameter("No supported input files found.")
    for src in files:
        if not src.is_file():
            raise typer.BadParameter(f"File not found: {src}")

    cfg = _build_config(
        config,
        provider or (None if config else "air-outer"),
        model,
        base_url,
        None,
        None,
        mineru=mineru if mineru else None,
        resolve_taxonomy=resolve_taxonomy,
    )
    cfg.llm.max_tokens = max_tokens
    cfg.llm.max_retries = max_retries
    use_mineru = bool(cfg.mineru.enabled)

    client = None
    if not scan_only:
        try:
            client = create_llm_client(cfg.llm)
        except ValueError as exc:
            raise typer.BadParameter(f"{exc} Use --scan-only for a local preview.") from exc
    resolver = GBIFTaxonomyResolver(cfg.taxonomy) if cfg.taxonomy.enabled else None

    failed = 0
    for source in files:
        dest = out_dir / source.stem
        if use_mineru:
            if source.suffix.lower() != ".pdf":
                if len(files) == 1:
                    raise typer.BadParameter("--mineru requires a PDF.")
                file_mineru = False
            else:
                file_mineru = True
                dest = dest / "mineru"
        else:
            file_mineru = False
        if no_read and not scan_only:
            dest = dest / "no_read"
        path = dest / ("scan.json" if scan_only else "points.json")
        outputs = [dest / f"occurrences{ext}" for ext in (".json", "_dwc.csv", ".geojson")]

        settings = dict(
            version=1,
            source=str(source.resolve()),
            sha256=hashlib.sha256(source.read_bytes()).hexdigest(),
            model=getattr(client, "model", cfg.llm.resolve_model()) if client else None,
            max_calls=max_calls,
            allow_read=not no_read,
        )
        if cfg.llm.provider != "air-outer":
            settings["provider"] = cfg.llm.provider
        if max_tokens != 512:
            settings["max_tokens"] = max_tokens
        if max_reads != 1:
            settings["max_reads"] = max_reads
        if batch_size != 10:
            settings["batch_size"] = batch_size
        if cfg.taxonomy.enabled:
            settings["resolve_taxonomy"] = True
        if file_mineru:
            settings["parser"] = "mineru"

        if path.is_file() and not refresh and not scan_only and all(f.is_file() for f in outputs):
            saved = json.loads(path.read_text(encoding="utf-8"))
            if saved.get("settings") == settings and "error" not in saved:
                typer.echo(f"Cached, no API calls. {path}")
                continue

        doc = parse_document(source, mineru_config=cfg.mineru if file_mineru else None)
        records, report = run_point_agent(
            doc,
            client,
            max_calls=max_calls,
            allow_read=not no_read,
            max_reads=max_reads,
            batch_size=batch_size,
            taxonomy_resolver=resolver,
        )
        report["settings"] = settings
        dest.mkdir(parents=True, exist_ok=True)
        if not scan_only:
            export_json(records, outputs[0])
            export_darwin_core_csv(records, outputs[1])
            export_geojson(records, outputs[2])
        path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        tokens = report["total_tokens"] if report["usage_complete"] else "unknown"
        review = sum(p["status"] == "review" for p in report["points"])
        audit = report["document_audit"]
        typer.echo(
            f"Vouchers={len(audit['vouchers'])} candidate_events={audit['candidate_event_count']} "
            f"document_gaps={len(audit['gaps'])}"
        )
        typer.echo(
            f"Mentions={len(report['points'])} records={len(records)} review={review} "
            f"calls={report['calls']} tokens={tokens} {path}"
        )
        if "error" in report:
            typer.echo(f"Stopped after {report['error']}. Inspect the ledger for unprocessed points.")
            failed += 1
    if failed:
        raise typer.Exit(code=1)


@app.command("extract")
def extract(
    inputs: list[Path] = typer.Argument(..., help="Files or directories (PDF/TXT/MD/XLSX/XLS/CSV) to process."),
    config: Optional[Path] = typer.Option(None, "--config", "-c", help="Path to YAML config."),
    provider: Optional[str] = typer.Option(None, "--provider", "-p", help="LLM provider preset."),
    model: Optional[str] = typer.Option(None, "--model", "-m", help="Model name override."),
    base_url: Optional[str] = typer.Option(None, "--base-url", help="Endpoint base URL override."),
    api_key: Optional[str] = typer.Option(None, "--api-key", help="API key override."),
    geocode: Optional[bool] = typer.Option(None, "--geocode/--no-geocode", help="Enable geocoding fallback."),
    mineru: Optional[bool] = typer.Option(None, "--mineru/--no-mineru", help="Use MinerU API v4 for PDF OCR/layout parsing."),
    mineru_model: Optional[str] = typer.Option(None, "--mineru-model", help="MinerU model_version: vlm or pipeline."),
    strategy: Optional[str] = typer.Option(None, "--strategy", help="Chunking strategy: auto, whole_document, or chunked."),
    resolve_taxonomy: Optional[bool] = typer.Option(None, "--resolve-taxonomy/--no-resolve-taxonomy", help="Resolve names against GBIF Backbone."),
    resume: bool = typer.Option(False, "--resume/--no-resume", help="Reuse per-file checkpoints under <out-dir>/.checkpoints."),
    out_dir: Path = typer.Option(Path("./output"), "--out-dir", "-o", help="Output directory."),
) -> None:
    """Extract species occurrences from documents/directories/spreadsheets and export DwC CSV, GeoJSON, and JSON."""
    cfg = _build_config(
        config,
        provider,
        model,
        base_url,
        api_key,
        geocode,
        mineru=mineru,
        mineru_model=mineru_model,
        strategy=strategy,
        resolve_taxonomy=resolve_taxonomy,
    )
    pipeline = ExtractionPipeline(config=cfg)

    records, summary = pipeline.extract_batch(
        list(inputs),
        checkpoint_dir=out_dir / ".checkpoints",
        resume=resume,
    )
    out_dir.mkdir(parents=True, exist_ok=True)
    csv_path = export_darwin_core_csv(records, out_dir / "occurrences_dwc.csv")
    geojson_path = export_geojson(records, out_dir / "occurrences.geojson")
    json_path = export_json(records, out_dir / "occurrences.json")
    meta_path = out_dir / "run_metadata.json"
    meta_path.write_text(json.dumps(summary.model_dump(mode="json"), ensure_ascii=False, indent=2), encoding="utf-8")

    n_pass = sum(1 for r in records if r.qc_status == "pass")
    n_warn = sum(1 for r in records if r.qc_status == "warning")
    n_fail = sum(1 for r in records if r.qc_status == "fail")

    typer.echo(
        f"[OK] Processed {summary.succeeded_files}/{summary.total_files} files "
        f"(cached={summary.cached_files}, failed={len(summary.failed_files)}) in {summary.elapsed_s:.2f}s."
    )
    typer.echo(
        f"     Extracted {summary.total_records} occurrence records ({summary.georeferenced_records} georeferenced); "
        f"tokens={summary.total_tokens}"
    )
    typer.echo(f"     QC summary: pass={n_pass}, warning={n_warn}, fail={n_fail}")
    typer.echo(f"     DwC CSV : {csv_path}")
    typer.echo(f"     GeoJSON : {geojson_path}")
    typer.echo(f"     JSON    : {json_path}")
    typer.echo(f"     Metadata: {meta_path}")
    if summary.failed_files:
        for err in summary.failed_files:
            typer.echo(f"[WARN] Failed {err.source_file}: {err.error}")
    for err in summary.partial_files:
        typer.echo(f"[WARN] Partial {err.source_file}: {err.error}")
    if summary.failed_files:
        raise typer.Exit(code=1)


@app.command("extract-bundle")
def extract_bundle(
    main_file: Path = typer.Argument(..., help="Main document; local supplements are discovered by filename."),
    config: Optional[Path] = typer.Option(None, "--config", "-c", help="Path to YAML config."),
    provider: Optional[str] = typer.Option(None, "--provider", "-p", help="LLM provider preset."),
    model: Optional[str] = typer.Option(None, "--model", "-m", help="Model name override."),
    base_url: Optional[str] = typer.Option(None, "--base-url", help="Endpoint base URL override."),
    resume: bool = typer.Option(False, "--resume/--no-resume", help="Reuse per-file checkpoints."),
    out_dir: Path = typer.Option(Path("./output_bundle"), "--out-dir", "-o", help="Output directory."),
) -> None:
    """Extract a main paper and its conservatively matched local supplements."""
    cfg = _build_config(config, provider, model, base_url, None, None)
    pipeline = ExtractionPipeline(config=cfg)
    result = pipeline.extract_bundle_with_details(
        main_file,
        checkpoint_dir=out_dir / ".checkpoints",
        resume=resume,
    )
    records = result.records
    summary = result.summary
    manifest = result.manifest
    out_dir.mkdir(parents=True, exist_ok=True)
    export_darwin_core_csv(records, out_dir / "occurrences_dwc.csv")
    export_geojson(records, out_dir / "occurrences.geojson")
    export_json(records, out_dir / "occurrences.json")
    (out_dir / "bundle_manifest.json").write_text(
        json.dumps(manifest.model_dump(mode="json"), ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    (out_dir / "bundle_graph.json").write_text(
        result.evidence_graph.model_dump_json(indent=2),
        encoding="utf-8",
    )
    (out_dir / "coverage_reports.json").write_text(
        json.dumps(
            {path: report.model_dump(mode="json") for path, report in result.coverage_reports.items()},
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )
    (out_dir / "run_metadata.json").write_text(
        json.dumps(summary.model_dump(mode="json"), ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    typer.echo(
        f"[OK] Processed {summary.succeeded_files}/{summary.total_files} bundle files; "
        f"extracted {summary.total_records} records; tokens={summary.total_tokens}"
    )
    typer.echo(f"     Manifest: {out_dir / 'bundle_manifest.json'}")
    for error in summary.failed_files:
        typer.echo(f"[WARN] Failed {error.source_file}: {error.error}")
    for error in summary.partial_files:
        typer.echo(f"[WARN] Partial {error.source_file}: {error.error}")
    if summary.failed_files:
        raise typer.Exit(code=1)


@app.command("evaluate")
def evaluate(
    predicted: Path = typer.Argument(..., help="Predicted occurrences JSON or DwC CSV file."),
    ground_truth: Path = typer.Argument(..., help="Ground truth CSV benchmark file."),
    threshold_km: float = typer.Option(50.0, "--threshold-km", help="Spatial matching threshold in km."),
    deduplicate_predictions: bool = typer.Option(False, "--deduplicate-predictions", help="Score unique prediction records."),
    locality_mode: str = typer.Option("strict", "--locality-mode", help="Locality matching mode: strict or normalized."),
    out: Optional[Path] = typer.Option(None, "--out", "-o", help="Optional Markdown report path."),
) -> None:
    """Benchmark extracted occurrences against a ground-truth CSV dataset."""
    pred_records = load_predicted_records(predicted)
    report = evaluate_extractions(
        pred_records,
        ground_truth_path=ground_truth,
        distance_threshold_km=threshold_km,
        deduplicate_predictions=deduplicate_predictions,
        locality_mode=locality_mode,
    )
    md = format_evaluation_markdown(report)
    if out:
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(md, encoding="utf-8")
        typer.echo(f"[OK] Wrote evaluation report to {out}")
    typer.echo(md)


def _benchmark_specs(
    providers: Optional[str], matrix: Optional[Path], mineru: bool
) -> list[BenchmarkRunSpec]:
    if matrix is not None:
        return load_benchmark_matrix(matrix)
    specs: list[BenchmarkRunSpec] = []
    for raw in (providers or "mock").split(","):
        raw = raw.strip()
        if not raw:
            continue
        if ":" in raw:
            provider, model = raw.split(":", 1)
            specs.append(
                BenchmarkRunSpec(
                    name=raw,
                    provider=provider.strip(),
                    model=model.strip(),
                    mineru_enabled=mineru,
                )
            )
        else:
            specs.append(BenchmarkRunSpec(name=raw, provider=raw, mineru_enabled=mineru))
    return specs


@app.command("benchmark")
def benchmark_cmd(
    inputs: list[Path] = typer.Argument(..., help="Input files or directories to benchmark."),
    ground_truth: Path = typer.Option(..., "--ground-truth", "-g", help="Ground truth CSV file."),
    providers: Optional[str] = typer.Option(None, "--providers", "-p", help="Comma-separated provider or provider:model specs."),
    matrix: Optional[Path] = typer.Option(None, "--matrix", help="YAML ablation matrix defining `runs:`."),
    mineru: bool = typer.Option(False, "--mineru", help="Enable MinerU OCR for CLI --providers specs."),
    threshold_km: float = typer.Option(50.0, "--threshold-km", help="Spatial matching threshold in km."),
    out_dir: Optional[Path] = typer.Option(Path("./benchmark_out"), "--out-dir", "-o", help="Output directory for CSV/MD/JSON summary."),
) -> None:
    """Compare multiple LLM/parser/ablation configurations on the same benchmark dataset."""
    specs = _benchmark_specs(providers, matrix, mineru)
    rows = run_benchmark(
        inputs=list(inputs),
        ground_truth_path=ground_truth,
        specs=specs,
        distance_threshold_km=threshold_km,
        out_dir=out_dir,
    )
    typer.echo(format_benchmark_markdown(rows))
    if out_dir:
        typer.echo(f"\n[OK] Saved benchmark_summary.csv, benchmark_summary.md, and benchmark_results.json to {out_dir}")


@app.command("benchmark-corpus")
def benchmark_corpus_cmd(
    corpus: Path = typer.Argument(..., help="Versioned corpus directory containing manifest.csv."),
    providers: Optional[str] = typer.Option(None, "--providers", "-p", help="Comma-separated provider or provider:model specs."),
    matrix: Optional[Path] = typer.Option(None, "--matrix", help="YAML ablation matrix defining `runs:`."),
    mineru: bool = typer.Option(False, "--mineru", help="Enable MinerU OCR for CLI --providers specs."),
    threshold_km: float = typer.Option(50.0, "--threshold-km", help="Spatial matching threshold in km."),
    split: Optional[str] = typer.Option(None, "--split", help="Evaluate only dev or test papers."),
    paper_ids: Optional[list[str]] = typer.Option(None, "--paper-id", help="Evaluate only the specified paper ID; may be repeated."),
    deduplicate_predictions: bool = typer.Option(False, "--deduplicate-predictions", help="Score unique prediction records while preserving raw predictions."),
    locality_mode: str = typer.Option("strict", "--locality-mode", help="Locality matching mode: strict or normalized."),
    scope_rules_path: Optional[Path] = typer.Option(None, "--scope-rules", help="JSON file defining per-paper page scopes."),
    out_dir: Optional[Path] = typer.Option(Path("./benchmark_out"), "--out-dir", "-o", help="Output directory for summary and per-paper reports."),
) -> None:
    """Evaluate each annotated paper independently, then summarize overall and by group."""
    specs = _benchmark_specs(providers, matrix, mineru)
    scope_rules = None
    if scope_rules_path is not None:
        scope_data = json.loads(scope_rules_path.read_text(encoding="utf-8"))
        scope_rules = {paper_id: rule["pages"] for paper_id, rule in scope_data["papers"].items()}
    rows = run_corpus_benchmark(
        corpus_dir=corpus,
        specs=specs,
        distance_threshold_km=threshold_km,
        out_dir=out_dir,
        split=split,
        paper_ids=paper_ids,
        deduplicate_predictions=deduplicate_predictions,
        locality_mode=locality_mode,
        scope_rules=scope_rules,
    )
    typer.echo(format_benchmark_markdown(rows))
    if out_dir:
        typer.echo(f"\n[OK] Saved overall, per-paper, and grouped benchmark reports to {out_dir}")


@app.command("ui")
def launch_ui(
    port: int = typer.Option(8501, "--port", help="Port for Streamlit server."),
) -> None:
    """Launch the optional Streamlit Human-in-the-Loop review workbench."""
    app_path = Path(__file__).resolve().parent / "ui" / "app.py"
    cmd = [
        sys.executable,
        "-m",
        "streamlit",
        "run",
        str(app_path),
        "--server.port",
        str(port),
    ]
    raise typer.Exit(code=subprocess.call(cmd))


if __name__ == "__main__":
    app()
