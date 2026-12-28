"""Attach multi-block evidence paths to occurrence records."""

from __future__ import annotations

import re
from typing import Optional

from occsift.parsers.document import ensure_document_blocks
from occsift.schemas import DocumentBlock, EvidenceSpan, OccurrenceRecord, ParsedDocument
from occsift.postprocess.taxonomy import normalize_scientific_name


def _normalize(text: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[^\w\u4e00-\u9fff]+", " ", re.sub(r"\u00ad\s*", "", text).lower())).strip()


def _find_block(
    doc: ParsedDocument,
    text: str,
    preferred_block_id: Optional[str] = None,
    page_start: Optional[int] = None,
    page_end: Optional[int] = None,
) -> Optional[DocumentBlock]:
    normalized = _normalize(text)
    if not normalized:
        return None
    candidates: list[tuple[int, DocumentBlock]] = []
    for block in doc.blocks:
        if page_start is not None and page_end is not None:
            if block.page_end < page_start or block.page_start > page_end:
                continue
        if normalized not in _normalize(block.text):
            continue
        score = 100 if block.block_id == preferred_block_id else 0
        if block.block_type == "table":
            score += 10
        candidates.append((score, block))
    if not candidates:
        return None
    return max(candidates, key=lambda item: item[0])[1]


def _locality_tokens(text: str) -> set[str]:
    cleaned = re.sub(r"\[[^\]]*\]", " ", text.replace("\u00ad", ""))
    cleaned = re.split(r"\b(?:collected|collection|available|the only|type material)\b", cleaned, maxsplit=1, flags=re.IGNORECASE)[0]
    stopwords = {"site", "locality", "near", "the", "of", "at", "in", "and", "station", "place", "area", "zone"}
    return {token for token in _normalize(cleaned).split() if token not in stopwords and len(token) >= 2}


def _locality_in_text(locality: str, text: str) -> bool:
    normalized_locality = _normalize(locality)
    normalized_text = _normalize(text)
    if normalized_locality in normalized_text:
        return True
    if re.search(r"[\u4e00-\u9fff]", locality):
        return False
    tokens = _locality_tokens(locality)
    return bool(tokens) and tokens.issubset(set(normalized_text.split()))


def _find_locality_block(
    doc: ParsedDocument,
    text: str,
    preferred_block_id: Optional[str] = None,
    page_start: Optional[int] = None,
    page_end: Optional[int] = None,
) -> Optional[DocumentBlock]:
    normalized = _normalize(text)
    if not normalized:
        return None
    exact = _find_block(doc, text, preferred_block_id, page_start, page_end)
    if exact is not None:
        return exact
    if re.search(r"[\u4e00-\u9fff]", text):
        return None
    tokens = _locality_tokens(text)
    if not tokens:
        return None
    candidates: list[tuple[int, DocumentBlock]] = []
    for block in doc.blocks:
        if page_start is not None and page_end is not None:
            if block.page_end < page_start or block.page_start > page_end:
                continue
        block_tokens = set(_normalize(block.text).split())
        if not tokens.issubset(block_tokens):
            continue
        score = 100 if block.block_id == preferred_block_id else 0
        if block.block_type == "table":
            score += 10
        candidates.append((score, block))
    if not candidates:
        return None
    return max(candidates, key=lambda item: item[0])[1]


def _span(role: str, block: DocumentBlock, text: str) -> EvidenceSpan:
    row_id_value = None
    cell_id_value = None
    bbox = block.bbox
    for row in block.rows:
        for cell in row.cells:
            if _normalize(text) in _normalize(cell.text):
                row_id_value = row.row_id
                cell_id_value = cell.cell_id
                bbox = cell.bbox or bbox
                break
        if row_id_value is not None:
            break
        if _normalize(text) in _normalize(" ".join(cell.text for cell in row.cells)):
            row_id_value = row.row_id
            bbox = block.bbox
            break
    return EvidenceSpan(
        role=role,
        block_id=block.block_id,
        page_start=block.page_start,
        page_end=block.page_end,
        text=text,
        table_id=block.table_id,
        row_id=row_id_value,
        cell_id=cell_id_value,
        bbox=bbox,
    )


def _relation_score(
    part: str,
    scientific_name: str | None = None,
    locality: str | None = None,
    coordinates: str | None = None,
) -> float:
    normalized_part = _normalize(part)
    value = 0.0
    if re.search(r"holotype|paratype|type\s+material|type\s+locality|material\s+examined|collect|sampl|recorded|observed|found", part, re.IGNORECASE):
        value += 100
    if scientific_name and _normalize(scientific_name) in normalized_part:
        value += 300
    if locality:
        tokens = _locality_tokens(locality)
        if tokens:
            value += 200 * len(tokens & set(normalized_part.split())) / len(tokens)
    if coordinates and _normalize(coordinates) in normalized_part:
        value += 300
    return value - len(part) / 10000


def relation_excerpt(
    text: str,
    block_text: str,
    scientific_name: str | None = None,
    locality: str | None = None,
    coordinates: str | None = None,
) -> str | None:
    normalized_block = _normalize(block_text)
    if not text.strip():
        return None
    if _normalize(text) in normalized_block:
        return text.strip()
    candidates = [
        part.strip()
        for part in re.split(r"(?<=[.!?。！？])\s+", text.strip())
        if part.strip()
    ]
    matches = [part for part in candidates if _normalize(part) in normalized_block]
    if not matches:
        return None
    return max(
        matches,
        key=lambda part: _relation_score(part, scientific_name, locality, coordinates),
    )


def attach_provenance(doc: ParsedDocument, records: list[OccurrenceRecord]) -> list[OccurrenceRecord]:
    ensure_document_blocks(doc)
    block_index = {block.block_id: block for block in doc.blocks}
    for record in records:
        existing_spans = list(record.evidence_spans)
        record.qc_flags = [flag for flag in record.qc_flags if flag != "missing_block_provenance"]

        quote_block = _find_block(
            doc,
            record.verbatim_quote or "",
            page_start=record.page_start,
            page_end=record.page_end,
        )
        relation_text = record.verbatim_quote or ""
        if quote_block is None and relation_text:
            candidates: list[tuple[int, DocumentBlock, str]] = []
            for block in doc.blocks:
                if block.page_end < record.page_start or block.page_start > record.page_end:
                    continue
                excerpt = relation_excerpt(
                    relation_text,
                    block.text,
                    record.scientific_name,
                    record.verbatim_locality,
                    record.verbatim_coordinates,
                )
                if excerpt:
                    candidates.append((len(excerpt), block, excerpt))
            if candidates:
                _, quote_block, relation_text = max(candidates, key=lambda item: item[0])
        relation_block = quote_block or block_index.get(record.block_id or "") or _find_block(
            doc,
            record.scientific_name,
            page_start=record.page_start,
            page_end=record.page_end,
        )
        spans: list[EvidenceSpan] = []
        for item in existing_spans:
            span = item
            if span.block_id not in block_index:
                replacement = _find_block(
                    doc,
                    span.text,
                    page_start=span.page_start,
                    page_end=span.page_end,
                )
                if replacement is None:
                    continue
                span.block_id = replacement.block_id
                span.table_id = replacement.table_id
                span.row_id = None
                span.cell_id = None
                span.page_start = replacement.page_start
                span.page_end = replacement.page_end
            else:
                anchor = block_index[span.block_id]
                span.table_id = anchor.table_id
                valid_rows = {row.row_id: row for row in anchor.rows}
                if span.row_id not in valid_rows:
                    span.row_id = None
                    span.cell_id = None
                elif span.cell_id and span.cell_id not in {cell.cell_id for cell in valid_rows[span.row_id].cells}:
                    span.cell_id = None
            if span.role == "relation":
                anchor = block_index.get(span.block_id)
                if anchor is not None:
                    excerpt = relation_excerpt(
                        record.verbatim_quote or span.text,
                        anchor.text,
                        record.scientific_name,
                        record.verbatim_locality,
                        record.verbatim_coordinates,
                    )
                    if excerpt and _relation_score(
                        excerpt,
                        record.scientific_name,
                        record.verbatim_locality,
                        record.verbatim_coordinates,
                    ) > _relation_score(
                        span.text,
                        record.scientific_name,
                        record.verbatim_locality,
                        record.verbatim_coordinates,
                    ):
                        span.text = excerpt
            spans.append(span)
        existing_roles = {span.role for span in spans}
        if "relation" not in existing_roles and relation_text and quote_block is not None:
            spans.append(_span("relation", quote_block, relation_text))
        if relation_text and quote_block is not None and quote_block.block_type == "table" and not any(
            span.role == "relation" and span.row_id for span in spans
        ):
            spans.append(_span("relation", quote_block, relation_text))

        context_ids = list(
            dict.fromkeys(
                [
                    *record.context_block_ids,
                    *(relation_block.context_block_ids if relation_block else []),
                ]
            )
        )
        heading_taxon_block = None
        for context_id in reversed(context_ids):
            context_block = block_index.get(context_id)
            if context_block is None or context_block.block_type != "heading":
                continue
            if _normalize(record.scientific_name) in _normalize(normalize_scientific_name(context_block.text)):
                heading_taxon_block = context_block
                break
        if "taxon" not in existing_roles:
            taxon_text = record.scientific_name
            taxon_block = heading_taxon_block
            if taxon_block is None:
                taxon_block = _find_block(
                    doc,
                    record.scientific_name,
                    preferred_block_id=relation_block.block_id if relation_block else None,
                    page_start=record.page_start,
                    page_end=record.page_end,
                )
            if taxon_block is None:
                parts = record.scientific_name.split()
                if len(parts) >= 2:
                    expected = (parts[0][0].lower(), parts[1].lower())
                    for block in doc.blocks:
                        if block.block_type != "table":
                            continue
                        if block.page_end < record.page_start or block.page_start > record.page_end:
                            continue
                        matched = False
                        for row in block.rows:
                            for cell in row.cells:
                                abbreviations = [(match.group(1).lower(), match.group(2).lower()) for match in re.finditer(r"(?<![A-Za-z])([A-Z])\.\s+([a-z][a-z-]+)\b", cell.text)]
                                if abbreviations == [expected]:
                                    matched = True
                                    break
                            if matched:
                                break
                        if matched:
                            taxon_block = block
                            taxon_text = f"{parts[0][0]}. {parts[1]}"
                            break
            if taxon_block is not None and taxon_block.block_type == "heading" and taxon_block.block_id not in context_ids:
                taxon_block = None
            if taxon_block is not None:
                spans.append(_span("taxon", taxon_block, taxon_text))
        if heading_taxon_block is not None and not any(
            span.role == "taxon" and span.block_id == heading_taxon_block.block_id for span in spans
        ):
            spans.append(_span("taxon", heading_taxon_block, record.scientific_name))

        if "locality" not in existing_roles and record.verbatim_locality:
            locality_block = None
            if relation_block is not None and relation_block.caption_block_id:
                caption = block_index.get(relation_block.caption_block_id)
                if caption is not None and _locality_in_text(record.verbatim_locality, caption.text):
                    locality_block = caption
            if locality_block is None:
                locality_block = _find_locality_block(
                    doc,
                    record.verbatim_locality,
                    preferred_block_id=relation_block.block_id if relation_block else None,
                    page_start=record.page_start,
                    page_end=record.page_end,
                )
            if locality_block is not None:
                spans.append(_span("locality", locality_block, record.verbatim_locality))
        if record.verbatim_locality and relation_block is not None and relation_block.caption_block_id:
            caption = block_index.get(relation_block.caption_block_id)
            if caption is not None and _locality_in_text(record.verbatim_locality, caption.text) and not any(
                span.role == "locality" and span.block_id == caption.block_id for span in spans
            ):
                spans.append(_span("locality", caption, record.verbatim_locality))

        if "coordinate" not in existing_roles and record.verbatim_coordinates and record.coordinate_source != "geocoded":
            coordinate_block = _find_block(
                doc,
                record.verbatim_coordinates,
                preferred_block_id=relation_block.block_id if relation_block else None,
                page_start=record.page_start,
                page_end=record.page_end,
            )
            if coordinate_block is not None:
                spans.append(_span("coordinate", coordinate_block, record.verbatim_coordinates))

        unique: list[EvidenceSpan] = []
        seen: set[tuple[str, str, str, str | None, str | None]] = set()
        for item in spans:
            key = (item.role, item.block_id, _normalize(item.text), item.row_id, item.cell_id)
            if key not in seen:
                seen.add(key)
                unique.append(item)
        record.evidence_spans = unique
        record.source_block_ids = list(dict.fromkeys(item.block_id for item in unique))
        context_ids = list(
            dict.fromkeys(
                [
                    *record.context_block_ids,
                    *(relation_block.context_block_ids if relation_block else []),
                    *[block_id for block_id in record.source_block_ids if block_id in block_index and block_index[block_id].block_type == "heading"],
                ]
            )
        )
        record.context_block_ids = context_ids
        if record.block_id is None:
            if relation_block is not None:
                record.block_id = relation_block.block_id
                record.table_id = relation_block.table_id
            elif unique:
                record.block_id = unique[0].block_id
                record.table_id = unique[0].table_id
        if not record.source_block_ids:
            record.qc_flags.append("missing_block_provenance")
    return records
