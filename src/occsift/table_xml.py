"""Shared JATS table-row expansion with rowspan/colspan support."""

from __future__ import annotations

import xml.etree.ElementTree as ET


def _local_name(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def _text(element: ET.Element) -> str:
    def walk(node: ET.Element) -> str:
        if len(node) == 0:
            return node.text or ""
        parts = [node.text or ""]
        for child in node:
            parts.extend([walk(child), child.tail or ""])
        return " ".join(part for part in parts if part)

    return " ".join(walk(element).split())


def expanded_rows(table_wrap: ET.Element) -> list[list[str]]:
    spans: dict[tuple[int, int], str] = {}
    rows: list[list[str]] = []
    for tr in (element for element in table_wrap.iter() if _local_name(element.tag) == "tr"):
        width = max((column for remaining, column in spans if remaining > 0), default=-1) + 1
        row: list[str | None] = [None] * max(width, 20)
        for (remaining, column), text in spans.items():
            if remaining > 0:
                row[column] = text
        column = 0
        next_spans = {(remaining - 1, column): text for (remaining, column), text in spans.items() if remaining > 1}
        for cell in list(tr):
            if _local_name(cell.tag) not in {"th", "td"}:
                continue
            while column < len(row) and row[column] is not None:
                column += 1
            text = _text(cell)
            rowspan = int(cell.get("rowspan", "1"))
            colspan = int(cell.get("colspan", "1"))
            if column + colspan > len(row):
                row.extend([None] * (column + colspan - len(row)))
            for offset in range(colspan):
                row[column + offset] = text
                if rowspan > 1:
                    next_spans[(rowspan - 1, column + offset)] = text
            column += colspan
        while row and row[-1] is None:
            row.pop()
        rows.append([cell if cell is not None else "" for cell in row])
        spans = {key: value for key, value in next_spans.items() if key[0] > 0}
    return rows
