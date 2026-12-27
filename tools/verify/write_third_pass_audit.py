"""Append independent 3rd-pass AI source-audit columns (ai_3rd_pass_audit, ai_3rd_pass_comment)
to spot-check Excel packets WITHOUT touching human_signoff/human_comment columns."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import openpyxl
from openpyxl.styles import Alignment, Font, PatternFill

AUDIT_COL = "ai_3rd_pass_audit"
COMMENT_COL = "ai_3rd_pass_comment"


def _apply_sheet(wb: openpyxl.Workbook, title: str, entries: list[dict]) -> int:
    ws = wb[title]
    headers = [str(ws.cell(1, c).value or "").strip() for c in range(1, ws.max_column + 1)]
    if AUDIT_COL in headers:
        audit_c = headers.index(AUDIT_COL) + 1
    else:
        audit_c = len(headers) + 1
        cell = ws.cell(1, audit_c, AUDIT_COL)
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill(start_color="2E75B6", end_color="2E75B6", fill_type="solid")
        cell.alignment = Alignment(vertical="center", wrap_text=True)
    if COMMENT_COL in headers:
        comment_c = headers.index(COMMENT_COL) + 1
    else:
        comment_c = (len(headers) + 2) if AUDIT_COL not in headers else (len(headers) + 1)
        cell = ws.cell(1, comment_c, COMMENT_COL)
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill(start_color="2E75B6", end_color="2E75B6", fill_type="solid")
        cell.alignment = Alignment(vertical="center", wrap_text=True)

    by_row = {int(e["row_idx"]): e for e in entries}
    written = 0
    for r in range(2, ws.max_row + 1):
        if r in by_row:
            item = by_row[r]
            ws.cell(r, audit_c, str(item["decision"]).strip().lower()).alignment = Alignment(vertical="top")
            ws.cell(r, comment_c, str(item.get("comment") or "").strip()).alignment = Alignment(vertical="top", wrap_text=True)
            written += 1
    return written


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("xlsx", type=Path)
    parser.add_argument("audit_json", type=Path)
    args = parser.parse_args()

    data = json.loads(args.audit_json.read_text(encoding="utf-8"))
    wb = openpyxl.load_workbook(args.xlsx)
    n_inc = _apply_sheet(wb, "Included_Records_Review", data["included"])
    n_exc = _apply_sheet(wb, "Excluded_Coordinates_Audit", data["excluded"])
    wb.save(args.xlsx)
    print(f"Updated {args.xlsx.name}: included={n_inc}, excluded={n_exc} (human_signoff left blank)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
