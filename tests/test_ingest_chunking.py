"""Tests for PDF/TXT/MD ingestion and section-aware chunking."""

from __future__ import annotations

import xml.etree.ElementTree as ET
from pathlib import Path
from types import SimpleNamespace

import pymupdf

from occsift.pipeline.chunking import chunk_document
from occsift.config import ChunkingConfig
from occsift.parsers.document import _link_table_captions, _recover_text_tables, heading_level, parse_document, parse_raw_text
from occsift.schemas import DocumentBlock, ParsedDocument, PageContent
from occsift.llm.prompts import build_user_prompt
from occsift.parsers.table_xml import expanded_rows


def test_figure_panel_labels_are_not_headings() -> None:
    assert heading_level("A B C") is None
    assert heading_level("A") is None
    assert heading_level("ABSTRACT") == 2


def test_pdf_text_table_recovery_requires_aligned_data_rows() -> None:
    words = [
        (50, 100, 90, 112, "1.", 0, 0, 0),
        (95, 100, 180, 112, "Species", 0, 0, 1),
        (185, 100, 240, 112, "one", 0, 0, 2),
        (260, 100, 270, 112, "+", 0, 0, 3),
        (310, 100, 330, 112, "LC", 0, 0, 4),
        (50, 130, 90, 142, "2.", 0, 1, 0),
        (95, 130, 180, 142, "Species", 0, 1, 1),
        (185, 130, 240, 142, "two", 0, 1, 2),
        (260, 130, 280, 142, "++", 0, 1, 3),
        (310, 130, 330, 142, "NT", 0, 1, 4),
        (50, 170, 320, 182, "This is ordinary prose without a table layout.", 0, 2, 0),
    ]
    page = SimpleNamespace(get_text=lambda kind: words)
    recovered = _recover_text_tables(page, "table_doc", 1, 1)
    assert len(recovered) == 2
    assert all(len(block.rows) == 1 and len(block.rows[0].cells) == 3 for block in recovered)
    assert recovered[0].rows[0].cells[0].text.startswith("1. Species one")
    assert _recover_text_tables(page, "table_doc", 1, 1, [(0, 0, 400, 200)]) == []


def test_table_captions_follow_vertical_source_order() -> None:
    caption1 = DocumentBlock(block_id="caption1", page_start=1, page_end=1, block_type="caption", text="Table 1. Site A.", bbox=(0, 10, 100, 20))
    table1 = DocumentBlock(block_id="table1", page_start=1, page_end=1, block_type="table", text="row 1", bbox=(0, 30, 100, 40))
    caption2 = DocumentBlock(block_id="caption2", page_start=1, page_end=1, block_type="caption", text="Table 2. Site B.", bbox=(0, 50, 100, 60))
    table2 = DocumentBlock(block_id="table2", page_start=1, page_end=1, block_type="table", text="row 2", bbox=(0, 70, 100, 80))
    doc = ParsedDocument(doc_id="doc", source_path="<inline>", title="Tables", pages=[PageContent(page_number=1, text="")], blocks=[caption1, table1, caption2, table2])
    _link_table_captions(doc)
    assert table1.caption_block_id == "caption1"
    assert table2.caption_block_id == "caption2"


def test_expanded_rows_handles_more_than_twenty_columns() -> None:
    cells = "".join(f"<td>{index}</td>" for index in range(22))
    table = ET.fromstring(f"<table-wrap><table><tr><td rowspan='2'>span</td>{cells}</tr><tr>{cells}</tr></table></table-wrap>")
    rows = expanded_rows(table)
    assert len(rows) == 2
    assert len(rows[0]) == len(rows[1]) == 23
    assert rows[1][0] == "span"


def test_parse_document_accepts_stable_doc_id(tmp_path: Path) -> None:
    path = tmp_path / "stable.txt"
    path.write_text("Ginkgo biloba was recorded at Site A.", encoding="utf-8")
    doc = parse_document(path, doc_id="stable_paper")
    assert doc.doc_id == "stable_paper"
    assert all(block.block_id.startswith("stable_paper_") for block in doc.blocks)


def test_parse_jats_accepts_stable_doc_id(tmp_path: Path) -> None:
    path = tmp_path / "stable.xml"
    path.write_text(
        '<article xmlns="http://www.ncbi.nlm.nih.gov/JATS1"><front><article-meta>'
        '<article-title>Stable JATS</article-title></article-meta></front><body>'
        '<p>Ginkgo biloba was recorded at Site A.</p><table-wrap><label>Table 1</label><caption>Species list</caption><table>'
        '<thead><tr><th>Species</th><th>Locality</th></tr></thead>'
        '<tbody><tr><td>Ginkgo biloba</td><td>Site A</td></tr></tbody>'
        '</table></table-wrap></body></article>',
        encoding="utf-8",
    )
    doc = parse_document(path, doc_id="stable_jats")
    assert doc.doc_id == "stable_jats"
    assert all(block.block_id.startswith("stable_jats_") for block in doc.blocks)
    table = next(block for block in doc.blocks if block.block_type == "table")
    assert table.table_id == "stable_jats_jats_t1"
    assert table.rows[0].cells[0].cell_id.startswith("stable_jats_jats_t1_")
    assert sum(block.block_type == "table" for block in doc.blocks) == 1
    assert sum("Species | Locality" in block.text for block in doc.blocks) == 1
    caption = next(block for block in doc.blocks if block.block_type == "caption")
    assert caption.text == "Table 1 Species list"
    assert table.caption_block_id == caption.block_id
    assert not any(block.block_type == "heading" and block.text.startswith("###") for block in doc.blocks)


def test_parse_jats_preserves_treatment_blocks_and_heading_ancestry(tmp_path: Path) -> None:
    path = tmp_path / "treatment.xml"
    path.write_text(
        '<article xmlns:tp="urn:tp"><body><sec><title>Results</title><sec><title>Taxonomy</title>'
        '<tp:taxon-treatment><tp:nomenclature><tp:taxon-name><tp:taxon-name-part taxon-name-part-type="genus">Ginkgo</tp:taxon-name-part><tp:taxon-name-part taxon-name-part-type="species">biloba</tp:taxon-name-part></tp:taxon-name></tp:nomenclature>'
        '<tp:treatment-sec><title>Type material</title>'
        '<p>Holotype. China • Site A, 30°00\'00"N, 120°00\'00"E.</p>'
        '</tp:treatment-sec></tp:taxon-treatment></sec></sec></body></article>',
        encoding="utf-8",
    )
    doc = parse_document(path, doc_id="treatment_doc")
    occurrence = next(block for block in doc.blocks if "Holotype." in block.text)
    headings = [block for block in doc.blocks if block.block_type == "heading"]
    assert any("Ginkgo biloba" in block.text for block in headings)
    assert any("Type material" in block.text and block.heading_level >= 5 for block in headings)
    assert any("Ginkgo biloba" in next(block.text for block in doc.blocks if block.block_id == context_id) for context_id in occurrence.context_block_ids)


def test_parse_txt_and_chunk_headers(tmp_path: Path) -> None:
    sample = (
        "# Biodiversity Survey\n\n"
        "## 1. Taxonomic Records\n\n"
        "Panthera pardus was recorded at Mount Tianmu (30.325, 119.445).\n\n"
        "## 2. Plant Records\n\n"
        "Ginkgo biloba was recorded at Xitianmu Mountain.\n"
    )
    txt_file = tmp_path / "survey.md"
    txt_file.write_text(sample, encoding="utf-8")

    doc = parse_document(txt_file)
    assert doc.title == "Biodiversity Survey"
    assert len(doc.pages) == 1

    chunks = chunk_document(doc, ChunkingConfig(strategy="chunked", max_chars=300, overlap_chars=50))
    assert len(chunks) >= 1
    assert any("Taxonomic Records" in c.section_header or "Plant Records" in c.section_header for c in chunks)


def test_parse_real_pdf_and_page_spans(tmp_path: Path) -> None:
    pdf_path = tmp_path / "test_species.pdf"
    with pymupdf.open() as pdf:
        p1 = pdf.new_page()
        p1.insert_text((72, 72), "1. Study Area\n\nPanthera pardus observed at 30.325N, 119.445E.")
        p2 = pdf.new_page()
        p2.insert_text((72, 72), "2. Additional Notes\n\nGinkgo biloba sampled at 30.336N, 119.427E.")
        pdf.set_metadata({"title": "Montane Survey PDF"})
        pdf.save(pdf_path)

    doc = parse_document(pdf_path)
    assert doc.title == "Montane Survey PDF"
    assert len(doc.pages) == 2
    assert "Panthera pardus" in doc.pages[0].text
    assert "Ginkgo biloba" in doc.pages[1].text

    chunks = chunk_document(doc, ChunkingConfig(max_chars=500, overlap_chars=0))
    assert chunks[0].page_start == 1
    assert chunks[-1].page_end == 2


def test_parse_raw_text() -> None:
    doc = parse_raw_text("First Heading\n\nSome species occurrence text.")
    assert doc.title == "First Heading"
    assert len(doc.pages) == 1


def test_oversized_block_is_not_reused_as_overlap() -> None:
    doc = parse_raw_text("A" * 600 + "\n\n" + "B" * 400 + "\n\n" + "C" * 400)
    chunks = chunk_document(doc, ChunkingConfig(strategy="chunked", max_chars=500, overlap_chars=50))
    assert len(chunks) == 3
    assert chunks[0].text.startswith("A")
    assert chunks[1].text.startswith("B")
    assert chunks[2].text.startswith("C")


def test_chunking_inherits_document_and_species_context() -> None:
    doc = parse_raw_text(
        "# Survey\n\n"
        "## Study Area\n\n"
        "Site A is located at 30.000N, 120.000E.\n\n"
        "## Results\n\n"
        "Ginkgo biloba\n\n"
        "Ginkgo biloba was recorded at Site A during the survey.\n\n"
        "Additional occurrence notes for the same site."
    )
    chunks = chunk_document(doc, ChunkingConfig(strategy="chunked", max_chars=300, overlap_chars=0))
    assert chunks
    assert any("Site A is located" in chunk.context_header for chunk in chunks)
    assert any("Species Context: Ginkgo biloba" in chunk.context_header for chunk in chunks)
    assert "Context Header:" in build_user_prompt(chunks[0])

    without_context = chunk_document(
        doc,
        ChunkingConfig(strategy="chunked", max_chars=300, overlap_chars=0, inherit_context=False),
    )
    assert all(not chunk.context_header for chunk in without_context)


def test_species_heading_is_context_not_prompt_only() -> None:
    doc = parse_raw_text(
        "## Results\n\n"
        "Ginkgo biloba\n\n"
        "Collected at Site A (30.0N, 120.0E)."
    )
    heading = next(block for block in doc.blocks if block.block_type == "heading" and "Ginkgo biloba" in block.text)
    body = next(block for block in doc.blocks if block.block_type == "text")
    assert heading.block_id in body.context_block_ids
    chunk = chunk_document(doc, ChunkingConfig(strategy="chunked", max_chars=300, overlap_chars=0))[0]
    assert heading.block_id in chunk.context_block_ids
    assert "Ginkgo biloba" not in chunk.text
    assert "Species Context: Ginkgo biloba" in chunk.context_header


def test_species_heading_accepts_authorship_and_url() -> None:
    doc = parse_raw_text(
        "Megamelus delticus Remes Lenicov & Mariani, sp. nov.\n"
        "https://example.org/zoobank\n\n"
        "Type material. Argentina, 34.1818S, 58.8706W."
    )
    heading = next(block for block in doc.blocks if block.block_type == "heading")
    body = next(block for block in doc.blocks if block.block_type == "text")
    assert heading.block_id in body.context_block_ids


def test_coordinate_line_does_not_clear_species_heading() -> None:
    doc = parse_raw_text(
        "Ginkgo biloba\n\n"
        "30.0N, 120.0E\n\n"
        "Collected at Site A."
    )
    heading = next(block for block in doc.blocks if block.block_type == "heading")
    body = next(block for block in doc.blocks if block.block_type == "text" and "Site A" in block.text)
    assert heading.block_id in body.context_block_ids


def test_structured_table_keeps_source_section_context(tmp_path: Path) -> None:
    sample = """<?xml version="1.0" encoding="UTF-8"?>
    <article xmlns="http://www.ncbi.nlm.nih.gov/JATS1">
      <front><article-meta><title-group><article-title>JATS Survey</article-title></title-group></article-meta></front>
      <body>
        <sec><title>Results</title>
          <table-wrap><label>Table 1</label><caption>Species records</caption>
            <table><tr><th>Species</th><th>Locality</th></tr><tr><td>Panthera pardus</td><td>Gutianshan</td></tr></table>
          </table-wrap>
        </sec>
        <sec><title>Ginkgo biloba</title><p>Later treatment.</p></sec>
      </body>
    </article>
    """
    xml_file = tmp_path / "survey.jats.xml"
    xml_file.write_text(sample, encoding="utf-8")
    doc = parse_document(xml_file)
    table = next(block for block in doc.blocks if block.block_type == "table")
    later_heading = next(block for block in doc.blocks if block.block_type == "heading" and "Ginkgo biloba" in block.text)
    assert later_heading.block_id not in table.context_block_ids
    assert any("Results" in block.text for block in doc.blocks if block.block_id in table.context_block_ids)


def test_parse_jats_preserves_sections_and_tables(tmp_path: Path) -> None:
    sample = """<?xml version="1.0" encoding="UTF-8"?>
    <article xmlns="http://www.ncbi.nlm.nih.gov/JATS1">
      <front><article-meta><title-group><article-title>JATS Survey</article-title></title-group></article-meta></front>
      <body>
        <sec><title>Results</title>
          <p>Ginkgo biloba was recorded at Mount Tianmu.</p>
          <table-wrap><label>Table 1</label><caption>Species records</caption>
            <table><tr><th>Species</th><th>Locality</th></tr><tr><td>Panthera pardus</td><td>Gutianshan</td></tr></table>
          </table-wrap>
        </sec>
      </body>
    </article>
    """
    xml_file = tmp_path / "survey.jats.xml"
    xml_file.write_text(sample, encoding="utf-8")
    doc = parse_document(xml_file)
    assert doc.title == "JATS Survey"
    assert "## Results" in doc.pages[0].text
    assert "| Panthera pardus | Gutianshan |" in doc.pages[0].text
    chunks = chunk_document(doc, ChunkingConfig(strategy="chunked", max_chars=300, overlap_chars=0))
    assert any("Panthera pardus" in chunk.text for chunk in chunks)
