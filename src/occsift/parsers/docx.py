from __future__ import annotations

import zipfile
import xml.etree.ElementTree as ET
from pathlib import Path


def _local_name(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def _text(element: ET.Element) -> str:
    parts = [node.text or "" for node in element.iter() if _local_name(node.tag) == "t"]
    return " ".join("".join(parts).split())


def _tables(root: ET.Element) -> list[list[list[str]]]:
    tables: list[list[list[str]]] = []
    for table in (node for node in root.iter() if _local_name(node.tag) == "tbl"):
        rows: list[list[str]] = []
        for tr in (node for node in table.iter() if _local_name(node.tag) == "tr"):
            cells = [_text(cell) for cell in list(tr) if _local_name(cell.tag) == "tc"]
            if cells:
                rows.append(cells)
        if rows:
            tables.append(rows)
    return tables


def docx_tables(path: str | Path) -> list[list[list[str]]]:
    file_path = Path(path)
    with zipfile.ZipFile(file_path) as archive:
        root = ET.fromstring(archive.read("word/document.xml"))
    return _tables(root)


def docx_text(path: str | Path) -> str:
    file_path = Path(path)
    with zipfile.ZipFile(file_path) as archive:
        root = ET.fromstring(archive.read("word/document.xml"))
    body = next((node for node in root.iter() if _local_name(node.tag) == "body"), root)
    blocks: list[str] = []
    for child in list(body):
        name = _local_name(child.tag)
        if name == "p":
            text = _text(child)
            if text:
                blocks.append(text)
        elif name == "tbl":
            for row in (node for node in child.iter() if _local_name(node.tag) == "tr"):
                cells = [_text(cell) for cell in list(row) if _local_name(cell.tag) == "tc"]
                if cells:
                    blocks.append("| " + " | ".join(cells) + " |")
    return "\n\n".join(blocks)
