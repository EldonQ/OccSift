"""Section-aware and adaptive whole-document chunking."""

from __future__ import annotations

import re

from occsift.config import ChunkingConfig
from occsift.parsers.document import detect_species_heading, ensure_document_blocks, heading_level
from occsift.schemas import DocumentBlock, ParsedDocument, TextChunk

_CONTEXT_KEYWORDS_RE = re.compile(
    r"study\s+(?:area|site|design)|sampling\s+(?:site|station|design)|materials?\s+and\s+methods|"
    r"station|locality|coordinates?|研究区|调查区|采样点|样点|样地|材料与方法|研究方法",
    re.IGNORECASE,
)


def _is_section_header(line: str) -> str | None:
    stripped = line.strip()
    if not stripped or len(stripped) > 100 or heading_level(stripped) is None:
        return None
    return stripped.lstrip("#").strip()


def build_document_context(doc: ParsedDocument, max_chars: int = 3000) -> str:
    blocks: list[str] = []
    for page in doc.pages:
        page_blocks = [block.strip() for block in re.split(r"\n\s*\n", page.text) if block.strip()]
        for index, block in enumerate(page_blocks):
            if not _CONTEXT_KEYWORDS_RE.search(block):
                continue
            blocks.append(block)
            if index + 1 < len(page_blocks):
                blocks.append(page_blocks[index + 1])
            if sum(len(block) + 2 for block in blocks) >= max_chars:
                return "\n\n".join(blocks)[:max_chars]
    return "\n\n".join(blocks)[:max_chars]


def chunk_document(doc: ParsedDocument, config: ChunkingConfig) -> list[TextChunk]:
    """Build either a whole-document TextChunk or overlapping section-aware chunks."""
    non_empty_pages = [p for p in doc.pages if p.text.strip()]
    if not non_empty_pages:
        return []
    ensure_document_blocks(doc)

    full_text = "\n\n".join(f"[Page {p.page_number}]\n{p.text.strip()}" for p in non_empty_pages)
    use_whole_doc = config.strategy == "whole_document" or (
        config.strategy == "auto" and len(full_text) <= config.whole_doc_max_chars
    )

    if use_whole_doc:
        first_header = next((block.section_header for block in doc.blocks if block.section_header), "Full Document")
        return [
            TextChunk(
                chunk_id=f"{doc.doc_id}_c001",
                doc_id=doc.doc_id,
                doc_title=doc.title,
                page_start=non_empty_pages[0].page_number,
                page_end=non_empty_pages[-1].page_number,
                section_header=first_header,
                block_ids=[block.block_id for block in doc.blocks],
                source_blocks=list(doc.blocks),
                text=full_text,
            )
        ]

    block_index = {block.block_id: block for block in doc.blocks}
    paragraphs: list[dict[str, object]] = []
    document_context = build_document_context(doc) if config.inherit_context else ""

    for block in doc.blocks:
        text = block.text.strip()
        if not text:
            continue
        context_ids = list(block.context_block_ids)
        if block.block_type == "heading":
            lines = [line.strip() for line in text.splitlines() if line.strip()]
            if len(lines) == 1:
                continue
            text = "\n".join(lines[1:])
            context_ids = list(dict.fromkeys([*context_ids, block.block_id]))
        species = ""
        for context_id in reversed(context_ids):
            context_block = block_index.get(context_id)
            if context_block is None:
                continue
            candidate = detect_species_heading(context_block.text.splitlines()[0] if context_block.text else "")
            if candidate:
                species = candidate
                break
        paragraphs.append(
            {
                "block_id": block.block_id,
                "page_start": block.page_start,
                "page_end": block.page_end,
                "section_header": block.section_header,
                "species": species,
                "context_block_ids": context_ids,
                "source_block": block,
                "text": text,
            }
        )

    if not paragraphs:
        return []

    chunks: list[TextChunk] = []
    buffer: list[dict[str, object]] = []
    buffer_len = 0
    chunk_idx = 0

    def _flush() -> None:
        nonlocal chunk_idx
        if not buffer:
            return
        chunk_idx += 1
        page_start = min(int(item["page_start"]) for item in buffer)
        page_end = max(int(item["page_end"]) for item in buffer)
        header = next((str(item["section_header"]) for item in buffer if item["section_header"]), "")
        species_contexts = list(dict.fromkeys(str(item["species"]) for item in buffer if item["species"]))
        context_parts = [document_context, *[f"Species Context: {species}" for species in species_contexts]] if config.inherit_context else []
        context_parts = [part for part in context_parts if part]
        block_ids = list(dict.fromkeys(str(item["block_id"]) for item in buffer))
        context_ids = list(
            dict.fromkeys(
                context_id
                for item in buffer
                for context_id in item["context_block_ids"]
            )
        )
        source_blocks = []
        seen_blocks: set[str] = set()
        for item in buffer:
            source_block = item["source_block"]
            assert isinstance(source_block, DocumentBlock)
            if source_block.block_id not in seen_blocks:
                seen_blocks.add(source_block.block_id)
                source_blocks.append(source_block)
        chunks.append(
            TextChunk(
                chunk_id=f"{doc.doc_id}_c{chunk_idx:03d}",
                doc_id=doc.doc_id,
                doc_title=doc.title,
                page_start=page_start,
                page_end=page_end,
                section_header=header,
                context_header="\n\n".join(context_parts),
                block_ids=block_ids,
                context_block_ids=context_ids,
                source_blocks=source_blocks,
                text="\n\n".join(str(item["text"]) for item in buffer),
            )
        )

    for paragraph in paragraphs:
        para_len = len(str(paragraph["text"]))
        if buffer and (buffer_len + para_len + 2 > config.max_chars):
            _flush()
            overlap_buf: list[dict[str, object]] = []
            overlap_len = 0
            for item in reversed(buffer):
                if overlap_len + len(str(item["text"])) + 2 > config.overlap_chars:
                    break
                overlap_buf.insert(0, item)
                overlap_len += len(str(item["text"])) + 2
            buffer = overlap_buf
            buffer_len = overlap_len

        buffer.append(paragraph)
        buffer_len += para_len + 2

    _flush()
    return chunks
