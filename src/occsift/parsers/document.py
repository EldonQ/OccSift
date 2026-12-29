"""Document ingestion for PDF (PyMuPDF or MinerU API v4), TXT, and Markdown files."""

from __future__ import annotations

import hashlib
import re
import xml.etree.ElementTree as ET
from collections.abc import Callable
from pathlib import Path
from typing import Optional

import pymupdf

from occsift.config import MinerUConfig
from occsift.parsers.docx import docx_tables, docx_text
from occsift.geo.coords import parse_coordinate_pair
from occsift.parsers.mineru import MinerUClient
from occsift.parsers.tabular import TABULAR_SUFFIXES
from occsift.schemas import DocumentBlock, PageContent, ParsedDocument, TableCell, TableRow
from occsift.parsers.table_ids import cell_id, column_id, pdf_table_ids, row_id
from occsift.parsers.table_xml import expanded_rows

SUPPORTED_SUFFIXES = {".pdf", ".txt", ".md", ".markdown", ".docx", ".xml", ".jats"} | TABULAR_SUFFIXES


def discover_input_files(inputs: list[str | Path]) -> list[Path]:
    """Expand directories recursively for supported suffixes and deduplicate file paths."""
    found: list[Path] = []
    seen: set[Path] = set()

    for item in inputs:
        path = Path(item)
        if path.is_dir():
            candidates = sorted(
                p for p in path.rglob("*") if p.is_file() and p.suffix.lower() in SUPPORTED_SUFFIXES
            )
            for cand in candidates:
                resolved = cand.resolve()
                if resolved not in seen:
                    seen.add(resolved)
                    found.append(cand)
        else:
            resolved = path.resolve()
            if resolved not in seen:
                seen.add(resolved)
                found.append(path)
    return found

_NON_TAXA_GENERA = {
    "Study", "Sampling", "Materials", "Material", "Methods", "Results", "Discussion",
    "Introduction", "Abstract", "Table", "Figure", "Species", "Distribution", "Type",
    "Collected", "Recorded", "Found", "Observed", "Sampled", "Located",
    "The", "An", "In", "On", "At", "By", "To", "Of", "For", "From", "With", "Without",
    "During", "However", "Although", "Because", "Since", "While", "When", "Where",
    "Here", "This", "These", "Those", "That", "There", "Both", "Each", "All", "Some",
    "Many", "Most", "Several", "Other", "Another", "Two", "Three", "Four", "Five",
    "New", "Our", "We", "Total", "Fresh", "Adult", "Male", "Female",
    "Holotype", "Paratype", "Paratypes", "Syntype", "Lectotype", "Neotype",
    "Additional", "Specimens", "Specimen", "Diagnosis", "Description", "Etymology",
    "Notes", "Note", "Remarks", "Habitat", "Host", "Hosts", "Phenology", "Appendix",
    "References", "Bibliography", "Acknowledgements", "Acknowledgments", "Summary",
    "Keywords", "Fig", "Figs", "Exploratory", "Expediciones", "Resumen",
    "Introducción", "Resultados", "Discusión", "Materiales",
    "Data", "Document", "Occurrence", "Conservation", "Morphology", "Laboratory",
    "Limitations", "Annotator", "Disentangling", "Ecosystems", "Biological",
    "Sediment", "Regional", "Proposed", "Very", "Taxonomy", "Phylogeny",
    "Ecology", "Systematics", "Supplemental", "Supplementary",
    "Morphological", "Ethical", "Author", "Conflict", "Conflicts", "Funding",
    "Artificial", "Citation", "Basionym", "Synonymy", "Series", "Section", "Accepted",
}

_NON_EPITHET_WORDS = {
    "and", "or", "of", "in", "on", "at", "by", "to", "for", "from", "with", "as",
    "the", "a", "an", "is", "are", "was", "were",
    "table", "tables", "figure", "figures", "data", "analysis", "analyses",
    "description", "samples", "sampling", "methods", "results", "discussion",
    "implications", "biodiversity", "sourcing", "selection", "agreement",
    "ambiguity", "standard", "name", "names", "history", "work", "area", "areas",
    "site", "sites", "study", "studies", "overview", "list", "checklist", "matrix",
    "records", "record", "occurrence", "occurrences", "conservation", "ecology",
    "taxonomy", "phylogeny", "morphology", "distribution", "habitat", "material",
    "specimens", "section", "appendix", "supplementary", "supplemental",
    "references", "acknowledgments", "acknowledgements", "conclusions", "conclusion",
    "introduction", "abstract", "summary", "review", "notes", "remarks",
    "treatment", "treatments", "key", "keys",
    "comparison", "statement", "contributions", "availability", "interest", "use", "orcids",
}

_PROSE_VERB_OR_CONN_RE = re.compile(
    r"\b(?:was|were|is|are|has|have|had|can|could|may|might|should|would|been|being|"
    r"collected|isolated|recorded|observed|sampled|examined|characterized|characterised|"
    r"described|reported|associated|parasitizing|occurring|found|known|distributed|"
    r"represents|formed|clustered|differs|similar|from|with|into|that|which|where|"
    r"during|after|before)\b",
    re.IGNORECASE,
)

_ALLOWED_HEADING_TAIL_END_RE = re.compile(
    r"(?:\b(?:Fig(?:s|ure|ures)?|Pl(?:ate|ates)?)\.?\s*\d[\dA-Za-z–—\-,&\s]*\.?|"
    r"\b(?:nov\.?|n\.?|sp\.|ssp\.|subsp\.|var\.|f\.|comb\.|stat\.|resurr\.|rev\.|emend\.|sensu|auct\.|al\.|L\.)|"
    r"[\)\]\d]\.?)$",
    re.IGNORECASE,
)

_PROTOLOGUE_COLON_RE = re.compile(
    r"(?:\b[IVXLCDM]{1,5}|\b\d{1,3})(?:\s*\([^)]{1,12}\))?\s*:\s*\d+"
)

_TAXONOMIC_SUBSECTION_RE = re.compile(
    r"^(?:etymology|diagnosis|differential\s+diagnosis|description|redescription|"
    r"remarks?|notes?|comments?|distribution|habitat|biology|ecology|phenology|hosts?|"
    r"conservation(?:\s+status)?|measurements?|comparisons?|"
    r"sexual\s+dimorphism|colou?r(?:ation)?(?:\s+in\s+life)?|variation|affinities|"
    r"type\s+(?:locality|material|specimens?|series|data)|holotype|paratypes?|"
    r"material(?:s)?\s+examined|(?:additional|other)\s+(?:material|specimens?)(?:\s+examined)?|"
    r"specimens?\s+examined|examined\s+material|collection\s+data|"
    r"(?:genetic|molecular|sequence)\s+data|natural\s+history|bionomics|zoobank)\b",
    re.IGNORECASE,
)

_PROSE_THIRD_WORDS = {
    "was", "were", "is", "are", "has", "have", "had", "from", "with", "into",
    "that", "which", "where", "in", "on", "at", "of", "by", "to", "for",
    "and", "or", "as", "the", "a", "an", "sp", "spp", "var", "subsp", "ssp",
    "f", "comb", "stat", "nom", "gen",
}

_UUID_RE = re.compile(
    r"^[0-9A-F]{8}-[0-9A-F]{4}-[0-9A-F]{4}-[0-9A-F]{4}-[0-9A-F]{12}$"
)


def detect_species_heading(line: str) -> str | None:
    candidate = line.strip().lstrip("#").strip()
    candidate = re.sub(r"^\d+(?:\.\d+){0,3}\s+", "", candidate)
    if re.match(r"^(?:urn:lsid:|https?://)", candidate, re.IGNORECASE):
        return None
    # Strip embedded ZooBank LSIDs, URLs, and fungal registry IDs (MinerU often joins them on heading lines)
    candidate = re.sub(r"\s+(?:urn:lsid:\S+|https?://\S+)", "", candidate, flags=re.IGNORECASE)
    candidate = re.sub(
        r"\s+(?:MycoBank|Index\s+Fungorum|Fungal\s+Names)(?:\s+No\.?)?\s*:?\s*[A-Za-z0-9_-]+",
        "",
        candidate,
        flags=re.IGNORECASE,
    ).strip()
    if len(candidate) > 220 or len(candidate.split()) > 28:
        return None
    if re.search(r"urn:lsid:|https?://|\b(?:1[789]\d\d|20\d\d)\s*:\s*\d+", candidate, re.I):
        return None
    tri_match = re.match(
        r"^([A-Z][a-z]+(?:\s*\([A-Z][a-z]+\))?\s+([a-z][a-z-]+)"
        r"(?:\s+(?:(?:subsp|ssp|var|f)\.\s+)?([a-z][a-z-]+))?)",
        candidate,
    )
    if tri_match is None:
        return None
    if tri_match.group(2).lower() in _NON_EPITHET_WORDS:
        return None
    match = tri_match
    third_word = tri_match.group(3)
    if third_word and (
        third_word.lower() in _PROSE_THIRD_WORDS
        or (
            not re.match(r"^(?:subsp|ssp|var|f)\.", candidate[tri_match.start(3):], re.I)
            and _PROSE_VERB_OR_CONN_RE.search(candidate[tri_match.end():])
        )
    ):
        bi_match = re.match(
            r"^([A-Z][a-z]+(?:\s*\([A-Z][a-z]+\))?\s+[a-z][a-z-]+)",
            candidate,
        )
        if bi_match is None:
            return None
        match = bi_match
    tail = candidate[match.end():].strip()
    if ":" in candidate:
        if ":" in candidate[: match.end()]:
            return None
        masked_tail = _PROTOLOGUE_COLON_RE.sub("", tail)
        if ":" in masked_tail:
            return None
    if tail:
        if _PROSE_VERB_OR_CONN_RE.search(tail):
            return None
        if re.search(r"[°º]", tail) or re.search(r"[,;]\s*\d+(?:\.\d+)?\s*(?:mm|cm|km|m\b|alt\.)", tail, re.I):
            return None
        if tail.endswith(".") and not _ALLOWED_HEADING_TAIL_END_RE.search(tail):
            return None
        is_tax_status = re.match(
            r"^,?\s*(?:sp|comb|stat|var|subsp|ssp)\.\s*(?:nov|resurr|rev|n)\.?(?:\b|$)",
            tail,
            re.IGNORECASE,
        )
        is_author_start = re.match(
            r"^,?\s*[\(\[]?\s*(?:(?:van|von|de|del|della|der|du|la|le|da|dos|das|di)\s+)*[A-Z]",
            tail,
        )
        if not (is_tax_status or is_author_start):
            return None
    name = re.sub(r"\s+", " ", match.group(1)).strip()
    if name.split(" ", 1)[0] in _NON_TAXA_GENERA:
        return None
    return name


def heading_level(line: str) -> int | None:
    stripped = line.strip()
    if not stripped:
        return None
    markdown = re.match(r"^(#{1,6})\s+", stripped)
    if markdown:
        return len(markdown.group(1))
    numbered = re.match(r"^(\d+(?:\.\d+){0,3})\s+(\S.*)", stripped)
    if numbered and len(stripped) <= 120:
        first_num = int(numbered.group(1).split(".")[0])
        rest = numbered.group(2)
        if (
            1 <= first_num <= 30
            and not re.match(
                r"^(?:m\b|km\b|mm\b|cm\b|kg\b|g\b|mg\b|ml\b|µl\b|ul\b|a\.s\.l\.|alt\.|°|%|specimens?\b|individuals?\b|males?\b|females?\b|♂|♀)",
                rest,
                re.IGNORECASE,
            )
        ):
            return len(numbered.group(1).split(".")) + 1
    if re.match(r"^[一二三四五六七八九十]+[、.]\s*\S", stripped):
        return 2
    if re.match(r"^[-+]?\d", stripped):
        return None
    if re.fullmatch(r"[A-Z](?:\s+[A-Z])*", stripped):
        return None
    if stripped.isupper() and len(stripped) <= 80:
        if _UUID_RE.fullmatch(stripped):
            return None
        compact = re.sub(r"\s+", "", stripped)
        alpha_count = sum(1 for ch in compact if ch.isalpha())
        if alpha_count >= 4 and compact and (alpha_count / len(compact)) >= 0.70:
            return 2
        return None
    if detect_species_heading(stripped):
        return 3
    return None


def _read_text_with_fallback(path: Path) -> str:
    for enc in ("utf-8", "utf-8-sig", "gb18030", "latin-1"):
        try:
            return path.read_text(encoding=enc)
        except UnicodeDecodeError:
            continue
    return path.read_text(encoding="utf-8", errors="replace")


def _infer_title_from_text(text: str, fallback: str) -> str:
    for line in text.splitlines():
        cleaned = line.strip().lstrip("#").strip()
        if len(cleaned) >= 4:
            return cleaned[:200]
    return fallback


def ensure_document_blocks(doc: ParsedDocument) -> ParsedDocument:
    if not doc.blocks:
        blocks: list[DocumentBlock] = []
        section_header = ""
        for page in doc.pages:
            parts = [part.strip() for part in re.split(r"\n\s*\n", page.text) if part.strip()]
            for index, part in enumerate(parts or [page.text.strip()], start=1):
                first_line = part.splitlines()[0].strip() if part else ""
                level = heading_level(first_line)
                if level is not None:
                    section_header = first_line.lstrip("#").strip()
                blocks.append(
                    DocumentBlock(
                        block_id=f"{doc.doc_id}_p{page.page_number}_b{index}",
                        page_start=page.page_number,
                        page_end=page.page_number,
                        block_type="heading" if level is not None else "text",
                        text=part,
                        section_header=section_header,
                        heading_level=level,
                    )
                )
        doc.blocks = blocks

    heading_stack: list[tuple[int, str, bool]] = []
    for block in doc.blocks:
        first_line = block.text.splitlines()[0].strip() if block.text else ""
        level = block.heading_level or heading_level(first_line)
        if level is not None and block.block_type != "table":
            clean_title = first_line.lstrip("#").strip()
            is_species = detect_species_heading(clean_title) is not None
            if is_species:
                active_species = [lvl for lvl, _, sp in heading_stack if sp]
                if active_species:
                    level = active_species[-1]
                elif heading_stack and level <= heading_stack[-1][0]:
                    # Keep species treatments nested beneath an enclosing section heading (e.g., # Title / ## Taxonomy)
                    level = heading_stack[-1][0] + 1
            elif _TAXONOMIC_SUBSECTION_RE.match(clean_title):
                active_species = [lvl for lvl, _, sp in heading_stack if sp]
                if active_species and active_species[-1] >= level:
                    level = active_species[-1] + 1
            block.heading_level = level
            block.block_type = "heading"
            while heading_stack and heading_stack[-1][0] >= level:
                heading_stack.pop()
            block.context_block_ids = [block_id for _, block_id, _ in heading_stack]
            heading_stack.append((level, block.block_id, is_species))
            block.section_header = block.section_header or clean_title
        else:
            block.context_block_ids = [block_id for _, block_id, _ in heading_stack]
    return doc


def _insert_table_block(doc: ParsedDocument, table_block: DocumentBlock) -> None:
    def key(text: str) -> str:
        return re.sub(r"\s+", " ", text.replace("|", " ")).strip()

    table_key = key(table_block.text)
    for index, block in enumerate(doc.blocks):
        if block.block_type == "table":
            continue
        if table_key and table_key in key(block.text):
            doc.blocks.insert(index, table_block)
            return
    doc.blocks.append(table_block)


def _drop_rendered_table_blocks(doc: ParsedDocument) -> ParsedDocument:
    def key(text: str) -> str:
        return re.sub(r"\s+", " ", text.replace("|", " ")).strip()

    table_blocks = [block for block in doc.blocks if block.block_type == "table"]
    table_texts = [key(block.text) for block in table_blocks]
    if not table_texts:
        return doc
    kept = []
    for block in doc.blocks:
        overlap_covered = False
        if block.block_type == "text" and block.bbox is not None:
            x0, y0, x1, y1 = block.bbox
            block_area = max((x1 - x0) * (y1 - y0), 1e-6)
            for table in table_blocks:
                if table.bbox is None or table.page_start != block.page_start:
                    continue
                tx0, ty0, tx1, ty1 = table.bbox
                overlap = max(0, min(x1, tx1) - max(x0, tx0)) * max(0, min(y1, ty1) - max(y0, ty0))
                if overlap / block_area > 0.8:
                    overlap_covered = True
                    break
        if overlap_covered:
            continue
        rendered_table = False
        if block.block_type == "text" and "|" in block.text:
            lines = block.text.splitlines()
            for index in range(len(lines)):
                candidate = key("\n".join(lines[index:]))
                if candidate and any(candidate in table_text for table_text in table_texts):
                    rendered_table = True
                    break
        if not rendered_table:
            kept.append(block)
    doc.blocks = kept
    return doc


def parse_raw_text(
    text: str,
    doc_id: str = "inline_text",
    title: str = "Untitled Document",
    source_path: str = "<inline>",
) -> ParsedDocument:
    """Wrap raw text string into a ParsedDocument."""
    resolved_title = title if title != "Untitled Document" else _infer_title_from_text(text, title)
    return ensure_document_blocks(
        ParsedDocument(
            doc_id=doc_id,
            source_path=source_path,
            title=resolved_title,
            pages=[PageContent(page_number=1, text=text)],
        )
    )


def _local_name(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def _find_local(element: ET.Element, name: str) -> Optional[ET.Element]:
    for child in list(element):
        if _local_name(child.tag) == name:
            return child
    return None


def _xml_text(element: ET.Element) -> str:
    return " ".join("".join(element.itertext()).split())


def _render_jats_table(table_wrap: ET.Element) -> str:
    label_element = _find_local(table_wrap, "label")
    caption_element = _find_local(table_wrap, "caption")
    label = _xml_text(label_element) if label_element is not None else ""
    caption = _xml_text(caption_element) if caption_element is not None else ""
    heading = " ".join(part for part in (label, caption) if part)
    lines = [heading if heading else "Table"]
    for row in (element for element in table_wrap.iter() if _local_name(element.tag) == "tr"):
        cells = [_xml_text(cell).replace("|", "\\|") for cell in list(row) if _local_name(cell.tag) in {"th", "td"}]
        if cells:
            lines.append("| " + " | ".join(cells) + " |")
    return "\n".join(lines)


def _jats_taxon_heading(element: ET.Element) -> str:
    genus = ""
    species = ""
    for part in element.iter():
        if _local_name(part.tag) != "taxon-name-part":
            continue
        kind = part.get("taxon-name-part-type", "")
        if kind == "genus":
            genus = _xml_text(part)
        elif kind == "species":
            species = _xml_text(part)
    return f"{genus} {species.lower()}" if genus and species else ""


def _jats_boxed_species_heading(table_wrap: ET.Element) -> Optional[list[str]]:
    """Detect 1-column captionless JATS table-wrap boxes used as species headings."""
    label_element = _find_local(table_wrap, "label")
    caption_element = _find_local(table_wrap, "caption")
    if label_element is not None and _xml_text(label_element):
        return None
    if caption_element is not None and _xml_text(caption_element):
        return None
    rows = [el for el in table_wrap.iter() if _local_name(el.tag) == "tr"]
    if not (1 <= len(rows) <= 5):
        return None
    row_texts: list[str] = []
    for row in rows:
        cells = [cell for cell in list(row) if _local_name(cell.tag) in {"th", "td"}]
        if len(cells) != 1:
            return None
        row_texts.append(_xml_text(cells[0]))
    if not row_texts[0]:
        return None
    if detect_species_heading(row_texts[0]) is None:
        return None
    if parse_coordinate_pair(row_texts[0]) is not None:
        return None
    return row_texts


def _render_jats_container(container: ET.Element, depth: int = 0) -> list[str]:
    blocks: list[str] = []
    for child in list(container):
        name = _local_name(child.tag)
        if name == "sec":
            title_element = _find_local(child, "title")
            title = _xml_text(title_element) if title_element is not None else ""
            if title:
                blocks.append(f"{'#' * (depth + 2)} {title}")
            blocks.extend(_render_jats_container(child, depth + 1))
        elif name == "treatment-sec":
            title_element = _find_local(child, "title")
            title = _xml_text(title_element) if title_element is not None else ""
            if title:
                blocks.append(f"{'#' * (depth + 3)} {title}")
            blocks.extend(_render_jats_container(child, depth + 1))
        elif name == "taxon-treatment":
            blocks.extend(_render_jats_container(child, depth + 1))
        elif name == "taxon-name":
            heading = _jats_taxon_heading(child)
            if heading:
                blocks.append(f"{'#' * (depth + 2)} {heading}")
        elif name == "nomenclature":
            for part in list(child):
                if _local_name(part.tag) == "taxon-name":
                    heading = _jats_taxon_heading(part)
                    if heading:
                        blocks.append(f"{'#' * (depth + 2)} {heading}")
        elif name == "p":
            text = _xml_text(child)
            if text:
                blocks.append(text)
        elif name == "table-wrap":
            boxed = _jats_boxed_species_heading(child)
            if boxed is not None:
                blocks.append(f"{'#' * (depth + 2)} {boxed[0]}")
                for extra in boxed[1:]:
                    if extra:
                        blocks.append(extra)
            else:
                blocks.append(_render_jats_table(child))
        elif name in {"fig", "supplementary-material"}:
            label_element = _find_local(child, "label")
            caption_element = _find_local(child, "caption")
            label = _xml_text(label_element) if label_element is not None else ""
            caption = _xml_text(caption_element) if caption_element is not None else ""
            text = " ".join(part for part in (label, caption) if part)
            if text:
                blocks.append(text)
    return blocks


def parse_jats(path: str | Path, doc_id: Optional[str] = None) -> ParsedDocument:
    file_path = Path(path)
    root = ET.parse(file_path).getroot()
    title = ""
    for element in root.iter():
        if _local_name(element.tag) == "article-title":
            title = _xml_text(element)
            if title:
                break
    title = title or file_path.stem
    title = title.lstrip("\ufeff").strip()
    blocks: list[str] = []
    for abstract in (element for element in root.iter() if _local_name(element.tag) == "abstract"):
        title_element = _find_local(abstract, "title")
        abstract_title = _xml_text(title_element) if title_element is not None else "Abstract"
        blocks.append(f"## {abstract_title or 'Abstract'}")
        blocks.extend(_render_jats_container(abstract))
    for body in (element for element in root.iter() if _local_name(element.tag) == "body"):
        blocks.extend(_render_jats_container(body))
    text = "\n\n".join(block for block in blocks if block.strip())
    doc_id = doc_id or f"{file_path.stem}_{hashlib.sha1(str(file_path.resolve()).encode('utf-8')).hexdigest()[:8]}"
    doc = parse_raw_text(text, doc_id=doc_id, title=title, source_path=str(file_path))
    for table_index, table_wrap in enumerate(
        (element for element in root.iter() if _local_name(element.tag) == "table-wrap"),
        start=1,
    ):
        if _jats_boxed_species_heading(table_wrap) is not None:
            continue
        table_id = f"{doc_id}_jats_t{table_index}"
        rows: list[TableRow] = []
        for row_number, values in enumerate(expanded_rows(table_wrap), start=1):
            rid = row_id(table_id, row_number)
            cells = [
                TableCell(
                    cell_id=cell_id(table_id, row_number, column_index),
                    row_id=rid,
                    column_id=column_id(table_id, column_index),
                    text=str(value or "").strip(),
                )
                for column_index, value in enumerate(values, start=1)
            ]
            rows.append(TableRow(row_id=rid, cells=cells))
        table_text = "\n".join(" | ".join(cell.text for cell in row.cells) for row in rows)
        table_block = DocumentBlock(
            block_id=table_id,
            page_start=1,
            page_end=1,
            block_type="table",
            text=table_text,
            table_id=table_id,
            rows=rows,
        )
        _insert_table_block(doc, table_block)
        label_element = _find_local(table_wrap, "label")
        caption_element = _find_local(table_wrap, "caption")
        label = _xml_text(label_element) if label_element is not None else ""
        caption = _xml_text(caption_element) if caption_element is not None else ""
        caption_text = " ".join(part for part in (label, caption) if part)
        if caption_text:
            caption_block = DocumentBlock(
                block_id=f"{table_id}_caption",
                page_start=1,
                page_end=1,
                block_type="caption",
                text=caption_text,
            )
            doc.blocks.insert(doc.blocks.index(table_block), caption_block)
            table_block.caption_block_id = caption_block.block_id
    return ensure_document_blocks(_drop_rendered_table_blocks(doc))


def _recover_text_tables(
    page: pymupdf.Page,
    doc_id: str,
    page_number: int,
    start_index: int,
    excluded_bboxes: list[tuple[float, float, float, float]] | None = None,
) -> list[DocumentBlock]:
    excluded_bboxes = excluded_bboxes or []
    words_all = []
    for word in page.get_text("words"):
        center_x = (word[0] + word[2]) / 2
        center_y = (word[1] + word[3]) / 2
        if any(x0 <= center_x <= x1 and y0 <= center_y <= y1 for x0, y0, x1, y1 in excluded_bboxes):
            continue
        words_all.append(word)
    words_all = sorted(words_all, key=lambda word: ((word[1] + word[3]) / 2, word[0]))
    lines: list[list[tuple[float, float, float, float, str]]] = []
    current_line: list[tuple[float, float, float, float, str]] = []
    current_y = None
    for word in words_all:
        y_center = (word[1] + word[3]) / 2
        if current_y is not None and abs(y_center - current_y) > 3:
            lines.append(current_line)
            current_line = []
        current_line.append((word[0], word[1], word[2], word[3], word[4]))
        current_y = y_center
    if current_line:
        lines.append(current_line)
    blocks: list[DocumentBlock] = []
    table_index = start_index
    for words in lines:
        words = sorted(words, key=lambda item: item[0])
        if len(words) < 3:
            continue
        cells: list[dict[str, object]] = []
        current: list[tuple[float, float, float, float, str]] = []
        previous_x1 = None
        for word in words:
            if previous_x1 is not None and word[0] - previous_x1 > 12:
                cells.append(current)
                current = []
            current.append(word)
            previous_x1 = word[2]
        if current:
            cells.append(current)
        if len(cells) < 2:
            continue
        text_parts = [" ".join(word[4] for word in cell).strip() for cell in cells]
        joined = " ".join(text_parts)
        numbered = re.match(r"^\d+\.", text_parts[0]) is not None
        presence = sum(part in {"+", "++", "-", "●", "✓", "X", "x"} for part in text_parts) >= 2
        station = re.search(r"\b[A-Z]{1,4}-?[0-9]{1,3}\b", joined) is not None and parse_coordinate_pair(joined) is not None
        if not (numbered or presence or station):
            continue
        block_id, table_id = pdf_table_ids(doc_id, page_number, table_index)
        table_index += 1
        rid = row_id(table_id, 1)
        table_cells: list[TableCell] = []
        for column_index, (part, cell_words) in enumerate(zip(text_parts, cells), start=1):
            bbox = (
                min(word[0] for word in cell_words),
                min(word[1] for word in cell_words),
                max(word[2] for word in cell_words),
                max(word[3] for word in cell_words),
            )
            table_cells.append(
                TableCell(
                    cell_id=cell_id(table_id, 1, column_index),
                    row_id=rid,
                    column_id=column_id(table_id, column_index),
                    text=part,
                    bbox=bbox,
                )
            )
        bbox = (
            min(word[0] for word in words),
            min(word[1] for word in words),
            max(word[2] for word in words),
            max(word[3] for word in words),
        )
        blocks.append(
            DocumentBlock(
                block_id=block_id,
                page_start=page_number,
                page_end=page_number,
                block_type="table",
                text=" | ".join(text_parts),
                bbox=bbox,
                table_id=table_id,
                rows=[TableRow(row_id=rid, cells=table_cells)],
                parser="pdf_text_table_v1",
            )
        )
    return blocks


def _assign_block_bboxes(doc: ParsedDocument, layout_blocks: dict[int, list[tuple]]) -> None:
    def key(text: str) -> str:
        return re.sub(r"\s+", " ", text).strip()

    for block in doc.blocks:
        if block.bbox is not None:
            continue
        block_key = key(block.text)
        if not block_key:
            continue
        candidates = []
        for candidate in layout_blocks.get(block.page_start, []):
            candidate_key = key(candidate[4])
            if block_key[:60] in candidate_key or candidate_key[:60] in block_key:
                candidates.append(candidate)
        if candidates:
            chosen = min(candidates, key=lambda item: abs(len(key(item[4])) - len(block_key)))
            block.bbox = tuple(float(value) for value in chosen[:4])


def _link_table_captions(doc: ParsedDocument) -> None:
    ordered_blocks = sorted(doc.blocks, key=lambda block: (block.page_start, block.bbox[1] if block.bbox else 0, block.block_id))
    for index, block in enumerate(ordered_blocks):
        if block.block_type != "table":
            continue
        for candidate in reversed(ordered_blocks[:index]):
            is_caption = candidate.block_type == "caption" or re.match(r"^\s*(?:table|表)\s*\d+", candidate.text, re.IGNORECASE) is not None
            if is_caption and block.page_start - candidate.page_end <= 2:
                block.caption_block_id = candidate.block_id
                break


def parse_document(
    path: str | Path,
    mineru_config: Optional[MinerUConfig] = None,
    mineru_client: Optional[MinerUClient] = None,
    doc_id: Optional[str] = None,
    on_event: Optional[Callable[[dict[str, object]], None]] = None,
) -> ParsedDocument:
    """Parse a PDF, TXT, Markdown, DOCX, or JATS file into page-anchored text."""
    file_path = Path(path)
    if not file_path.is_file():
        raise FileNotFoundError(f"Document not found: {file_path}")

    doc_id = doc_id or f"{file_path.stem}_{hashlib.sha1(str(file_path.resolve()).encode('utf-8')).hexdigest()[:8]}"
    suffix = file_path.suffix.lower()

    if suffix == ".pdf":
        if mineru_client is not None:
            if on_event is not None:
                parsed = mineru_client.parse_pdf(file_path, doc_id=doc_id, on_event=on_event)
            else:
                parsed = mineru_client.parse_pdf(file_path, doc_id=doc_id)
            return ensure_document_blocks(parsed)
        if mineru_config is not None and mineru_config.enabled:
            client = MinerUClient(mineru_config)
            if on_event is not None:
                parsed = client.parse_pdf(file_path, doc_id=doc_id, on_event=on_event)
            else:
                parsed = client.parse_pdf(file_path, doc_id=doc_id)
            return ensure_document_blocks(parsed)

        pages: list[PageContent] = []
        table_blocks: list[DocumentBlock] = []
        layout_blocks: dict[int, list[tuple]] = {}
        title = ""
        with pymupdf.open(file_path) as pdf:
            meta_title = (pdf.metadata or {}).get("title") or ""
            title = meta_title.strip()
            for idx, page in enumerate(pdf, start=1):
                page_text = page.get_text("text", sort=True)
                pages.append(PageContent(page_number=idx, text=page_text))
                layout_blocks[idx] = page.get_text("blocks")
                try:
                    found_tables = page.find_tables().tables
                except Exception:
                    found_tables = []
                excluded_bboxes = [tuple(float(coordinate) for coordinate in table.bbox) for table in found_tables]
                for table_index, table in enumerate(found_tables, start=1):
                    extracted = table.extract()
                    block_id, table_id = pdf_table_ids(doc_id, idx, table_index)
                    rows: list[TableRow] = []
                    for row_index, values in enumerate(extracted, start=1):
                        rid = row_id(table_id, row_index)
                        cells: list[TableCell] = []
                        bboxes = table.rows[row_index - 1].cells if row_index - 1 < len(table.rows) else []
                        for column_index, value in enumerate(values, start=1):
                            text = str(value or "").strip()
                            bbox = bboxes[column_index - 1] if column_index - 1 < len(bboxes) else None
                            cells.append(
                                TableCell(
                                    cell_id=cell_id(table_id, row_index, column_index),
                                    row_id=rid,
                                    column_id=column_id(table_id, column_index),
                                    text=text,
                                    bbox=tuple(float(coordinate) for coordinate in bbox) if bbox else None,
                                )
                            )
                        rows.append(TableRow(row_id=rid, cells=cells))
                    table_text = "\n".join(" | ".join(cell.text for cell in row.cells) for row in rows)
                    table_blocks.append(
                        DocumentBlock(
                            block_id=block_id,
                            page_start=idx,
                            page_end=idx,
                            block_type="table",
                            text=table_text,
                            bbox=tuple(float(coordinate) for coordinate in table.bbox),
                            table_id=table_id,
                            rows=rows,
                        )
                    )
                table_blocks.extend(_recover_text_tables(page, doc_id, idx, len(found_tables) + 1, excluded_bboxes))
        if not title and pages:
            title = _infer_title_from_text(pages[0].text, file_path.stem)
        doc = ensure_document_blocks(
            ParsedDocument(
                doc_id=doc_id,
                source_path=str(file_path),
                title=title or file_path.stem,
                pages=pages,
            )
        )
        _assign_block_bboxes(doc, layout_blocks)
        for table_block in table_blocks:
            _insert_table_block(doc, table_block)
        doc = _drop_rendered_table_blocks(doc)
        _link_table_captions(doc)
        return ensure_document_blocks(doc)

    if suffix in {".txt", ".md", ".markdown"}:
        text = _read_text_with_fallback(file_path)
        title = _infer_title_from_text(text, file_path.stem)
        return ensure_document_blocks(
            ParsedDocument(
                doc_id=doc_id,
                source_path=str(file_path),
                title=title,
                pages=[PageContent(page_number=1, text=text)],
            )
        )

    if suffix == ".docx":
        text = docx_text(file_path)
        title = _infer_title_from_text(text, file_path.stem)
        doc = ensure_document_blocks(
            ParsedDocument(
                doc_id=doc_id,
                source_path=str(file_path),
                title=title,
                pages=[PageContent(page_number=1, text=text)],
            )
        )
        for table_index, values in enumerate(docx_tables(file_path), start=1):
            table_id = f"{doc_id}_docx_t{table_index}"
            rows: list[TableRow] = []
            for row_index, row_values in enumerate(values, start=1):
                rid = row_id(table_id, row_index)
                cells = [
                    TableCell(
                        cell_id=cell_id(table_id, row_index, column_index),
                        row_id=rid,
                        column_id=column_id(table_id, column_index),
                        text=str(value or "").strip(),
                    )
                    for column_index, value in enumerate(row_values, start=1)
                ]
                rows.append(TableRow(row_id=rid, cells=cells))
            table_text = "\n".join(" | ".join(cell.text for cell in row.cells) for row in rows)
            _insert_table_block(
                doc,
                DocumentBlock(
                    block_id=table_id,
                    page_start=1,
                    page_end=1,
                    block_type="table",
                    text=table_text,
                    table_id=table_id,
                    rows=rows,
                ),
            )
        return ensure_document_blocks(_drop_rendered_table_blocks(doc))

    if suffix in {".xml", ".jats"}:
        return parse_jats(file_path, doc_id=doc_id)

    raise ValueError(f"Unsupported file format '{suffix}'. Supported: .pdf, .txt, .md, .docx, .xml, .jats")
