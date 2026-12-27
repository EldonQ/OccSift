from __future__ import annotations

import argparse
import json
from collections import Counter
from pathlib import Path

from openpyxl import load_workbook


FIELDS = ["annotator_record_status", "annotator_relation_label", "annotator_occurrence_role"]


def read_sheet(path: Path, sheet: str) -> dict[str, dict[str, str]]:
    workbook = load_workbook(path, read_only=True, data_only=True)
    worksheet = workbook[sheet]
    rows = worksheet.iter_rows(values_only=True)
    headers = [str(value) if value is not None else "" for value in next(rows)]
    output = {}
    for values in rows:
        row = {header: "" if value is None else str(value) for header, value in zip(headers, values)}
        if row.get("packet_id"):
            output[row["packet_id"]] = row
    workbook.close()
    return output


def agreement(left: list[str], right: list[str]) -> dict[str, object]:
    assert len(left) == len(right)
    pairs = list(zip(left, right))
    observed = sum(a == b for a, b in pairs) / len(pairs)
    left_counts = Counter(left)
    right_counts = Counter(right)
    expected = sum((left_counts[label] / len(left)) * (right_counts[label] / len(left)) for label in set(left) | set(right))
    kappa = (observed - expected) / (1 - expected) if expected < 1 else 1.0 if observed == 1 else 0.0
    return {
        "n": len(pairs),
        "observed_agreement": round(observed, 4),
        "expected_agreement": round(expected, 4),
        "cohens_kappa": round(kappa, 4),
        "left_counts": dict(left_counts),
        "right_counts": dict(right_counts),
        "confusion": {f"{a} -> {b}": count for (a, b), count in sorted(Counter(pairs).items())},
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Compute agreement between two blinded annotation sheets.")
    parser.add_argument("--workbook", type=Path, required=True)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    workbook = args.workbook.resolve()
    left = read_sheet(workbook, "Annotator_1")
    right = read_sheet(workbook, "Annotator_2")
    common = sorted(set(left) & set(right))
    missing_left = sorted(set(right) - set(left))
    missing_right = sorted(set(left) - set(right))
    fields = {}
    for field in FIELDS:
        if field not in next(iter(left.values()), {}) and field not in next(iter(right.values()), {}):
            continue
        pairs = [(left[key].get(field, ""), right[key].get(field, "")) for key in common]
        pairs = [(a, b) for a, b in pairs if a and b]
        fields[field] = agreement([a for a, _ in pairs], [b for _, b in pairs]) if pairs else {"n": 0}
    payload = {
        "workbook": workbook.name,
        "packet_ids": len(common),
        "missing_from_annotator_1": missing_left,
        "missing_from_annotator_2": missing_right,
        "fields": fields,
    }
    output = args.output.resolve() if args.output else workbook.with_name("agreement.json")
    output.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(payload, ensure_ascii=False))


if __name__ == "__main__":
    main()
