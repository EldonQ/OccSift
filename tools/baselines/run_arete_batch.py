from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

from occsift.geo.coords import parse_coordinate_pair


def _resolve_path(value: str) -> Path:
    path = Path(value)
    return path if path.is_absolute() else ROOT / path


def _load_usage(path: Path) -> list[dict]:
    if not path.is_file():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def _georeferenced_count(path: Path) -> int:
    if not path.is_file():
        return 0
    count = 0
    with path.open("r", encoding="utf-8-sig", newline="") as fh:
        for row in csv.DictReader(fh):
            value = re.sub(r"<U\+([0-9A-Fa-f]{4})>", lambda match: chr(int(match.group(1), 16)), row.get("Coordinates", ""))
            if parse_coordinate_pair(value):
                count += 1
    return count


def main() -> None:
    parser = argparse.ArgumentParser(description="Run arete 0.2 over a CSV manifest with per-paper token logging.")
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--rscript", type=Path, default=ROOT / "D:/R/R-4.4.3/bin/Rscript.exe")
    parser.add_argument("--runner", type=Path, default=ROOT / ".tools/arete/run_arete_head_to_head.R")
    args = parser.parse_args()

    with args.manifest.open("r", encoding="utf-8-sig", newline="") as fh:
        rows = list(csv.DictReader(fh))

    summary: list[dict[str, object]] = []
    for row in rows:
        paper_id = row["paper_id"].strip()
        input_path = _resolve_path(row["input"].strip())
        out_dir = _resolve_path(row["out_dir"].strip())
        out_dir.mkdir(parents=True, exist_ok=True)
        usage_path = out_dir / "usage.jsonl"
        metadata_path = out_dir / "run_metadata.json"
        output_path = out_dir / "arete_output.csv"
        if any(path.exists() for path in (usage_path, metadata_path, output_path)):
            raise FileExistsError(f"Refusing to overwrite an existing arete run: {out_dir}")
        log_path = out_dir / "arete_run.log"
        env = os.environ.copy()
        env.update(
            ARETE_INPUT=str(input_path),
            ARETE_OUT_DIR=str(out_dir),
            ARETE_USAGE_PATH=str(usage_path),
        )
        with log_path.open("w", encoding="utf-8") as log:
            proc = subprocess.run(
                [str(args.rscript), str(args.runner)],
                cwd=ROOT,
                env=env,
                stdout=log,
                stderr=subprocess.STDOUT,
                check=False,
            )

        calls = _load_usage(usage_path)
        successful_calls = [call for call in calls if call.get("status") == "ok"]
        journal_errors = [call.get("error") for call in calls if call.get("status") != "ok"]
        truncated_calls = [call.get("response_id") for call in successful_calls if call.get("finish_reason") != "stop"]
        georeferenced_records = _georeferenced_count(output_path) if output_path.is_file() else 0
        totals = {
            key: sum(int(((call.get("usage") or {}).get(key, 0) or 0)) for call in successful_calls)
            for key in ("prompt_tokens", "completion_tokens", "total_tokens")
        }
        entry: dict[str, object] = {
            "paper_id": paper_id,
            "input": str(input_path),
            "out_dir": str(out_dir),
            "status": "failed" if proc.returncode or journal_errors or truncated_calls or not output_path.is_file() else "ok",
            "output_records": 0,
            "georeferenced_records": georeferenced_records,
            "api_calls": len(calls),
            "successful_api_calls": len(successful_calls),
            **totals,
            "error": "" if proc.returncode == 0 else f"Rscript exited {proc.returncode}; see {log_path}",
        }
        if journal_errors:
            entry["error"] = "; ".join(str(item) for item in journal_errors)
        if truncated_calls:
            entry["error"] = f"Truncated responses: {truncated_calls}"
        if proc.returncode == 0 and metadata_path.is_file():
            metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
            prompt_files = []
            for call in calls:
                prompt_hash = call.get("prompt_sha256")
                prompt_path = out_dir / "transmitted_prompts" / f"prompt_{prompt_hash}.txt"
                if not prompt_path.is_file():
                    entry["status"] = "failed"
                    entry["error"] = f"Missing transmitted prompt asset: {prompt_path}"
                    continue
                prompt_files.append({"file": prompt_path.name, "path": str(prompt_path), "sha256": hashlib.sha256(prompt_path.read_bytes()).hexdigest()})
            metadata["prompt_files"] = prompt_files
            prompt_hashes = [item["sha256"] for item in prompt_files]
            transmitted_hashes = [call.get("prompt_sha256") for call in calls]
            if prompt_hashes != transmitted_hashes:
                entry["status"] = "failed"
                entry["error"] = "Archived prompt hashes do not match transmitted prompt hashes"
            metadata["api_calls"] = len(calls)
            metadata["successful_api_calls"] = len(successful_calls)
            metadata["journal_status"] = entry["status"]
            metadata["token_usage"] = totals
            metadata["georeferenced_records"] = georeferenced_records
            metadata["georeferenced_records_note"] = "Counted by OccSift coordinate parser after decoding arete Unicode escapes."
            metadata["token_usage_note"] = "Summed from the instrumented arete Python bridge usage log."
            metadata_path.write_text(json.dumps(metadata, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            entry.update(
                output_records=metadata.get("output_records", 0),
                georeferenced_records=georeferenced_records,
                api_calls=len(calls),
                **totals,
            )
        summary.append(entry)
        print(f"{paper_id}: {entry['status']}")

    summary_dir = args.manifest.resolve().parent
    (summary_dir / "arete_batch_summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    with (summary_dir / "arete_batch_summary.csv").open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(summary[0]) if summary else [])
        writer.writeheader()
        writer.writerows(summary)
    if any(entry["status"] != "ok" for entry in summary):
        sys.exit(1)


if __name__ == "__main__":
    main()
