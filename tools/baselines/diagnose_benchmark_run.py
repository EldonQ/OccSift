from __future__ import annotations

import argparse
import csv
import json
import re
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

from occsift.evaluate import _deduplicate_records, _norm_species, load_ground_truth_csv
from occsift.schemas import OccurrenceRecord

try:
    from replay_relation_paths import matched_indices
except ModuleNotFoundError:
    from tools.baselines.replay_relation_paths import matched_indices


def _canonical_name(name: str) -> str:
    text = name.strip()
    morphospecies = re.match(r"^([A-Z][a-z]+ sp\. \d+)", text)
    if morphospecies:
        return _norm_species(morphospecies.group(1))
    qualified = re.match(r"^([A-Z][a-z]+ (?:cf\.|aff\.) [a-z]+)", text)
    if qualified:
        return _norm_species(qualified.group(1))
    match = re.match(r"^([A-Z][a-z]+ [a-z-]+)", text)
    return _norm_species(match.group(1) if match else text)


def main() -> None:
    parser = argparse.ArgumentParser(description="Diagnose benchmark false positives and false negatives.")
    parser.add_argument("run_dir", type=Path)
    parser.add_argument("--corpus", type=Path, required=True)
    parser.add_argument("--threshold-km", type=float, default=50.0)
    parser.add_argument("--locality-mode", choices=["strict", "normalized"], default="strict")
    parser.add_argument("--scope-rules", type=Path)
    parser.add_argument("--out-dir", type=Path)
    args = parser.parse_args()

    scope_rules = {}
    if args.scope_rules:
        scope_data = json.loads(args.scope_rules.read_text(encoding="utf-8"))
        scope_rules = {paper_id: rule["pages"] for paper_id, rule in scope_data["papers"].items()}

    metadata = json.loads((args.run_dir / "run_metadata.json").read_text(encoding="utf-8"))
    with (args.corpus / "manifest.csv").open("r", encoding="utf-8-sig", newline="") as fh:
        manifest = {row["paper_id"]: row for row in csv.DictReader(fh)}

    prediction_sets: list[tuple[str, str, list[dict[str, object]]]] = []
    if metadata.get("prediction_files"):
        for filename in metadata["prediction_files"]:
            run_name = filename.removeprefix("predictions_").removesuffix(".json")
            predictions = json.loads((args.run_dir / filename).read_text(encoding="utf-8"))
            for paper_id, paper in manifest.items():
                pdf = (args.corpus / "documents" / paper["language"] / paper["taxon_group"] / f"{paper_id}.pdf").resolve()
                jats = (args.corpus / "qc" / f"{paper_id}.jats.xml").resolve()
                paper_predictions = [item for item in predictions if Path(item["source_file"]).resolve() in {pdf, jats}]
                if paper_predictions:
                    prediction_sets.append((run_name, paper_id, paper_predictions))
    else:
        for path in sorted((args.run_dir / "predictions").glob("*.json")):
            match = re.fullmatch(r"(.+)_repeat_(\d+)", path.stem)
            if match is None:
                raise ValueError(f"Cannot infer paper ID from prediction filename: {path}")
            prediction_sets.append((path.stem, match.group(1), json.loads(path.read_text(encoding="utf-8"))))

    diagnosis: list[dict[str, object]] = []
    for run_name, paper_id, raw_predictions in prediction_sets:
        if paper_id in scope_rules:
            allowed_pages = {page for start, end in scope_rules[paper_id] for page in range(start, end + 1)}
            raw_predictions = [
                item
                for item in raw_predictions
                if any(page in allowed_pages for page in range(int(item.get("page_start", 1)), int(item.get("page_end", 1)) + 1))
            ]
        records = _deduplicate_records([OccurrenceRecord.model_validate(item) for item in raw_predictions], args.locality_mode)
        truth = load_ground_truth_csv(args.corpus / "ground_truth" / f"{paper_id}.csv")
        matched = matched_indices(records, truth, args.threshold_km)
        truth_names = {_canonical_name(item.scientific_name) for item in truth}
        truth_coordinated_names = {
            _canonical_name(item.scientific_name)
            for item in truth
            if item.decimal_latitude is not None and item.decimal_longitude is not None
        }
        for index, record in enumerate(records):
            if index in matched:
                continue
            pred = record.model_dump(mode="json")
            name = _canonical_name(record.scientific_name)
            if name not in truth_names:
                issue = "predicted_name_not_in_truth"
            elif name in truth_coordinated_names and record.decimal_latitude is not None and record.decimal_longitude is not None:
                issue = "predicted_coordinate_mismatch"
            else:
                issue = "predicted_locality_mismatch"
            diagnosis.append(_row(run_name, paper_id, issue, "prediction", pred, "Species found, but no coordinate-first/locality match within threshold."))

        remaining_matches = Counter(_canonical_name(records[index].scientific_name) for index in matched)
        for item in truth:
            name = _canonical_name(item.scientific_name)
            if remaining_matches[name]:
                remaining_matches[name] -= 1
                continue
            predicted_names = {_canonical_name(record.scientific_name) for record in records}
            issue = "unmatched_truth_locality" if name in predicted_names else "unmatched_truth_name"
            diagnosis.append(
                {
                    "run": run_name,
                    "paper_id": paper_id,
                    "issue_type": issue,
                    "side": "truth",
                    "scientificName": item.scientific_name,
                    "verbatimLocality": item.verbatim_locality or "",
                    "decimalLatitude": item.decimal_latitude if item.decimal_latitude is not None else "",
                    "decimalLongitude": item.decimal_longitude if item.decimal_longitude is not None else "",
                    "detail": "",
                }
            )

    out_dir = args.out_dir.resolve() if args.out_dir else args.run_dir
    out_dir.mkdir(parents=True, exist_ok=True)
    output = out_dir / "diagnosis.csv"
    fields = ["run", "paper_id", "issue_type", "side", "scientificName", "verbatimLocality", "decimalLatitude", "decimalLongitude", "detail"]
    with output.open("w", encoding="utf-8-sig", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=fields)
        writer.writeheader()
        writer.writerows(diagnosis)

    counts = Counter((row["run"], row["paper_id"], row["issue_type"]) for row in diagnosis)
    summary = out_dir / "diagnosis_summary.csv"
    with summary.open("w", encoding="utf-8-sig", newline="") as fh:
        writer = csv.writer(fh)
        writer.writerow(["run", "paper_id", "issue_type", "count"])
        for (run, paper_id, issue), count in sorted(counts.items()):
            writer.writerow([run, paper_id, issue, count])
    print(f"wrote {output} and {summary}: {len(diagnosis)} issues")


def _row(run: str, paper_id: str, issue: str, side: str, pred: dict[str, object], detail: str = "") -> dict[str, object]:
    return {
        "run": run,
        "paper_id": paper_id,
        "issue_type": issue,
        "side": side,
        "scientificName": pred.get("scientific_name", ""),
        "verbatimLocality": pred.get("verbatim_locality") or "",
        "decimalLatitude": pred.get("decimal_latitude") if pred.get("decimal_latitude") is not None else "",
        "decimalLongitude": pred.get("decimal_longitude") if pred.get("decimal_longitude") is not None else "",
        "detail": detail,
    }


if __name__ == "__main__":
    main()
