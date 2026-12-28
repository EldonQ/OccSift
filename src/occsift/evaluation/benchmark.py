"""Benchmark runner for comparing models, parsers and extraction settings."""

from __future__ import annotations

import csv
import hashlib
import json
import statistics
import time
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Literal, Optional

import yaml
from pydantic import BaseModel, ConfigDict

from occsift.config import OccSiftConfig
from occsift.evaluation.metrics import evaluate_extractions
from occsift.parsers.document import parse_document
from occsift.llm.clients import create_llm_client
from occsift.llm.prompts import SYSTEM_PROMPT
from occsift.pipeline.runner import ExtractionPipeline, discover_input_files
from occsift.agents.point_agent import run_point_agent
from occsift.postprocess.taxonomy import GBIFTaxonomyResolver


class BenchmarkRunSpec(BaseModel):
    """Configuration variant to evaluate in a comparative or ablation benchmark."""

    model_config = ConfigDict(extra="forbid")

    name: str
    provider: str
    model: Optional[str] = None
    base_url: Optional[str] = None
    engine: Literal["pipeline", "point_agent"] = "pipeline"
    max_calls: int = 8
    mineru_enabled: bool = False
    mineru_model: str = "vlm"
    strategy: Literal["auto", "whole_document", "chunked"] = "auto"
    resolve_taxonomy: bool = False
    timeout_s: Optional[float] = None
    max_retries: Optional[int] = None
    max_tokens: Optional[int] = None
    prefer_jats: bool = False
    prefer_source_data: bool = False


class BenchmarkRow(BaseModel):
    """One row of benchmark results."""

    model_config = ConfigDict(extra="forbid")

    name: str
    provider: str
    model: str
    mineru_enabled: bool
    strategy: str
    resolve_taxonomy: bool
    n_predicted: int
    n_ground_truth: int
    true_positives: int
    precision: float
    recall: float
    f1: float
    grounding_rate: float
    relation_grounding_rate: float = 0.0
    median_geo_error_km: Optional[float] = None
    eoo_ratio: Optional[float] = None
    eoo_eligible_species: int = 0
    eoo_ratio_species: int = 0
    eoo_missing_species: int = 0
    elapsed_s: float
    total_tokens: int
    file_errors: list[str] = []


def load_benchmark_matrix(yaml_path: str | Path) -> list[BenchmarkRunSpec]:
    """Load an ablation/benchmark run matrix from a YAML file (`runs: [...]`)."""
    raw = Path(yaml_path).read_text(encoding="utf-8")
    data = yaml.safe_load(raw) or {}
    runs = data.get("runs", data if isinstance(data, list) else [])
    return [BenchmarkRunSpec.model_validate(item) for item in runs]


def _config_for_spec(spec: BenchmarkRunSpec, template: OccSiftConfig) -> OccSiftConfig:
    cfg = template.model_copy(deep=True)
    cfg.llm.provider = spec.provider
    if spec.model is not None:
        cfg.llm.model = spec.model
    if spec.base_url is not None:
        cfg.llm.base_url = spec.base_url
    cfg.mineru.enabled = spec.mineru_enabled
    cfg.mineru.model_version = spec.mineru_model  # type: ignore[assignment]
    cfg.chunking.strategy = spec.strategy
    cfg.taxonomy.enabled = spec.resolve_taxonomy
    if spec.timeout_s is not None:
        cfg.llm.timeout_s = spec.timeout_s
    if spec.max_retries is not None:
        cfg.llm.max_retries = spec.max_retries
    if spec.max_tokens is not None:
        cfg.llm.max_tokens = spec.max_tokens
    return cfg


def _pipeline_for_spec(spec: BenchmarkRunSpec, template: OccSiftConfig) -> ExtractionPipeline:
    return ExtractionPipeline(config=_config_for_spec(spec, template))


def _execute_spec_point_agent(
    spec: BenchmarkRunSpec,
    template: OccSiftConfig,
    inputs: list[Path],
) -> tuple[list, str, float, int, list[str]]:
    cfg = _config_for_spec(spec, template)
    if spec.max_tokens is None:
        cfg.llm.max_tokens = 1024
    if spec.max_retries is None:
        cfg.llm.max_retries = 0
    client = create_llm_client(cfg.llm)
    resolver = GBIFTaxonomyResolver(cfg.taxonomy) if cfg.taxonomy.enabled else None
    t0 = time.monotonic()
    records = []
    total_tokens = 0
    errors: list[str] = []
    for path in inputs:
        try:
            doc = parse_document(path, mineru_config=cfg.mineru if (cfg.mineru.enabled and path.suffix.lower() == ".pdf") else None)
            recs, report = run_point_agent(
                doc,
                client,
                max_calls=spec.max_calls,
                allow_read=True,
                taxonomy_resolver=resolver,
            )
            records.extend(recs)
            total_tokens += int(report.get("total_tokens", 0) or 0)
            if "error" in report:
                errors.append(f"{path}: {report['error']}")
        except Exception as exc:
            errors.append(f"{path}: {type(exc).__name__}: {exc}")
    elapsed = round(time.monotonic() - t0, 3)
    return records, cfg.llm.resolve_model(), elapsed, total_tokens, errors


def run_benchmark(
    inputs: list[str | Path],
    ground_truth_path: str | Path,
    specs: list[BenchmarkRunSpec],
    base_config: Optional[OccSiftConfig] = None,
    distance_threshold_km: float = 50.0,
    out_dir: Optional[str | Path] = None,
) -> list[BenchmarkRow]:
    """Run multiple LLM/parser/strategy configurations over the same inputs and evaluate against ground truth."""
    template = base_config or OccSiftConfig()
    rows: list[BenchmarkRow] = []
    resolved_inputs = discover_input_files(list(inputs))

    for spec in specs:
        if spec.engine == "point_agent":
            records, model_name, elapsed_s, total_tokens, file_errors = _execute_spec_point_agent(
                spec, template, resolved_inputs
            )
        else:
            pipeline = _pipeline_for_spec(spec, template)
            records, summary = pipeline.extract_batch(resolved_inputs)
            model_name = summary.model
            elapsed_s = summary.elapsed_s
            total_tokens = summary.total_tokens
            file_errors = [
                *[f"{error.source_file}: {error.error}" for error in summary.failed_files],
                *[f"{error.source_file}: partial: {error.error}" for error in getattr(summary, "partial_files", [])],
            ]
        report = evaluate_extractions(
            records,
            ground_truth_path=ground_truth_path,
            distance_threshold_km=distance_threshold_km,
        )
        rows.append(
            BenchmarkRow(
                name=spec.name,
                provider=spec.provider,
                model=model_name,
                mineru_enabled=spec.mineru_enabled,
                strategy=f"point_agent" if spec.engine == "point_agent" else spec.strategy,
                resolve_taxonomy=spec.resolve_taxonomy,
                n_predicted=report.n_predicted,
                n_ground_truth=report.n_ground_truth,
                true_positives=report.true_positives,
                precision=report.precision,
                recall=report.recall,
                f1=report.f1,
                grounding_rate=report.grounding_rate,
                relation_grounding_rate=report.relation_grounding_rate,
                median_geo_error_km=report.median_geo_error_km,
                eoo_ratio=report.eoo_ratio,
                eoo_eligible_species=report.eoo_eligible_species,
                eoo_ratio_species=report.eoo_ratio_species,
                eoo_missing_species=report.eoo_missing_species,
                elapsed_s=elapsed_s,
                total_tokens=total_tokens,
                file_errors=file_errors,
            )
        )

    if out_dir is not None:
        out_path = Path(out_dir)
        out_path.mkdir(parents=True, exist_ok=True)
        csv_path = out_path / "benchmark_summary.csv"
        fieldnames = list(BenchmarkRow.model_fields.keys())
        with csv_path.open("w", encoding="utf-8-sig", newline="") as fh:
            writer = csv.DictWriter(fh, fieldnames=fieldnames)
            writer.writeheader()
            for r in rows:
                writer.writerow(r.model_dump(mode="json"))

        md_path = out_path / "benchmark_summary.md"
        md_path.write_text(format_benchmark_markdown(rows), encoding="utf-8")

        json_path = out_path / "benchmark_results.json"
        json_path.write_text(
            json.dumps([r.model_dump(mode="json") for r in rows], ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

    return rows


def _write_csv(path: Path, rows: list[dict[str, object]], fieldnames: list[str]) -> None:
    with path.open("w", encoding="utf-8-sig", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def _mean(values: list[float]) -> Optional[float]:
    return round(statistics.mean(values), 4) if values else None


def run_corpus_benchmark(
    corpus_dir: str | Path,
    specs: list[BenchmarkRunSpec],
    base_config: Optional[OccSiftConfig] = None,
    distance_threshold_km: float = 50.0,
    out_dir: Optional[str | Path] = None,
    split: Optional[str] = None,
    paper_ids: Optional[list[str]] = None,
    deduplicate_predictions: bool = False,
    locality_mode: str = "strict",
    scope_rules: Optional[dict[str, list[list[int]]]] = None,
) -> list[BenchmarkRow]:
    corpus = Path(corpus_dir)
    with (corpus / "manifest.csv").open("r", encoding="utf-8-sig", newline="") as fh:
        manifest = list(csv.DictReader(fh))
    if split:
        manifest = [row for row in manifest if row["split"] == split]
    if paper_ids:
        manifest = [row for row in manifest if row["paper_id"] in set(paper_ids)]

    papers: list[dict[str, object]] = []
    for row in manifest:
        pdf = corpus / "documents" / row["language"] / row["taxon_group"] / f"{row['paper_id']}.pdf"
        truth = corpus / "ground_truth" / f"{row['paper_id']}.csv"
        if not row["sha256"] or not truth.is_file():
            continue
        if not pdf.is_file():
            raise FileNotFoundError(pdf)
        paper_id = row["paper_id"]
        with truth.open("r", encoding="utf-8-sig", newline="") as fh:
            truth_rows = list(csv.DictReader(fh))
        if any(item.get("paper_id") not in (None, "", paper_id) for item in truth_rows):
            raise ValueError(f"Ground-truth paper_id mismatch: {truth}")
        annotation_status = ";".join(sorted({item.get("annotation_status", "") for item in truth_rows if item.get("annotation_status")}))
        papers.append({**row, "pdf": pdf, "jats": corpus / "qc" / f"{paper_id}.jats.xml", "source_data": corpus / "source_data" / f"{paper_id}.gbif.csv", "truth": truth, "annotation_status": annotation_status})
    if not papers:
        raise ValueError("No annotated papers with PDFs found in corpus manifest")

    template = base_config or OccSiftConfig()
    summary_rows: list[BenchmarkRow] = []
    per_paper_rows: list[dict[str, object]] = []
    prediction_outputs: dict[str, list] = {}

    for spec in specs:
        input_paths: dict[str, Path] = {}
        for paper in papers:
            source_path = Path(paper["source_data"])
            jats_path = Path(paper["jats"])
            if spec.prefer_source_data and source_path.is_file():
                input_paths[str(paper["paper_id"])] = source_path
            elif spec.prefer_jats and jats_path.is_file():
                input_paths[str(paper["paper_id"])] = jats_path
            else:
                input_paths[str(paper["paper_id"])] = Path(paper["pdf"])
        if spec.engine == "point_agent":
            records, model_name, elapsed_s, total_tokens, file_errors = _execute_spec_point_agent(
                spec, template, list(input_paths.values())
            )
        else:
            pipeline = _pipeline_for_spec(spec, template)
            records, summary = pipeline.extract_batch(list(input_paths.values()))
            model_name = summary.model
            elapsed_s = summary.elapsed_s
            total_tokens = summary.total_tokens
            file_errors = [
                *[f"{error.source_file}: {error.error}" for error in summary.failed_files],
                *[f"{error.source_file}: partial: {error.error}" for error in getattr(summary, "partial_files", [])],
            ]
        prediction_outputs[spec.name] = records
        records_by_pdf: dict[Path, list] = defaultdict(list)
        for record in records:
            records_by_pdf[Path(record.source_file).resolve()].append(record)

        run_paper_rows: list[dict[str, object]] = []
        for paper in papers:
            input_path = input_paths[str(paper["paper_id"])].resolve()
            allowed_pages = None
            if input_path.suffix.lower() not in {".xml", ".jats", ".csv"} and scope_rules and paper["paper_id"] in scope_rules:
                allowed_pages = {
                    page
                    for start, end in scope_rules[paper["paper_id"]]
                    for page in range(start, end + 1)
                }
            report = evaluate_extractions(
                records_by_pdf.get(input_path, []),
                ground_truth_path=paper["truth"],
                distance_threshold_km=distance_threshold_km,
                deduplicate_predictions=deduplicate_predictions,
                locality_mode=locality_mode,
                allowed_pages=allowed_pages,
            )
            run_paper_rows.append(
                {
                    "run": spec.name,
                    "paper_id": paper["paper_id"],
                    "language": paper["language"],
                    "taxon_group": paper["taxon_group"],
                    "split": paper["split"],
                    "input_format": input_path.suffix.lower().lstrip("."),
                    "annotation_status": paper["annotation_status"],
                    "n_predicted": report.n_predicted,
                    "scope_filtered_predictions": report.scope_filtered_predictions,
                    "n_ground_truth": report.n_ground_truth,
                    "true_positives": report.true_positives,
                    "false_positives": report.false_positives,
                    "false_negatives": report.false_negatives,
                    "precision": report.precision,
                    "recall": report.recall,
                    "f1": report.f1,
                    "grounding_rate": report.grounding_rate,
                    "relation_grounding_rate": report.relation_grounding_rate,
                    "relation_audited_records": report.relation_audited_records,
                    "relation_supported_records": report.relation_supported_records,
                    "median_geo_error_km": report.median_geo_error_km,
                    "eoo_ratio": report.eoo_ratio,
                    "eoo_eligible_species": report.eoo_eligible_species,
                    "eoo_ratio_species": report.eoo_ratio_species,
                    "eoo_missing_species": report.eoo_missing_species,
                }
            )

        n_pred = sum(int(row["n_predicted"]) for row in run_paper_rows)
        n_truth = sum(int(row["n_ground_truth"]) for row in run_paper_rows)
        tp = sum(int(row["true_positives"]) for row in run_paper_rows)
        precision = round(tp / n_pred, 4) if n_pred else 0.0
        recall = round(tp / n_truth, 4) if n_truth else 0.0
        f1 = round(2 * precision * recall / (precision + recall), 4) if precision + recall else 0.0
        geo_errors = [float(row["median_geo_error_km"]) for row in run_paper_rows if row["median_geo_error_km"] is not None]
        eoo_ratios = [float(row["eoo_ratio"]) for row in run_paper_rows if row["eoo_ratio"] is not None]
        grounding = round(
            sum(float(row["grounding_rate"]) * int(row["n_predicted"]) for row in run_paper_rows) / n_pred,
            4,
        ) if n_pred else 0.0
        relation_audited = sum(int(row["relation_audited_records"]) for row in run_paper_rows)
        relation_supported = sum(int(row["relation_supported_records"]) for row in run_paper_rows)
        relation_grounding = round(relation_supported / relation_audited, 4) if relation_audited else 0.0

        summary_rows.append(
            BenchmarkRow(
                name=spec.name,
                provider=spec.provider,
                model=model_name,
                mineru_enabled=spec.mineru_enabled,
                strategy="point_agent" if spec.engine == "point_agent" else spec.strategy,
                resolve_taxonomy=spec.resolve_taxonomy,
                n_predicted=n_pred,
                n_ground_truth=n_truth,
                true_positives=tp,
                precision=precision,
                recall=recall,
                f1=f1,
                grounding_rate=grounding,
                relation_grounding_rate=relation_grounding,
                median_geo_error_km=round(statistics.median(geo_errors), 3) if geo_errors else None,
                eoo_ratio=_mean(eoo_ratios),
                eoo_eligible_species=sum(int(row["eoo_eligible_species"]) for row in run_paper_rows),
                eoo_ratio_species=sum(int(row["eoo_ratio_species"]) for row in run_paper_rows),
                eoo_missing_species=sum(int(row["eoo_missing_species"]) for row in run_paper_rows),
                elapsed_s=elapsed_s,
                total_tokens=total_tokens,
                file_errors=file_errors,
            )
        )
        per_paper_rows.extend(run_paper_rows)

    if out_dir is not None:
        out_path = Path(out_dir)
        out_path.mkdir(parents=True, exist_ok=True)
        prediction_files = []
        for spec in specs:
            filename = f"predictions_{spec.name.replace('/', '_')}.json"
            (out_path / filename).write_text(
                json.dumps([record.model_dump(mode="json") for record in prediction_outputs[spec.name]], ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
            prediction_files.append(filename)
        run_metadata = {
            "created_at": datetime.now(timezone.utc).isoformat(),
            "corpus_dir": str(corpus.resolve()),
            "manifest_sha256": hashlib.sha256((corpus / "manifest.csv").read_bytes()).hexdigest(),
            "prompt_sha256": hashlib.sha256(SYSTEM_PROMPT.encode("utf-8")).hexdigest(),
            "split": split,
            "paper_ids": paper_ids,
            "distance_threshold_km": distance_threshold_km,
            "deduplicate_predictions": deduplicate_predictions,
            "locality_mode": locality_mode,
            "evaluator_version": "0.2.2" if deduplicate_predictions else ("0.2.1" if locality_mode == "normalized" else "0.1"),
            "scope_rules": scope_rules,
            "scope_rules_sha256": hashlib.sha256(json.dumps(scope_rules, sort_keys=True).encode("utf-8")).hexdigest() if scope_rules else None,
            "n_papers": len(papers),
            "specs": [spec.model_dump(mode="json") for spec in specs],
            "prediction_files": prediction_files,
        }
        (out_path / "run_metadata.json").write_text(
            json.dumps(run_metadata, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
        _write_csv(
            out_path / "benchmark_summary.csv",
            [row.model_dump(mode="json") for row in summary_rows],
            list(BenchmarkRow.model_fields.keys()),
        )
        (out_path / "benchmark_summary.md").write_text(format_benchmark_markdown(summary_rows), encoding="utf-8")
        (out_path / "benchmark_results.json").write_text(
            json.dumps([row.model_dump(mode="json") for row in summary_rows], ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        paper_fields = [
            "run", "paper_id", "language", "taxon_group", "split", "input_format", "annotation_status", "n_predicted", "scope_filtered_predictions", "n_ground_truth",
            "true_positives", "false_positives", "false_negatives", "precision", "recall", "f1",
            "grounding_rate", "relation_grounding_rate", "relation_audited_records", "relation_supported_records", "median_geo_error_km", "eoo_ratio",
            "eoo_eligible_species", "eoo_ratio_species", "eoo_missing_species",
        ]
        _write_csv(out_path / "benchmark_per_paper.csv", per_paper_rows, paper_fields)

        group_rows: list[dict[str, object]] = []
        for dimension in ("language", "taxon_group"):
            grouped: dict[tuple[str, str], list[dict[str, object]]] = defaultdict(list)
            for row in per_paper_rows:
                grouped[(str(row["run"]), str(row[dimension]))].append(row)
            for (run, value), rows in sorted(grouped.items()):
                group_rows.append(
                    {
                        "run": run,
                        "dimension": dimension,
                        "value": value,
                        "n_papers": len(rows),
                        "macro_precision": _mean([float(row["precision"]) for row in rows]),
                        "macro_recall": _mean([float(row["recall"]) for row in rows]),
                        "macro_f1": _mean([float(row["f1"]) for row in rows]),
                        "macro_grounding_rate": _mean([float(row["grounding_rate"]) for row in rows]),
                        "macro_relation_grounding_rate": _mean([float(row["relation_grounding_rate"]) for row in rows]),
                    }
                )
        _write_csv(
            out_path / "benchmark_by_group.csv",
            group_rows,
            ["run", "dimension", "value", "n_papers", "macro_precision", "macro_recall", "macro_f1", "macro_grounding_rate", "macro_relation_grounding_rate"],
        )

    return summary_rows


def format_benchmark_markdown(rows: list[BenchmarkRow]) -> str:
    """Format comparative benchmark rows as a Markdown table."""
    lines = [
        "# occsift Comparative Benchmark",
        "",
        "| Run | Provider | Model | MinerU | Strategy | GBIF | Pred/GT | P | R | F1 | Grounding | Relation Grounding | Med Err (km) | EOO Ratio | EOO Species | Time (s) | Tokens |",
        "| :--- | :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |",
    ]
    for r in rows:
        err = f"{r.median_geo_error_km:.2f}" if r.median_geo_error_km is not None else "N/A"
        eoo = f"{r.eoo_ratio:.3f}" if r.eoo_ratio is not None else "N/A"
        lines.append(
            f"| {r.name} | {r.provider} | {r.model} | {'yes' if r.mineru_enabled else 'no'} | "
            f"{r.strategy} | {'yes' if r.resolve_taxonomy else 'no'} | "
            f"{r.n_predicted}/{r.n_ground_truth} | {r.precision:.3f} | {r.recall:.3f} | "
            f"{r.f1:.3f} | {r.grounding_rate:.3f} | {r.relation_grounding_rate:.3f} | {err} | {eoo} | {r.eoo_ratio_species}/{r.eoo_eligible_species} | {r.elapsed_s:.2f} | {r.total_tokens} |"
        )
    for row in rows:
        if row.file_errors:
            lines.extend(["", f"## File errors: {row.name}", *[f"- {error}" for error in row.file_errors]])
    return "\n".join(lines)
