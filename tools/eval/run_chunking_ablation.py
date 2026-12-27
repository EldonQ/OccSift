from __future__ import annotations

import argparse
import csv
import hashlib
import json
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from occsift.chunking import chunk_document
from occsift.config import ChunkingConfig, LLMConfig, OccSiftConfig
from occsift.evaluate import evaluate_extractions
from occsift.ingest import parse_document
from occsift.llm.clients import create_llm_client
from occsift.llm.prompts import SYSTEM_PROMPT
from occsift.pipeline import ExtractionPipeline
from occsift.schemas import OccurrenceRecord


@dataclass(frozen=True)
class Variant:
    name: str
    strategy: str
    max_chars: int
    overlap_chars: int
    whole_doc_max_chars: int


class UsageTrackingClient:
    def __init__(self, inner: object, response_dir: Path) -> None:
        self.inner = inner
        self.response_dir = response_dir
        self.usage = {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0}
        self.calls = 0
        self.response_log: list[dict[str, object]] = []

    def complete_json(self, system_prompt: str, user_prompt: str) -> str:
        raw = self.inner.complete_json(system_prompt, user_prompt)
        self.calls += 1
        usage = getattr(self.inner, "last_usage", None) or {}
        call_usage = {key: int(usage.get(key, 0) or 0) for key in self.usage}
        for key in self.usage:
            self.usage[key] += call_usage[key]
        response_path = self.response_dir / f"call_{self.calls:03d}.txt"
        response_path.parent.mkdir(parents=True, exist_ok=True)
        response_path.write_text(raw, encoding="utf-8")
        self.response_log.append(
            {
                "call": self.calls,
                "response_file": str(response_path),
                "response_chars": len(raw),
                "response_sha256": hashlib.sha256(raw.encode("utf-8")).hexdigest(),
                "usage": call_usage,
            }
        )
        return raw

    def __getattr__(self, name: str) -> object:
        return getattr(self.inner, name)


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _load_manifest(corpus: Path) -> dict[str, dict[str, str]]:
    with (corpus / "manifest.csv").open(encoding="utf-8-sig", newline="") as fh:
        return {row["paper_id"]: row for row in csv.DictReader(fh)}


def _write_json(path: Path, payload: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def _load_checkpoint(path: Path) -> Optional[dict[str, object]]:
    if not path.is_file():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return None


def _variants() -> list[Variant]:
    return [
        Variant("whole_document", "whole_document", 3500, 400, 24000),
        Variant("auto_current", "auto", 3500, 400, 24000),
        Variant("section_12k", "chunked", 12000, 1000, 24000),
    ]


def _summary_markdown(rows: list[dict[str, object]]) -> str:
    lines = [
        "# LLM context-strategy ablation",
        "",
        "File-level deterministic PDF parsers were bypassed. All variants used the same PDF text, prompt, model, and evaluation rules.",
        "",
        "| Paper | Variant | Status | Chunks | Raw | Evaluated | Dup % | TP | FP | FN | P | R | F1 | Grounding | Relation G | Median km | Tokens | Seconds |",
        "|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for row in rows:
        lines.append(
            "| {paper_id} | {variant} | {status} | {n_chunks} | {raw_records} | {evaluated_records} | {duplicate_rate} | "
            "{true_positives} | {false_positives} | {false_negatives} | {precision} | {recall} | {f1} | "
            "{grounding_rate} | {relation_grounding_rate} | {median_geo_error_km} | {total_tokens} | {elapsed_s} |".format(**row)
        )
    return "\n".join(lines) + "\n"


def _summary_row(result: dict[str, object]) -> dict[str, object]:
    evaluation = result.get("evaluation") or {}
    return {
        "paper_id": result["paper_id"],
        "variant": result["variant"],
        "status": result["status"],
        "error": result.get("error"),
        "n_chunks": result.get("n_chunks"),
        "raw_records": result.get("raw_records", 0),
        "evaluated_records": result.get("evaluated_records", 0),
        "n_ground_truth": result.get("n_ground_truth", 0),
        "duplicate_rate": result.get("duplicate_rate", 0.0),
        "true_positives": evaluation.get("true_positives", 0),
        "false_positives": evaluation.get("false_positives", 0),
        "false_negatives": evaluation.get("false_negatives", result.get("n_ground_truth", 0)),
        "precision": evaluation.get("precision", 0.0),
        "recall": evaluation.get("recall", 0.0),
        "f1": evaluation.get("f1", 0.0),
        "grounding_rate": evaluation.get("grounding_rate", 0.0),
        "relation_grounding_rate": evaluation.get("relation_grounding_rate", 0.0),
        "median_geo_error_km": evaluation.get("median_geo_error_km"),
        "total_tokens": (result.get("usage") or {}).get("total_tokens", 0),
        "elapsed_s": result.get("elapsed_s", 0.0),
    }


def _aggregate_rows(rows: list[dict[str, object]]) -> list[dict[str, object]]:
    aggregated: list[dict[str, object]] = []
    for variant in dict.fromkeys(str(row["variant"]) for row in rows):
        subset = [row for row in rows if row["variant"] == variant]
        tp = sum(int(row["true_positives"]) for row in subset)
        fp = sum(int(row["false_positives"]) for row in subset)
        fn = sum(int(row["false_negatives"]) for row in subset)
        precision = round(tp / (tp + fp), 4) if tp + fp else 0.0
        recall = round(tp / (tp + fn), 4) if tp + fn else 0.0
        f1 = round(2 * precision * recall / (precision + recall), 4) if precision + recall else 0.0
        evaluated = sum(int(row["evaluated_records"]) for row in subset)
        grounding = round(
            sum(float(row["grounding_rate"]) * int(row["evaluated_records"]) for row in subset) / evaluated,
            4,
        ) if evaluated else 0.0
        relation_grounding = round(
            sum(float(row.get("relation_grounding_rate", 0.0)) * int(row["evaluated_records"]) for row in subset) / evaluated,
            4,
        ) if evaluated else 0.0
        aggregated.append(
            {
                "variant": variant,
                "papers": len(subset),
                "errors": sum(row["status"] != "ok" for row in subset),
                "true_positives": tp,
                "false_positives": fp,
                "false_negatives": fn,
                "precision": precision,
                "recall": recall,
                "f1": f1,
                "macro_paper_f1": round(sum(float(row["f1"]) for row in subset) / len(subset), 4) if subset else 0.0,
                "grounding_rate": grounding,
                "relation_grounding_rate": relation_grounding,
                "total_tokens": sum(int(row["total_tokens"]) for row in subset),
                "elapsed_s": round(sum(float(row["elapsed_s"]) for row in subset), 3),
            }
        )
    return aggregated


def main() -> None:
    parser = argparse.ArgumentParser(description="Run a dev-only LLM context-strategy ablation.")
    parser.add_argument("--corpus", type=Path, required=True)
    parser.add_argument("--out-dir", type=Path, required=True)
    parser.add_argument("--papers", required=True, help="Comma-separated IDs from the selected corpus.")
    parser.add_argument("--variants", default="whole_document,auto_current,section_12k")
    parser.add_argument("--provider", default="qianwenai")
    parser.add_argument("--model", default="qwen4-35b-a3b")
    parser.add_argument("--base-url", default=None)
    parser.add_argument("--reasoning-effort", default=None)
    parser.add_argument("--no-context-inheritance", action="store_true")
    parser.add_argument("--timeout-s", type=float, default=180.0)
    parser.add_argument("--max-retries", type=int, default=2)
    parser.add_argument("--max-tokens", type=int, default=10000)
    parser.add_argument("--distance-threshold-km", type=float, default=1.0)
    parser.add_argument("--structure-only", action="store_true")
    parser.add_argument("--resume", action="store_true")
    args = parser.parse_args()

    corpus = args.corpus.resolve()
    out_dir = args.out_dir.resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    manifest = _load_manifest(corpus)
    paper_ids = [item.strip() for item in args.papers.split(",") if item.strip()]
    for paper_id in paper_ids:
        row = manifest.get(paper_id)
        if row is None:
            raise ValueError(f"Paper not found in manifest: {paper_id}")
        if row["split"] != "dev":
            raise ValueError(f"Refusing non-dev paper in ablation: {paper_id} ({row['split']})")

    variants = _variants()
    selected_variants = {item.strip() for item in args.variants.split(",") if item.strip()}
    unknown = selected_variants - {variant.name for variant in variants}
    if unknown:
        raise ValueError(f"Unknown variants: {sorted(unknown)}")
    variants = [variant for variant in variants if variant.name in selected_variants]
    matrix = {
        "created_at": datetime.now(timezone.utc).isoformat(),
        "corpus_dir": str(corpus),
        "manifest_sha256": _sha256(corpus / "manifest.csv"),
        "prompt_sha256": hashlib.sha256(SYSTEM_PROMPT.encode("utf-8")).hexdigest(),
        "provider": args.provider,
        "model": args.model,
        "base_url": args.base_url,
        "reasoning_effort": args.reasoning_effort,
        "inherit_context": not args.no_context_inheritance,
        "timeout_s": args.timeout_s,
        "max_retries": args.max_retries,
        "max_tokens": args.max_tokens,
        "distance_threshold_km": args.distance_threshold_km,
        "deduplicate_predictions": True,
        "locality_mode": "normalized",
        "file_level_deterministic_parsers": False,
        "structure_only": args.structure_only,
        "papers": paper_ids,
        "variants": [variant.__dict__ for variant in variants],
    }
    _write_json(out_dir / "run_matrix.json", matrix)

    rows: list[dict[str, object]] = []
    structure_rows: list[dict[str, object]] = []
    for paper_id in paper_ids:
        manifest_row = manifest[paper_id]
        pdf = corpus / "documents" / manifest_row["language"] / manifest_row["taxon_group"] / f"{paper_id}.pdf"
        truth = corpus / "ground_truth" / f"{paper_id}.csv"
        if not pdf.is_file() or not truth.is_file():
            raise FileNotFoundError(f"Missing PDF or ground truth for {paper_id}")
        doc = parse_document(pdf)
        for variant in variants:
            config = OccSiftConfig(
                llm=LLMConfig(
                    provider=args.provider,
                    model=args.model,
                    base_url=args.base_url,
                    reasoning_effort=args.reasoning_effort,
                    timeout_s=args.timeout_s,
                    max_retries=args.max_retries,
                    max_tokens=args.max_tokens,
                ),
                chunking=ChunkingConfig(
                    strategy=variant.strategy,
                    max_chars=variant.max_chars,
                    overlap_chars=variant.overlap_chars,
                    whole_doc_max_chars=variant.whole_doc_max_chars,
                    inherit_context=not args.no_context_inheritance,
                ),
            )
            chunks = chunk_document(doc, config.chunking)
            chunk_lengths = [len(chunk.text) for chunk in chunks]
            structure_rows.append(
                {
                    "paper_id": paper_id,
                    "variant": variant.name,
                    "pages": len(doc.pages),
                    "n_chunks": len(chunks),
                    "total_chars": sum(chunk_lengths),
                    "max_chunk_chars": max(chunk_lengths) if chunk_lengths else 0,
                    "mean_chunk_chars": round(sum(chunk_lengths) / len(chunk_lengths), 1) if chunk_lengths else 0,
                    "approx_input_tokens": round(sum(chunk_lengths) / 2.5),
                }
            )
            if args.structure_only:
                continue

            checkpoint = out_dir / "checkpoints" / f"{paper_id}_{variant.name}.json"
            cached = _load_checkpoint(checkpoint) if args.resume else None
            if cached is not None and cached.get("status") == "ok":
                result = cached
                print(f"cached {paper_id} {variant.name}", flush=True)
            else:
                print(f"running {paper_id} {variant.name}", flush=True)
                started = time.monotonic()
                tracker = UsageTrackingClient(
                    create_llm_client(config.llm),
                    out_dir / "raw_responses" / f"{paper_id}_{variant.name}",
                )
                pipeline = ExtractionPipeline(config=config, llm_client=tracker)
                pipeline._reset_usage()
                try:
                    records = pipeline.extract_document(doc)
                    elapsed = round(time.monotonic() - started, 3)
                    report = evaluate_extractions(
                        records,
                        ground_truth_path=truth,
                        distance_threshold_km=args.distance_threshold_km,
                        deduplicate_predictions=True,
                        locality_mode="normalized",
                    )
                    raw_records = len(records)
                    duplicate_rate = round((raw_records - report.n_predicted) / raw_records, 4) if raw_records else 0.0
                    result = {
                        "paper_id": paper_id,
                        "variant": variant.name,
                        "status": "ok",
                        "error": None,
                        "n_chunks": len(chunks),
                        "raw_records": raw_records,
                        "evaluated_records": report.n_predicted,
                        "n_ground_truth": report.n_ground_truth,
                        "duplicate_rate": duplicate_rate,
                        "evaluation": report.model_dump(mode="json"),
                        "usage": dict(tracker.usage),
                        "llm_calls": tracker.calls,
                        "response_log": tracker.response_log,
                        "elapsed_s": elapsed,
                        "source_sha256": _sha256(pdf),
                        "ground_truth_sha256": _sha256(truth),
                    }
                    _write_json(out_dir / "predictions" / f"{paper_id}_{variant.name}.json", [r.model_dump(mode="json") for r in records])
                except Exception as exc:
                    elapsed = round(time.monotonic() - started, 3)
                    with truth.open(encoding="utf-8-sig", newline="") as fh:
                        n_ground_truth = sum(1 for _ in csv.DictReader(fh))
                    result = {
                        "paper_id": paper_id,
                        "variant": variant.name,
                        "status": "error",
                        "error": f"{type(exc).__name__}: {exc}",
                        "n_chunks": len(chunks),
                        "raw_records": 0,
                        "evaluated_records": 0,
                        "n_ground_truth": n_ground_truth,
                        "duplicate_rate": 0.0,
                        "evaluation": None,
                        "usage": dict(tracker.usage),
                        "llm_calls": tracker.calls,
                        "response_log": tracker.response_log,
                        "elapsed_s": elapsed,
                        "source_sha256": _sha256(pdf),
                        "ground_truth_sha256": _sha256(truth),
                    }
                _write_json(checkpoint, result)

            rows.append(_summary_row(result))

    if args.structure_only:
        with (out_dir / "structure.csv").open("w", encoding="utf-8-sig", newline="") as fh:
            writer = csv.DictWriter(fh, fieldnames=list(structure_rows[0].keys()) if structure_rows else [])
            writer.writeheader()
            writer.writerows(structure_rows)
        _write_json(out_dir / "structure.json", structure_rows)
        return

    rows = []
    for checkpoint in sorted((out_dir / "checkpoints").glob("*.json")):
        result = _load_checkpoint(checkpoint)
        if result is not None:
            rows.append(_summary_row(result))

    fieldnames = list(rows[0].keys()) if rows else []
    with (out_dir / "summary.csv").open("w", encoding="utf-8-sig", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)
    (out_dir / "summary.md").write_text(_summary_markdown(rows), encoding="utf-8")
    _write_json(out_dir / "summary.json", rows)
    aggregated = _aggregate_rows(rows)
    with (out_dir / "aggregate.csv").open("w", encoding="utf-8-sig", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(aggregated[0].keys()) if aggregated else [])
        writer.writeheader()
        writer.writerows(aggregated)
    _write_json(out_dir / "aggregate.json", aggregated)


if __name__ == "__main__":
    main()
