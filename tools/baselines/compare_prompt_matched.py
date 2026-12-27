from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import re
import statistics
from pathlib import Path

from compare_arete import compare_outputs
from run_prompt_matched_occsift import parse_arete_table

ROOT = Path(__file__).resolve().parents[2]


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read_jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def require(condition: bool, message: str) -> None:
    if not condition:
        raise RuntimeError(message)


def prompt_hashes(items: list[dict], occsift: bool = False, asset_dir: Path | None = None) -> dict[int, str]:
    hashes = {}
    for position, item in enumerate(items, start=1):
        if occsift:
            match = re.search(r"_txt_(\d+)\.txt$", item["file"])
            require(match is not None, f"Unrecognized prompt filename: {item['file']}")
            index = int(match.group(1))
        else:
            require(re.fullmatch(r"prompt_[0-9a-f]{64}\.txt", item["file"]) is not None, f"Unrecognized prompt filename: {item['file']}")
            index = position
        require(index not in hashes, f"Duplicate prompt index {index}")
        if not occsift:
            require(asset_dir is not None, "arete prompt asset directory is required")
            asset_path = asset_dir / item["file"]
            require(sha256(asset_path) == item["sha256"], f"Prompt hash mismatch: {asset_path}")
        hashes[index] = item["sha256"]
    return hashes


def usage_totals(entries: list[dict]) -> dict[str, int]:
    totals = {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0, "cached_tokens": 0}
    for entry in entries:
        usage = entry.get("usage") or {}
        for key in ("prompt_tokens", "completion_tokens", "total_tokens"):
            totals[key] += int(usage.get(key, 0) or 0)
        details = usage.get("prompt_tokens_details") or {}
        totals["cached_tokens"] += int(details.get("cached_tokens", usage.get("cached_tokens", 0)) or 0)
    return totals


def validate_journal(entries: list[dict], expected_hashes: dict[int, str], label: str, expected_config: dict) -> None:
    require(bool(entries), f"No journal entries for {label}")
    require(len(entries) == len(expected_hashes), f"Journal/prompt count mismatch for {label}")
    for entry in entries:
        require(entry.get("status") == "ok", f"API failure for {label}: {entry.get('error')}")
        require(entry.get("response_model") == "step-5", f"Unexpected response model for {label}: {entry.get('response_model')}")
        require(entry.get("finish_reason") == "stop", f"Truncated response for {label}: {entry.get('response_id')}")
        for key, expected in expected_config.items():
            actual = entry.get(key)
            if key in {"endpoint", "base_url"}:
                actual = (actual or "").rstrip("/")
                expected = expected.rstrip("/")
            require(actual == expected, f"Request configuration mismatch for {key} in {label}: {actual} != {expected}")
        raw = entry.get("raw_response")
        require(isinstance(raw, str), f"Missing raw response for {label}")
        require(entry.get("response_sha256") == hashlib.sha256(raw.encode("utf-8")).hexdigest(), f"Response hash mismatch for {label}")
    require([entry.get("prompt_sha256") for entry in entries] == [expected_hashes[index] for index in sorted(expected_hashes)], f"Transmitted prompt mismatch for {label}")


def validate_arete_csv_response(raw: str, label: str) -> None:
    delimiter = "\t" if "\t" in raw else "|"
    try:
        rows = list(csv.reader(io.StringIO(raw), delimiter=delimiter, skipinitialspace=True))
    except csv.Error as exc:
        raise RuntimeError(f"Malformed arete CSV response for {label}: {exc}") from exc
    normalized_rows = []
    for row in rows:
        if len(row) >= 2 and not row[0].strip() and not row[-1].strip():
            row = row[1:-1]
        normalized_rows.append(row)
    rows = normalized_rows
    require(bool(rows), f"Empty arete CSV response for {label}")
    header = [cell.strip().strip("|").lower() for cell in rows[0]]
    require(all(any(name in cell for cell in header) for name in ("species", "location", "coordinates")), f"Malformed arete CSV header for {label}")
    require(all(len(row) == 3 for row in rows if any(cell.strip() for cell in row)), f"Malformed arete CSV row width for {label}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Compare arete and OccSift under identical arete prompts.")
    parser.add_argument("--experiment", type=Path, required=True)
    parser.add_argument("--corpus", type=Path, required=True)
    parser.add_argument("--repeats", type=int, default=3)
    parser.add_argument("--distance-threshold-km", type=float, default=1.0)
    args = parser.parse_args()
    experiment = args.experiment.resolve()
    corpus = args.corpus.resolve()
    paper_ids = sorted(path.name for path in (experiment / "arete").iterdir() if path.is_dir())
    require(bool(paper_ids), "No arete paper directories found")
    occsift_journal_path = experiment / "occsift" / "raw_responses" / "responses.jsonl"
    occsift_journal = read_jsonl(occsift_journal_path) if occsift_journal_path.is_file() else None
    rows = []
    prompt_checks = []
    for paper_id in paper_ids:
        truth = corpus / "ground_truth" / f"{paper_id}.csv"
        require(truth.is_file(), f"Missing ground truth: {truth}")
        reference_prompts = None
        for repeat in range(1, args.repeats + 1):
            arete_dir = experiment / "arete" / paper_id / f"repeat_{repeat:02d}"
            occsift_dir = experiment / "occsift" / paper_id / f"repeat_{repeat:02d}"
            require((arete_dir / "arete_output.csv").is_file(), f"Missing arete output: {arete_dir}")
            require((occsift_dir / "predictions.json").is_file(), f"Missing OccSift output: {occsift_dir}")
            arete_metadata = json.loads((arete_dir / "run_metadata.json").read_text(encoding="utf-8"))
            occsift_metadata = json.loads((occsift_dir / "run_metadata.json").read_text(encoding="utf-8"))
            require(arete_metadata.get("journal_status") == "ok", f"arete run failed: {paper_id} repeat {repeat}")
            require(occsift_metadata.get("status") == "ok", f"OccSift run failed: {paper_id} repeat {repeat}")
            arete_prompts = prompt_hashes(arete_metadata["prompt_files"], asset_dir=arete_dir / "transmitted_prompts")
            occsift_prompts = prompt_hashes(occsift_metadata["prompt_files"], occsift=True)
            require(arete_prompts == occsift_prompts, f"Prompt asset mismatch: {paper_id} repeat {repeat}")
            if reference_prompts is None:
                reference_prompts = arete_prompts
            else:
                require(arete_prompts == reference_prompts, f"Prompt changed across repeats: {paper_id}")
            for key in ("model", "temperature", "reasoning_effort", "max_tokens"):
                require(arete_metadata[key] == occsift_metadata[key], f"Configuration mismatch for {key}: {paper_id} repeat {repeat}")
            require(arete_metadata["endpoint"].rstrip("/") == occsift_metadata["base_url"].rstrip("/"), f"Endpoint mismatch: {paper_id} repeat {repeat}")
            require(Path(arete_metadata["input"]).resolve() == Path(occsift_metadata["input_pdf"]).resolve(), f"Input path mismatch: {paper_id} repeat {repeat}")
            require(arete_metadata["input_sha256"] == occsift_metadata["input_pdf_sha256"], f"Input hash mismatch: {paper_id} repeat {repeat}")
            require(arete_metadata["package_source_sha256"] == sha256(ROOT / ".tools/arete/src/arete/R/00_auxiliary_functions.R"), f"arete extraction source hash mismatch: {paper_id} repeat {repeat}")
            require(arete_metadata["python_bridge_sha256"] == sha256(ROOT / ".tools/arete/src/arete/inst/python/3_GPT.py"), f"arete Python bridge hash mismatch: {paper_id} repeat {repeat}")
            require(arete_metadata["runner_sha256"] == sha256(ROOT / ".tools/arete/run_arete_head_to_head.R"), f"arete runner hash mismatch: {paper_id} repeat {repeat}")
            require(occsift_metadata["postprocessing_tool_sha256"] == sha256(ROOT / "tools" / "run_prompt_matched_occsift.py"), f"OccSift runner hash mismatch: {paper_id} repeat {repeat}")
            require(occsift_metadata["comparison_helper_sha256"] == sha256(ROOT / "tools" / "compare_arete.py"), f"Comparison helper hash mismatch: {paper_id} repeat {repeat}")
            arete_entries = read_jsonl(arete_dir / "usage.jsonl")
            if occsift_journal is None:
                require(bool(occsift_metadata.get("replay_journal")), f"Missing OccSift journal and replay source: {paper_id} repeat {repeat}")
                replay_entries = read_jsonl(Path(occsift_metadata["replay_journal"]))
                occsift_entries = [entry for entry in replay_entries if entry["paper_id"] == paper_id and entry["repeat"] == repeat]
            else:
                occsift_entries = [entry for entry in occsift_journal if entry["paper_id"] == paper_id and entry["repeat"] == repeat]
            arete_config = {
                "model": arete_metadata["model"],
                "endpoint": arete_metadata["endpoint"],
                "temperature": arete_metadata["temperature"],
                "reasoning_effort": arete_metadata["reasoning_effort"],
                "max_tokens": arete_metadata["max_tokens"],
            }
            occsift_config = {
                "model": occsift_metadata["model"],
                "base_url": occsift_metadata["base_url"],
                "temperature": occsift_metadata["temperature"],
                "reasoning_effort": occsift_metadata["reasoning_effort"],
                "max_tokens": occsift_metadata["max_tokens"],
            }
            validate_journal(arete_entries, arete_prompts, f"arete {paper_id} repeat {repeat}", arete_config)
            validate_journal(occsift_entries, occsift_prompts, f"OccSift {paper_id} repeat {repeat}", occsift_config)
            require(all(call["parse_status"] == "ok" for call in occsift_metadata["call_outcomes"]), f"OccSift parser failure: {paper_id} repeat {repeat}")
            raw_arete_records = 0
            for entry in arete_entries:
                validate_arete_csv_response(entry["raw_response"], f"arete {paper_id} repeat {repeat} {entry.get('response_id')}")
                raw_arete_records += len(parse_arete_table(entry["raw_response"]))
            require(raw_arete_records >= arete_metadata["output_records"], f"arete output exceeds parseable raw rows: {paper_id} repeat {repeat}")
            prompt_checks.append(
                {
                    "paper_id": paper_id,
                    "repeat": repeat,
                    "prompt_files": len(arete_prompts),
                    "prompt_sha256": arete_prompts,
                    "input_pdf_sha256": arete_metadata["input_sha256"],
                    "ground_truth_sha256": sha256(truth),
                    "transmitted_identical": True,
                }
            )
            comparison_dir = experiment / "comparison" / paper_id / f"repeat_{repeat:02d}"
            reports = compare_outputs(
                arete_dir / "arete_output.csv",
                occsift_dir / "predictions.json",
                truth,
                comparison_dir,
                distance_threshold_km=args.distance_threshold_km,
                locality_mode="normalized",
            )
            arete_usage = usage_totals(arete_entries)
            occsift_usage = usage_totals(occsift_entries)
            for system, report in reports.items():
                usage = arete_usage if system == "arete" else occsift_usage
                rows.append(
                    {
                        "paper_id": paper_id,
                        "repeat": repeat,
                        "system": system,
                        "n_predicted": report["n_predicted"],
                        "n_ground_truth": report["n_ground_truth"],
                        "true_positives": report["true_positives"],
                        "false_positives": report["false_positives"],
                        "false_negatives": report["false_negatives"],
                        "precision": report["precision"],
                        "recall": report["recall"],
                        "f1": report["f1"],
                        "prompt_tokens": usage["prompt_tokens"],
                        "completion_tokens": usage["completion_tokens"],
                        "total_tokens": usage["total_tokens"],
                        "cached_tokens": usage["cached_tokens"],
                    }
                )
    aggregate = []
    for paper_id in paper_ids:
        for system in ["arete", "occsift"]:
            subset = [row for row in rows if row["paper_id"] == paper_id and row["system"] == system]
            aggregate.append(
                {
                    "paper_id": paper_id,
                    "system": system,
                    "runs": len(subset),
                    "precision_median": statistics.median(row["precision"] for row in subset),
                    "recall_median": statistics.median(row["recall"] for row in subset),
                    "f1_median": statistics.median(row["f1"] for row in subset),
                    "f1_min": min(row["f1"] for row in subset),
                    "f1_max": max(row["f1"] for row in subset),
                    "prompt_tokens_median": statistics.median(row["prompt_tokens"] for row in subset),
                    "completion_tokens_median": statistics.median(row["completion_tokens"] for row in subset),
                    "total_tokens_median": statistics.median(row["total_tokens"] for row in subset),
                    "cached_tokens_median": statistics.median(row["cached_tokens"] for row in subset),
                }
            )
    interpretation = (
        "Same canonical arete prompt bytes, model, endpoint, temperature 0.2, reasoning effort low, input PDF, and 16K output budget. "
        "arete uses its native extraction and table cleanup; OccSift uses arete-style table parsing plus provenance, graph, and QC post-processing. "
        "The evaluator parses coordinates identically for both systems. Post-processing is not matched, and this call path does not evaluate arete geocoding "
        "or demonstrate benefits of provenance, graph validation, or QC. References are curated AI-assisted development labels, not independent human annotation."
    )
    failure_accounting_path = experiment / "failure_accounting.json"
    payload = {
        "interpretation": interpretation,
        "distance_threshold_km": args.distance_threshold_km,
        "failure_accounting": json.loads(failure_accounting_path.read_text(encoding="utf-8")) if failure_accounting_path.is_file() else None,
        "harness": {
            "compare_tool_sha256": sha256(Path(__file__)),
            "occsift_runner_sha256": sha256(ROOT / "tools" / "run_prompt_matched_occsift.py"),
            "comparison_helper_sha256": sha256(ROOT / "tools" / "compare_arete.py"),
            "arete_batch_runner_sha256": sha256(ROOT / "tools" / "run_arete_batch.py"),
            "arete_package_source_sha256": arete_metadata["package_source_sha256"],
            "arete_python_bridge_sha256": arete_metadata["python_bridge_sha256"],
            "arete_r_runner_sha256": arete_metadata["runner_sha256"],
        },
        "prompt_checks": prompt_checks,
        "rows": rows,
        "aggregate": aggregate,
    }
    (experiment / "prompt_matched_comparison.json").write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    with (experiment / "prompt_matched_runs.csv").open("w", encoding="utf-8-sig", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    with (experiment / "prompt_matched_aggregate.csv").open("w", encoding="utf-8-sig", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(aggregate[0]))
        writer.writeheader()
        writer.writerows(aggregate)
    lines = [
        "# Prompt-matched arete versus OccSift",
        "",
        f"Same canonical arete prompt bytes, StepFun `step-5`, temperature 0.2, input text, and 16K output budget. {args.repeats} runs per paper.",
        "",
        "| Paper | System | Precision | Recall | F1 | F1 range | Prompt tokens | Completion tokens | Total tokens |",
        "|---|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for row in aggregate:
        lines.append(
            f"| {row['paper_id']} | {row['system']} | {row['precision_median']:.3f} | {row['recall_median']:.3f} | {row['f1_median']:.3f} | "
            f"{row['f1_min']:.3f}–{row['f1_max']:.3f} | {row['prompt_tokens_median']:,.0f} | {row['completion_tokens_median']:,.0f} | {row['total_tokens_median']:,.0f} |"
        )
    lines.extend(["", interpretation, ""])
    (experiment / "prompt_matched_report.md").write_text("\n".join(lines), encoding="utf-8")
    print(json.dumps({"papers": len(paper_ids), "runs": len(rows), "prompt_checks": len(prompt_checks)}))


if __name__ == "__main__":
    main()
