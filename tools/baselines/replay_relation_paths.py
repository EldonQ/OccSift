from __future__ import annotations

import argparse
import csv
import hashlib
import json
from collections import Counter
from pathlib import Path

from occsift.evaluate import (
    _deduplicate_records,
    _locality_similarity,
    _norm_species,
    evaluate_extractions,
    haversine_km,
    load_ground_truth_csv,
)
from occsift.evidence_graph import build_evidence_graph
from occsift.ingest import parse_document
from occsift.provenance import attach_provenance
from occsift.schemas import OccurrenceRecord


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8-sig", newline="") as fh:
        return list(csv.DictReader(fh))


def matched_indices(records: list[OccurrenceRecord], truth: list[OccurrenceRecord], distance_threshold_km: float = 1.0) -> set[int]:
    used: set[int] = set()
    matched: set[int] = set()
    for pred_index, pred in enumerate(records):
        best_index: int | None = None
        best_coord_index: int | None = None
        best_coord_distance = float("inf")
        best_locality_index: int | None = None
        best_locality_similarity = 0.0
        for truth_index, gt in enumerate(truth):
            if truth_index in used or _norm_species(gt.scientific_name) != _norm_species(pred.scientific_name):
                continue
            if (
                pred.decimal_latitude is not None
                and pred.decimal_longitude is not None
                and gt.decimal_latitude is not None
                and gt.decimal_longitude is not None
            ):
                distance = haversine_km(
                    pred.decimal_latitude,
                    pred.decimal_longitude,
                    gt.decimal_latitude,
                    gt.decimal_longitude,
                )
                if distance <= distance_threshold_km and distance < best_coord_distance:
                    best_coord_index = truth_index
                    best_coord_distance = distance
            elif pred.verbatim_locality and gt.verbatim_locality:
                similarity = _locality_similarity(pred.verbatim_locality, gt.verbatim_locality, "normalized")
                if similarity >= 0.65 and similarity > best_locality_similarity:
                    best_locality_index = truth_index
                    best_locality_similarity = similarity
        if best_coord_index is not None:
            best_index = best_coord_index
        elif best_locality_index is not None:
            best_index = best_locality_index
        if best_index is not None:
            used.add(best_index)
            matched.add(pred_index)
    return matched


def main() -> None:
    parser = argparse.ArgumentParser(description="Replay saved development predictions through current relation-path validation.")
    parser.add_argument("--corpus", type=Path, required=True)
    parser.add_argument("--run-dir", type=Path, required=True)
    parser.add_argument("--out-dir", type=Path, required=True)
    parser.add_argument("--papers", required=True)
    args = parser.parse_args()

    corpus = args.corpus.resolve()
    run_dir = args.run_dir.resolve()
    out_dir = args.out_dir.resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    manifest = {row["paper_id"]: row for row in read_csv(corpus / "manifest.csv")}
    paper_ids = [item.strip() for item in args.papers.split(",") if item.strip()]
    rows = []
    for paper_id in paper_ids:
        manifest_row = manifest[paper_id]
        pdf = corpus / "documents" / manifest_row["language"] / manifest_row["taxon_group"] / f"{paper_id}.pdf"
        prediction_path = run_dir / "predictions" / f"{paper_id}_repeat_01.json"
        truth_path = corpus / "ground_truth" / f"{paper_id}.csv"
        records = [OccurrenceRecord.model_validate(item) for item in json.loads(prediction_path.read_text(encoding="utf-8"))]
        before_status = Counter(record.relation_path_status for record in records)
        before_metrics = evaluate_extractions(
            records,
            truth_path,
            distance_threshold_km=1.0,
            deduplicate_predictions=True,
            locality_mode="normalized",
        )
        doc = parse_document(pdf)
        attach_provenance(doc, records)
        graph = build_evidence_graph(doc, records)
        after_status = Counter(record.relation_path_status for record in records)
        after_metrics = evaluate_extractions(
            records,
            truth_path,
            distance_threshold_km=1.0,
            deduplicate_predictions=True,
            locality_mode="normalized",
        )
        deduplicated = _deduplicate_records(records, "normalized")
        truth = load_ground_truth_csv(truth_path)
        matched = matched_indices(deduplicated, truth)
        matched_status = Counter(deduplicated[index].relation_path_status for index in matched)
        heading_ids = {node.node_id for node in graph.nodes if node.node_type == "heading"}
        heading_path_records = sum(
            any(node_id in heading_ids for node_id in record.relation_path_node_ids)
            for record in deduplicated
        )
        unmatched_complete = sum(
            record.relation_path_status in {"complete", "coordinate_complete"}
            for index, record in enumerate(deduplicated)
            if index not in matched
        )
        row = {
            "paper_id": paper_id,
            "source_sha256": sha256(pdf),
            "prediction_sha256": sha256(prediction_path),
            "ground_truth_sha256": sha256(truth_path),
            "records": len(records),
            "before_status": dict(before_status),
            "after_status": dict(after_status),
            "matched_records": len(matched),
            "matched_status": dict(matched_status),
            "heading_path_records": heading_path_records,
            "unmatched_relation_complete": unmatched_complete,
            "precision_before": before_metrics.precision,
            "recall_before": before_metrics.recall,
            "f1_before": before_metrics.f1,
            "precision_after": after_metrics.precision,
            "recall_after": after_metrics.recall,
            "f1_after": after_metrics.f1,
            "graph_nodes": len(graph.nodes),
            "graph_edges": len(graph.edges),
            "contextualizes_edges": sum(edge.edge_type == "contextualizes" for edge in graph.edges),
        }
        rows.append(row)
        (out_dir / "predictions").mkdir(exist_ok=True)
        (out_dir / "graphs").mkdir(exist_ok=True)
        (out_dir / "predictions" / f"{paper_id}.json").write_text(
            json.dumps([record.model_dump(mode="json") for record in records], ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        (out_dir / "graphs" / f"{paper_id}.json").write_text(
            json.dumps(graph.model_dump(mode="json"), ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        print(json.dumps(row, ensure_ascii=False), flush=True)

    fields = list(rows[0].keys()) if rows else []
    with (out_dir / "summary.csv").open("w", encoding="utf-8-sig", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)
    (out_dir / "summary.json").write_text(json.dumps(rows, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    receipt = {
        "tool_sha256": sha256(Path(__file__)),
        "corpus": str(corpus),
        "source_run": str(run_dir),
        "papers": paper_ids,
        "files": [
            {"path": path.relative_to(out_dir).as_posix(), "sha256": sha256(path)}
            for path in sorted(out_dir.rglob("*"))
            if path.is_file() and path.name != "run_receipt.json"
        ],
    }
    (out_dir / "run_receipt.json").write_text(json.dumps(receipt, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
