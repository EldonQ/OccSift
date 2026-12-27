from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
import shutil
import zipfile
from datetime import datetime
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill
from openpyxl.worksheet.datavalidation import DataValidation


BLINDED_FIELDS = [
    "packet_id",
    "paper_id",
    "source_file",
    "source_page",
    "scientific_name",
    "verbatim_locality",
    "decimal_latitude",
    "decimal_longitude",
    "annotator_record_status",
    "annotator_relation_label",
    "annotator_occurrence_role",
    "annotator_notes",
]
KEY_FIELDS = ["packet_id", "ground_truth_row", "annotation_status", "source_table", "audit_notes"]
STATUS_VALUES = "pass,correct,uncertain,reject"
RELATION_VALUES = "jointly_supported,partially_supported,unsupported,ambiguous"
ROLE_VALUES = "target_occurrence,comparative_material,distribution,background,host_association,associated_taxon,bibliography,ambiguous"


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read_csv(path: Path, strict: bool = True) -> list[dict[str, str]]:
    with path.open(encoding="utf-8-sig", newline="") as fh:
        reader = csv.DictReader(fh)
        rows = list(reader)
    if strict:
        for row_number, row in enumerate(rows, start=2):
            if None in row or any(value is None for value in row.values()):
                raise RuntimeError(f"Malformed CSV row at {path}:{row_number}")
    return rows


def write_csv(path: Path, fields: list[str], rows: list[dict[str, str]]) -> None:
    with path.open("w", encoding="utf-8-sig", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def value(row: dict[str, str], *names: str) -> str:
    for name in names:
        if row.get(name):
            return row[name]
    return ""


def core_fields(row: dict[str, str]) -> tuple[str, ...]:
    return (
        value(row, "scientificName", "scientific_name"),
        value(row, "verbatimLocality", "verbatim_locality"),
        value(row, "decimalLatitude", "decimal_latitude"),
        value(row, "decimalLongitude", "decimal_longitude"),
        row.get("page", ""),
    )


def build_rows(corpus: Path, prefix: str, ground_truth_override: Path | None = None) -> tuple[list[dict[str, str]], list[dict[str, str]]]:
    freeze = json.loads((corpus / "freeze.json").read_text(encoding="utf-8"))
    for item in freeze["files"]:
        path = corpus / item["path"]
        if not path.is_file() or sha256(path) != item["sha256"]:
            raise RuntimeError(f"Freeze hash mismatch: {path}")
    if ground_truth_override is not None and len(freeze["papers"]) != 1:
        raise RuntimeError("A ground-truth override is supported only for single-paper datasets")
    override_rows = read_csv(ground_truth_override) if ground_truth_override is not None else None
    blinded: list[dict[str, str]] = []
    key: list[dict[str, str]] = []
    sequence = 0
    for paper in freeze["papers"]:
        paper_id = paper["paper_id"]
        truth_path = corpus / paper["ground_truth"]
        if sha256(truth_path) != paper["ground_truth_sha256"]:
            raise RuntimeError(f"Ground-truth hash mismatch: {truth_path}")
        source_path = corpus / paper.get("source", paper["pdf"])
        if sha256(source_path) != paper.get("source_sha256", paper["pdf_sha256"]):
            raise RuntimeError(f"Source hash mismatch: {source_path}")
        frozen_rows = read_csv(truth_path, strict=override_rows is None)
        rows = override_rows if override_rows is not None else frozen_rows
        if len(rows) != paper["records"]:
            raise RuntimeError(f"Ground-truth record count mismatch: {truth_path}")
        if override_rows is not None and [core_fields(row) for row in rows] != [core_fields(row) for row in frozen_rows]:
            raise RuntimeError("Ground-truth override changes core label fields")
        for row_number, row in enumerate(rows, start=1):
            sequence += 1
            packet_id = f"{prefix}-{sequence:03d}"
            blinded.append(
                {
                    "packet_id": packet_id,
                    "paper_id": paper_id,
                    "source_file": paper.get("source", paper["pdf"]),
                    "source_page": row.get("page", ""),
                    "scientific_name": value(row, "scientificName", "scientific_name"),
                    "verbatim_locality": value(row, "verbatimLocality", "verbatim_locality"),
                    "decimal_latitude": value(row, "decimalLatitude", "decimal_latitude"),
                    "decimal_longitude": value(row, "decimalLongitude", "decimal_longitude"),
                    "annotator_record_status": "",
                    "annotator_relation_label": "",
                    "annotator_occurrence_role": "",
                    "annotator_notes": "",
                }
            )
            key.append(
                {
                    "packet_id": packet_id,
                    "ground_truth_row": str(row_number),
                    "annotation_status": row.get("annotation_status", ""),
                    "source_table": row.get("source_table", ""),
                    "audit_notes": row.get("notes", ""),
                }
            )
    return blinded, key


def build_workbook(path: Path, rows: list[dict[str, str]]) -> None:
    workbook = Workbook()
    workbook.properties.created = datetime(1980, 1, 1)
    workbook.properties.modified = datetime(1980, 1, 1)
    instructions = workbook.active
    instructions.title = "Instructions"
    instructions.append(["Field", "Allowed values or instruction"])
    instructions.append(["annotator_record_status", STATUS_VALUES])
    instructions.append(["annotator_relation_label", RELATION_VALUES])
    instructions.append(["annotator_occurrence_role", ROLE_VALUES])
    instructions.append(["annotator_notes", "Record source evidence, ambiguity, and proposed corrections. Do not inspect the separate key until both annotators lock their sheets."])
    instructions.column_dimensions["A"].width = 30
    instructions.column_dimensions["B"].width = 110
    for cell in instructions[1]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor="1F4E78")
    for sheet_name in ["Annotator_1", "Annotator_2"]:
        sheet = workbook.create_sheet(sheet_name)
        sheet.append(BLINDED_FIELDS)
        for row in rows:
            sheet.append([row[field] for field in BLINDED_FIELDS])
        sheet.freeze_panes = "A2"
        sheet.auto_filter.ref = sheet.dimensions
        for cell in sheet[1]:
            cell.font = Font(bold=True, color="FFFFFF")
            cell.fill = PatternFill("solid", fgColor="1F4E78")
        for column, width in {"A": 14, "B": 34, "C": 55, "D": 12, "E": 32, "F": 70, "G": 18, "H": 18, "I": 24, "J": 28, "K": 28, "L": 60}.items():
            sheet.column_dimensions[column].width = width
        for column, formula in [("I", STATUS_VALUES), ("J", RELATION_VALUES), ("K", ROLE_VALUES)]:
            validation = DataValidation(type="list", formula1=f'"{formula}"', allow_blank=True, showErrorMessage=True, errorStyle="stop", errorTitle="Invalid annotation", error="Choose a value from the dropdown list.")
            sheet.add_data_validation(validation)
            validation.add(f"{column}2:{column}{len(rows) + 1}")
    workbook.save(path)
    temporary = path.with_suffix(".normalized.xlsx")
    with zipfile.ZipFile(path) as source, zipfile.ZipFile(temporary, "w", zipfile.ZIP_DEFLATED) as target:
        for info in source.infolist():
            info.date_time = (1980, 1, 1, 0, 0, 0)
            data = source.read(info.filename)
            if info.filename == "docProps/core.xml":
                text = data.decode("utf-8")
                text = re.sub(r"(<dcterms:modified[^>]*>)[^<]+(</dcterms:modified>)", r"\g<1>1980-01-01T00:00:00Z\g<2>", text)
                data = text.encode("utf-8")
            target.writestr(info, data)
    temporary.replace(path)


def main() -> None:
    parser = argparse.ArgumentParser(description="Build a blinded two-annotator packet from a frozen benchmark dataset.")
    parser.add_argument("--corpus", type=Path, required=True)
    parser.add_argument("--out-dir", type=Path, required=True)
    parser.add_argument("--prefix", required=True)
    parser.add_argument("--ground-truth-csv", type=Path, help="Optional corrected CSV for a single-paper dataset; core label fields must remain identical to the frozen truth.")
    args = parser.parse_args()
    corpus = args.corpus.resolve()
    out_dir = args.out_dir.resolve()
    if out_dir.exists():
        raise SystemExit(f"Refusing to overwrite existing annotation directory: {out_dir}")
    out_dir.mkdir(parents=True)
    override = args.ground_truth_csv.resolve() if args.ground_truth_csv else None
    blinded, key = build_rows(corpus, args.prefix, override)
    if not blinded:
        raise SystemExit("No ground-truth rows found")
    if override is not None:
        shutil.copy2(override, out_dir / override.name)
    blinded_path = out_dir / "annotation_packet_blinded.csv"
    key_path = out_dir / "annotation_key.csv"
    workbook_path = out_dir / "annotation_packet.xlsx"
    write_csv(blinded_path, BLINDED_FIELDS, blinded)
    write_csv(key_path, KEY_FIELDS, key)
    build_workbook(workbook_path, blinded)
    guidelines = out_dir / "annotation_guidelines.md"
    guidelines.write_text(
        "# Blinded occurrence annotation guidelines\n\n"
        "Annotate each row independently from the source PDF. Do not open the separate `annotation_key.csv` until both annotators have locked their sheets.\n\n"
        "- `annotator_record_status`: `pass` if the row is supported as written; `correct` if a source-supported correction is needed; `uncertain` if the source is ambiguous; `reject` if the row is unsupported or duplicated.\n"
        "- `annotator_relation_label`: `jointly_supported` only when the source jointly supports the taxon, locality, and coordinate for the same event; use `partially_supported`, `unsupported`, or `ambiguous` otherwise.\n"
        "- `annotator_occurrence_role`: classify the evidence as `target_occurrence`, `comparative_material`, `distribution`, `background`, `host_association`, `associated_taxon`, `bibliography`, or `ambiguous`.\n"
        "- `annotator_notes`: cite the PDF page and exact source wording for every correction, uncertainty, or rejection. Preserve source spelling and flag contradictions rather than silently resolving them.\n\n"
        "After both sheets are locked, run `python tools/corpus/compute_annotation_agreement.py --workbook annotation_packet.xlsx`. Adjudication must be recorded separately and must not overwrite either annotator's original labels.\n",
        encoding="utf-8",
    )
    receipt = {
        "dataset": json.loads((corpus / "freeze.json").read_text(encoding="utf-8"))["dataset"],
        "freeze_sha256": sha256(corpus / "freeze.json"),
        "prefix": args.prefix,
        "records": len(blinded),
        "blinded_sha256": sha256(blinded_path),
        "key_sha256": sha256(key_path),
        "workbook_sha256": sha256(workbook_path),
        "guidelines_sha256": sha256(guidelines),
        "ground_truth_override": override.name if override else None,
        "ground_truth_override_sha256": sha256(override) if override else None,
        "core_label_fields_unchanged": True if override else None,
        "key_embedded_in_workbook": False,
        "independent_human_annotation": False,
    }
    (out_dir / "packet_receipt.json").write_text(json.dumps(receipt, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"records": len(blinded), "out_dir": str(out_dir)}))


if __name__ == "__main__":
    main()
