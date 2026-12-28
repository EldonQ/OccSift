from __future__ import annotations

import zipfile
from pathlib import Path

from occsift.agents.point_agent import run_point_agent
from occsift.parsers.document import parse_document
from occsift.parsers.docx import docx_text


def _write_docx(path: Path) -> None:
    document = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">
  <w:body>
    <w:p><w:r><w:t>Supplement table</w:t></w:r></w:p>
    <w:tbl>
      <w:tr><w:tc><w:r><w:t>Species</w:t></w:r></w:tc><w:tc><w:r><w:t>Voucher</w:t></w:r></w:tc><w:tc><w:r><w:t>Locality</w:t></w:r></w:tc><w:tc><w:r><w:t>Latitude / Longitude</w:t></w:r></w:tc></w:tr>
      <w:tr><w:tc><w:r><w:t>Trochus parvus</w:t></w:r></w:tc><w:tc><w:r><w:t>V1</w:t></w:r></w:tc><w:tc><w:r><w:t>Zhuquan, Hainan, China</w:t></w:r></w:tc><w:tc><w:r><w:t>114.59∘E, 9.98∘N</w:t></w:r></w:tc></w:tr>
    </w:tbl>
  </w:body>
</w:document>"""
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("word/document.xml", document)


def test_docx_text_preserves_table_rows(tmp_path: Path) -> None:
    path = tmp_path / "supplement.docx"
    _write_docx(path)
    text = docx_text(path)
    assert "Supplement table" in text
    assert "Trochus parvus" in text
    assert "114.59∘E, 9.98∘N" in text


def test_parse_document_docx_and_point_agent_scan(tmp_path: Path) -> None:
    path = tmp_path / "supplement.docx"
    _write_docx(path)
    doc = parse_document(path)
    tables = [b for b in doc.blocks if b.block_type == "table"]
    assert len(tables) == 1
    assert tables[0].rows[1].cells[0].text == "Trochus parvus"

    records, report = run_point_agent(doc, None)
    assert records == []
    assert len(report["points"]) == 1
    assert report["points"][0]["lat"] == 9.98
    assert report["points"][0]["lon"] == 114.59
