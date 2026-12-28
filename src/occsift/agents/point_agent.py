"""Resolve individual coordinate mentions by asking for missing evidence on demand."""

from __future__ import annotations

import difflib
import json
import re
import time
import unicodedata
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Optional

from occsift.agents.document_audit import audit_document
from occsift.llm.clients import _strip_json_fences
from occsift.geo.coords import ParsedCoordinate, iter_coordinate_pairs, parse_coordinate_pair
from occsift.parsers.document import _NON_EPITHET_WORDS, _NON_TAXA_GENERA, detect_species_heading
from occsift.llm.base import BaseLLMClient
from occsift.schemas import EvidenceSpan, OccurrenceRecord, ParsedDocument
from occsift.postprocess.taxonomy import GBIFTaxonomyResolver


SYSTEM = """You are a biodiversity occurrence linking agent.
Input: a JSON object mapping integer point IDs (e.g. "1", "2") to lists of text excerpts (first = local context around @; subsequent = ancestor headings or fetched evidence). The symbol @ marks a printed coordinate pair.
Task: for each point ID, decide whether @ belongs to a focal species collected or observed by this study.
CRITICAL: Your JSON response MUST have exactly one top-level key "d". Never output point IDs as top-level keys and never echo the input excerpts:
{"d":[[1,"link",["Genus species"],"short exact locality"],[2,"skip","historical"],[3,"review"]]}
Rules:
- Copy canonical scientific names WITHOUT author/year (binomial, trinomial, Genus (Subgenus) species, var./subsp., or Genus sp.) and short exact locality verbatim from that ID's excerpts (keep original OCR spelling; do not prepend unseen country names or fix OCR typos; use "" if unclear). Never output coordinates.
- Always prefer Latin scientific names when present (even if a Chinese common name also appears alongside the Latin name). If a focal species in a Chinese excerpt has NO Latin scientific name anywhere in its excerpts/headings, copy its exact Chinese species name verbatim (e.g. "黄腹角雉", "蓝丽蟌", "萼花臂尾轮虫") instead of dropping it or returning "review".
- If the paper studies one focal species (e.g. named in a Title: excerpt) and @ is a sampling site, survey station, or colony of that focal organism (even if local prose uses a common name or omits the Latin name), LINK that focal species rather than skipping as "background".
- NEVER copy a species-group/complex name from Title: (e.g. "three new species in the X y complex") when the paper treats multiple species — use a read tool or "review" instead.
- If an excerpt or table abbreviates the genus (e.g. L. luzhouensis, T. citlaltepetl), output the full Genus species if the genus is visible in the excerpts/title, or copy G. species verbatim.
- Host vs focal taxon: if a focal study organism (e.g. fungus, parasite, epiphyte) is collected ON/FROM a host or substrate at @, LINK the focal organism (check excerpt and ancestor headings) — do NOT skip as "host". Only skip "host" if @ records a host alone with no focal taxon.
- Comparative subheadings: if a subheading explicitly lists comparative specimens for a DIFFERENT species (e.g. "Specimens examined for <Other species>") inside a focal species treatment, do NOT attribute those points to the ancestor focal species — skip as "historical" unless the named species has its own primary study treatment.
- Co-occurring focal taxa: include multiple names in one "link" if multiple focal study taxa are explicitly collected/vouchered at @.
- Skip reasons: "historical" (comparative museum specimens in appendices or comparative congener lists examined only for morphology, not primary study collections), "range" (bounding lat/lon ranges or speculative distribution mentions without a specimen), "host" (host alone), "background", "reference". Use "review" only if still uncertain."""
READ = """
If evidence is missing (e.g. no species name visible), request one tool instead of "review": [3,"previous"], [3,"next"], [3,"heading"], [3,"material"] (preceding specimen/site section), or [3,"search","station_or_code"]. IDs with fetched evidence must now link, skip or review."""

_NAME = re.compile(
    r"[A-Z][a-z-]+(?:\s*\([A-Z][a-z-]+\))?"
    r"(?:\s+(?:spp?\.|[a-z][a-z-]+(?:\s+(?:(?:var|subsp|ssp|f)\.\s+)?[a-z][a-z-]+)?))"
)
_ABBREV_NAME = re.compile(
    r"^([A-Z])\.\s*([a-z][a-z-]+(?:\s+(?:(?:var|subsp|ssp|f)\.\s+)?[a-z][a-z-]+)?)$"
)
_FULL_NAME_PARTS = re.compile(
    r"^([A-Z][a-z-]+)(?:\s*\([A-Z][a-z-]+\))?\s+(.+)$"
)
_CJK_NAME = re.compile(r"^[\u4e00-\u9fff]{2,16}$")
_CJK_TOKEN = re.compile(r"[\u4e00-\u9fff]{2,16}")
_NON_CJK_TAXA = {
    "自然保护区", "国家公园", "保护区", "研究区", "调查区",
    "采样点", "采样站", "样地", "标本", "正模", "副模",
    "新种", "中国", "物种", "群落", "水库", "湖泊",
}
_TAX_STATUS_TAIL = re.compile(
    r"(?:,\s*|\s+)(?:sp|comb|stat|var|subsp|ssp)\.\s*(?:nov|resurr|rev)\.?$",
    re.IGNORECASE,
)
_LOC_SPLIT_RE = re.compile(r"[,;:•·|–—/]+")
_MATERIAL = re.compile(
    r"material (?:examined|examinado|tipo)|specimens? examined|type material|"
    r"study area|sampling sites?|holotype|holotipo|标本|正模|采样点|样地|生境",
    re.I,
)
_LAT_COL = re.compile(
    r"(?:^|\b)(?:lat(?:itude)?|decimal\s*lat(?:itude)?|n\.?\s*lat\.?)(?:\b|$)|纬度|北纬|南纬",
    re.I,
)
_LON_COL = re.compile(
    r"(?:^|\b)(?:lon(?:g(?:itude)?)?|lng|decimal\s*lon(?:g(?:itude)?)?|e\.?\s*lon\.?)(?:\b|$)|经度|东经|西经",
    re.I,
)
_SKIP = {"host", "historical", "background", "range", "reference"}
_SKIP_ALIASES = {
    "comparative": "historical",
    "comparative_material": "historical",
    "distribution": "range",
    "distribution_only": "range",
    "host_association": "host",
}
_TOOLS = {"previous", "next", "heading", "material", "search"}
_SUBHEADING_SKIP = re.compile(
    r"^(?:#+\s*)?(?:etymology|diagnosis|description|remarks?|notes?|distribution|"
    r"habitat|phenology|host|biology|conservation|key to|type|holotype|paratypes?|"
    r"material examined|additional specimens?|other material)\b",
    re.IGNORECASE,
)


_AUTHOR_TAIL = re.compile(
    r"\s+(?:\([^)]*\d{4}[^)]*\)|[A-Z][A-Za-z.&,\-\s]{0,45}?\b\d{4}[a-z]?)$"
)


_HYPHEN_TRANS = str.maketrans({ch: "-" for ch in "\u2010\u2011\u2012\u2013\u2014\u2015\u2212"})
_QUOTE_TRANS = str.maketrans({
    "\u2018": "'",
    "\u2019": "'",
    "\u2032": "'",
    "\u201c": '"',
    "\u201d": '"',
})


def _compact(text: str) -> str:
    norm = unicodedata.normalize("NFKC", text).translate(_HYPHEN_TRANS).translate(_QUOTE_TRANS)
    dehyphen = re.sub(r"([A-Za-z])-\s+([a-z])", r"\1\2", norm)
    return " ".join(dehyphen.split())


def _fold_accents(text: str) -> str:
    decomposed = unicodedata.normalize("NFKD", text)
    return "".join(ch for ch in decomposed if not unicodedata.combining(ch))


def _canonical_name(name: str) -> str:
    cleaned = _compact(name).strip("*_` ,;")
    cleaned = _AUTHOR_TAIL.sub("", cleaned).strip(" ,;")
    cleaned = _TAX_STATUS_TAIL.sub("", cleaned).strip(" ,;")
    return cleaned


def _build_doc_taxon_index(doc: ParsedDocument) -> dict[str, dict]:
    """Index full binomial/trinomial names and genera appearing across the document."""
    full_by_abbrev: dict[tuple[str, str], list[tuple[str, int]]] = {}
    full_seen: set[tuple[str, str, str]] = set()
    genera_by_initial: dict[str, list[tuple[str, int]]] = {}
    genus_block: dict[str, int] = {}

    def _record_genus(genus: str, idx: int) -> None:
        if genus in _NON_TAXA_GENERA or len(genus) < 3 or genus in genus_block:
            return
        genus_block[genus] = idx
        genera_by_initial.setdefault(genus[0], []).append((genus, idx))

    sources: list[tuple[int, str]] = []
    if doc.title:
        sources.append((0, doc.title))
    for i, block in enumerate(doc.blocks):
        sources.append((i, block.text))

    for i, raw_text in sources:
        compact = _compact(raw_text)
        for m in _NAME.finditer(compact):
            full = _canonical_name(m.group(0))
            parts = _FULL_NAME_PARTS.match(full)
            if not parts:
                continue
            genus, rest = parts.group(1), parts.group(2)
            first_ep = rest.split()[0].lower()
            if genus in _NON_TAXA_GENERA or first_ep in _NON_EPITHET_WORDS:
                continue
            _record_genus(genus, i)
            key = (genus[0], rest.lower())
            sig = (key[0], key[1], full.lower())
            if sig not in full_seen:
                full_seen.add(sig)
                full_by_abbrev.setdefault(key, []).append((full, i))

    # Also capture capitalized single-word genera in monogeneric titles (e.g. "... Novel Pythium sensu stricto ...")
    if doc.title:
        for word in re.findall(r"\b[A-Z][a-z]{2,}\b", _compact(doc.title)):
            if word not in _NON_TAXA_GENERA and word.lower() not in _NON_EPITHET_WORDS:
                _record_genus(word, 0)

    return {
        "full_by_abbrev": full_by_abbrev,
        "genera_by_initial": genera_by_initial,
        "genus_block": genus_block,
    }


@dataclass
class _Point:
    number: int
    index: int
    pair: ParsedCoordinate
    # Each excerpt is tied to its source block, including any extra evidence read.
    excerpts: list[tuple[int, str]]
    log: dict
    table_id: Optional[str] = None
    row_id: Optional[str] = None
    cell_id: Optional[str] = None
    extra_meta: dict[str, object] = field(default_factory=dict)


def _table_lat_lon_cols(headers: list[str]) -> tuple[Optional[int], Optional[int]]:
    lat_idx: Optional[int] = None
    lon_idx: Optional[int] = None
    for idx, raw_hdr in enumerate(headers):
        hdr = _compact(raw_hdr).lower()
        if not hdr or len(hdr) > 40:
            continue
        if lat_idx is None and _LAT_COL.search(hdr) and not _LON_COL.search(hdr):
            lat_idx = idx
        elif lon_idx is None and _LON_COL.search(hdr) and not _LAT_COL.search(hdr):
            lon_idx = idx
    return lat_idx, lon_idx


def _scan(doc: ParsedDocument) -> list[_Point]:
    points: list[_Point] = []
    index = {block.block_id: i for i, block in enumerate(doc.blocks)}

    def _attach_heading(block_idx: int, local: str) -> list[tuple[int, str]]:
        excerpts = [(block_idx, local)]
        block = doc.blocks[block_idx]
        ancestors: list[tuple[int, str]] = []
        seen_ids: set[int] = {block_idx}
        for source in reversed(block.context_block_ids):
            j = index.get(source)
            if j is None or j >= block_idx or j in seen_ids:
                continue
            if doc.blocks[j].block_type != "heading":
                continue
            header = _compact(doc.blocks[j].text)[:140]
            if header and header not in local:
                ancestors.append((j, header))
                seen_ids.add(j)
            if len(ancestors) >= 3:
                break
        if ancestors:
            # Top-down order: e.g. ## Taxonomy, ### Genus species, #### Holotype.
            excerpts.extend(reversed(ancestors))
        has_species_ancestor = any(detect_species_heading(h) for _, h in ancestors)
        if doc.blocks and doc.title and not has_species_ancestor:
            title_compact = _compact(doc.title)[:200]
            if (
                title_compact
                and title_compact not in local
                and (
                    len(title_compact) >= 20
                    or (not ancestors and title_compact[:40] in _compact(doc.blocks[0].text))
                )
            ):
                excerpts.append((0, f"Title: {title_compact}"))
        return excerpts

    for i, block in enumerate(doc.blocks):
        found_in_block: set[tuple[float, float]] = set()
        matches = list(iter_coordinate_pairs(block.text))
        for pos, (start, end, pair) in enumerate(matches):
            # Never include another point's coordinates in the local window.
            left = max(start - 240, matches[pos - 1][1] if pos else 0)
            right = min(end + 80, matches[pos + 1][0] if pos + 1 < len(matches) else len(block.text))
            local = _compact(block.text[left:start] + " @ " + block.text[end:right])
            excerpts = _attach_heading(i, local)
            if pos > 0:
                def _gap_clean(text_seg: str) -> bool:
                    comp = _compact(text_seg)
                    if re.search(r"[.!?]\s+[A-Z]|[\n;]", text_seg):
                        return False
                    if _NAME.search(comp) or re.search(r"\b[A-Z]\.\s*[a-z]{3,}\b", comp):
                        return False
                    return True

                if _gap_clean(block.text[matches[pos - 1][1]:start]):
                    k = pos - 1
                    while k > 0 and _gap_clean(block.text[matches[k - 1][1]:matches[k][0]]):
                        k -= 1
                    first_start = matches[k][0]
                    win_start = max(0, first_start - 240)
                    win = block.text[win_start:first_start]
                    sent_breaks = list(re.finditer(r"(?<![A-Z])[.!?]\s+(?=[A-Z])|\n", win))
                    sent_start = win_start + sent_breaks[-1].end() if sent_breaks else win_start
                    lead = _compact(block.text[sent_start:first_start])
                    if (
                        lead
                        and (_NAME.search(lead) or re.search(r"\b[A-Z]\.\s*[a-z]{3,}\b", lead))
                        and lead not in local
                    ):
                        excerpts.insert(1, (i, f"Sentence lead: {lead[:200]}"))
            found_in_block.add((round(pair.latitude, 5), round(pair.longitude, 5)))
            number = len(points) + 1
            log = dict(
                id=number,
                block=block.block_id,
                page=block.page_start,
                start=start,
                end=end,
                quote=block.text[left:right],
                raw=pair.raw_text,
                lat=pair.latitude,
                lon=pair.longitude,
                actions=[],
                status="review",
                reason="budget",
                records=[],
            )
            points.append(_Point(number, i, pair, excerpts, log, table_id=block.table_id))

        # Structured table fallback: handle separate Latitude / Longitude columns
        if block.block_type == "table" and len(block.rows) >= 2:
            headers = [_compact(cell.text) for cell in block.rows[0].cells]
            lat_idx, lon_idx = _table_lat_lon_cols(headers)
            if lat_idx is None or lon_idx is None:
                continue
            caption_excerpt: Optional[tuple[int, str]] = None
            if block.caption_block_id and block.caption_block_id in index:
                cap_i = index[block.caption_block_id]
                cap_text = _compact(doc.blocks[cap_i].text)[:180]
                if cap_text:
                    caption_excerpt = (cap_i, cap_text)

            for row in block.rows[1:]:
                if max(lat_idx, lon_idx) >= len(row.cells):
                    continue
                lat_val = _compact(row.cells[lat_idx].text)
                lon_val = _compact(row.cells[lon_idx].text)
                if not lat_val or not lon_val:
                    continue
                # Avoid duplicating rows already captured by inline scanning
                pair = parse_coordinate_pair(f"{lat_val}, {lon_val}")
                if pair is None:
                    continue
                key = (round(pair.latitude, 5), round(pair.longitude, 5))
                if key in found_in_block:
                    continue
                found_in_block.add(key)

                row_parts: list[str] = []
                for col_i, cell in enumerate(row.cells):
                    val = _compact(cell.text)
                    hdr = headers[col_i] if col_i < len(headers) else f"col{col_i + 1}"
                    if col_i == lat_idx:
                        row_parts.append(f"{hdr}: @")
                    elif col_i == lon_idx:
                        continue
                    elif val:
                        row_parts.append(f"{hdr}: {val}")
                local = " | ".join(row_parts)[:360]
                raw_text = f"{lat_val}, {lon_val}"
                quote = " | ".join(
                    f"{headers[col_i] if col_i < len(headers) else f'col{col_i + 1}'}: {_compact(cell.text)}"
                    for col_i, cell in enumerate(row.cells)
                    if _compact(cell.text)
                )
                excerpts = _attach_heading(i, local)
                if caption_excerpt is not None and caption_excerpt not in excerpts:
                    excerpts.append(caption_excerpt)
                number = len(points) + 1
                log = dict(
                    id=number,
                    block=block.block_id,
                    table_id=block.table_id,
                    row_id=row.row_id,
                    page=block.page_start,
                    start=0,
                    end=len(quote),
                    quote=quote,
                    raw=raw_text,
                    lat=pair.latitude,
                    lon=pair.longitude,
                    actions=[],
                    status="review",
                    reason="budget",
                    records=[],
                )
                points.append(
                    _Point(
                        number,
                        i,
                        pair,
                        excerpts,
                        log,
                        table_id=block.table_id,
                        row_id=row.row_id,
                        cell_id=row.cells[lat_idx].cell_id,
                    )
                )
    return points


def _read(doc: ParsedDocument, point: _Point, tool: str) -> bool:
    """Retrieve a bounded source excerpt, without crossing a different species heading."""
    step = 1 if tool == "next" else -1
    max_offset = 30 if tool == "heading" else 12
    seen_indices = {idx for idx, _ in point.excerpts}
    for offset in range(1, max_offset + 1):
        j = point.index + step * offset
        if not 0 <= j < len(doc.blocks):
            break
        block = doc.blocks[j]
        text = _compact(block.text)
        if block.block_type == "heading":
            if tool == "heading":
                if j in seen_indices or _SUBHEADING_SKIP.match(text):
                    continue
            else:
                if j in seen_indices:
                    continue
                is_major = block.heading_level is not None and block.heading_level <= 3
                if is_major and not _MATERIAL.search(text):
                    break
                continue
        elif tool == "heading":
            continue
        if tool == "material" and not _MATERIAL.search(text):
            continue
        if not text or text.isdigit() or block.block_type in {"caption", "figure"}:
            continue
        excerpt = text[-300:] if tool == "previous" else text[:300]
        if (j, excerpt) in point.excerpts:
            continue
        point.excerpts.append((j, excerpt))
        point.log["read_block"] = block.block_id
        point.log.setdefault("read_blocks", []).append(block.block_id)
        return True
    return False


def _search(doc: ParsedDocument, point: _Point, query: str) -> bool:
    """Search document blocks locally for a short bounded query (e.g. station code or voucher)."""
    q = _compact(query).lower()
    if len(q) < 2 or len(q) > 80:
        return False
    seen_indices = {idx for idx, _ in point.excerpts}
    found = 0
    for j, block in enumerate(doc.blocks):
        if j == point.index or j in seen_indices or block.block_type == "figure":
            continue
        text = _compact(block.text)
        pos = text.lower().find(q)
        if pos == -1:
            continue
        start = max(0, pos - 100)
        end = min(len(text), pos + len(q) + 140)
        excerpt = text[start:end]
        point.excerpts.append((j, excerpt))
        point.log["read_block"] = block.block_id
        point.log.setdefault("read_blocks", []).append(block.block_id)
        found += 1
        if found >= 2:
            break
    return found > 0


def _link(
    doc: ParsedDocument,
    point: _Point,
    names: list[str],
    site: str,
    taxon_index: Optional[dict[str, dict]] = None,
) -> tuple[list[OccurrenceRecord], str]:
    """Bind verbatim model selections to visible evidence, never to a different point."""
    block = doc.blocks[point.index]
    pair = point.pair
    index_data = taxon_index if taxon_index is not None else _build_doc_taxon_index(doc)

    def span(role, source, text, *, is_coord: bool = False):
        return EvidenceSpan(
            role=role,
            block_id=source.block_id,
            page_start=source.page_start,
            page_end=source.page_end,
            text=text,
            table_id=point.table_id if is_coord else source.table_id,
            row_id=point.row_id if is_coord else None,
            cell_id=point.cell_id if is_coord else None,
        )

    def _find_in_excerpts(raw_pattern: str, *, fold: bool = False) -> Optional[tuple[int, str]]:
        pat = re.compile(r"(?<![A-Za-z-])" + raw_pattern + r"(?![A-Za-z-])")
        for bi, text in point.excerpts:
            hay = _fold_accents(_compact(text)) if fold else _compact(text)
            m = pat.search(hay)
            if m:
                return bi, _compact(text)
        return None

    def source_of_loose(value: str) -> Optional[tuple[int, str]]:
        norm = _compact(value)
        if not norm:
            return None
        pat = re.sub(r"\\ ", r"\\s+", re.escape(norm))
        hit = _find_in_excerpts(pat, fold=False)
        if hit is not None:
            return hit
        folded = _fold_accents(norm)
        fpat = re.sub(r"\\ ", r"\\s+", re.escape(folded))
        return _find_in_excerpts(fpat, fold=True)

    def site_source_of(value: str):
        direct = source_of_loose(value)
        if direct is not None:
            return doc.blocks[direct[0]]
        parts = [p.strip() for p in _LOC_SPLIT_RE.split(value) if len(p.strip()) >= 2]
        if len(parts) >= 2:
            matched = [(len(p), source_of_loose(p)) for p in parts]
            if all(src is not None for _, src in matched):
                return doc.blocks[max(matched, key=lambda pair_item: pair_item[0])[1][0]]
        if re.search(r"[\u4e00-\u9fff]", value):
            compact_cjk = re.sub(r"\s+", "", _compact(value))
            if len(compact_cjk) >= 2:
                for bi, text in point.excerpts:
                    if compact_cjk in re.sub(r"\s+", "", _compact(text)):
                        return doc.blocks[bi]
        # OCR-tolerant token-overlap fallback (requires >=2 tokens, >=50% exact, >=80% fuzzy)
        val_tokens = [
            t for t in re.findall(r"[a-z0-9]+", _fold_accents(_compact(value)).lower()) if len(t) >= 2
        ]
        if len(val_tokens) < 2:
            return None
        for bi, text in point.excerpts:
            ex_tokens = re.findall(r"[a-z0-9]+", _fold_accents(_compact(text)).lower())
            ex_set = set(ex_tokens)
            exact_hits = sum(1 for t in val_tokens if t in ex_set)
            if exact_hits < 1 or (exact_hits / len(val_tokens)) < 0.5:
                continue
            ex_pairs = [ex_tokens[k] + ex_tokens[k + 1] for k in range(len(ex_tokens) - 1)]
            total_hits = 0
            for t in val_tokens:
                if t in ex_set:
                    total_hits += 1
                elif len(t) >= 4 and any(
                    abs(len(w) - len(t)) <= 2 and difflib.SequenceMatcher(None, t, w).ratio() >= 0.80
                    for w in ex_set
                ):
                    total_hits += 1
                elif len(t) >= 5 and any(
                    abs(len(pair) - len(t)) <= 2 and difflib.SequenceMatcher(None, t, pair).ratio() >= 0.75
                    for pair in ex_pairs
                ):
                    total_hits += 1
            if (total_hits / len(val_tokens)) >= 0.80:
                return doc.blocks[bi]
        return None

    site_source = site_source_of(site) if site else None
    if site and (site_source is None or "@" in site):
        return [], f"locality_ungrounded:{site}"

    records = []
    cleaned_names = [_canonical_name(n) for n in names]
    full_by_abbrev = index_data["full_by_abbrev"]
    genera_by_initial = index_data["genera_by_initial"]
    genus_block = index_data["genus_block"]

    for n, name in enumerate(dict.fromkeys(cleaned_names), 1):
        resolved_name = name
        vernacular: Optional[str] = None
        is_cjk_only = False
        taxon_block_idx: Optional[int] = None
        context_block_idx: Optional[int] = None
        span_text = name

        # Support combined CJK + Latin strings (e.g. "黄腹角雉 Tragopan caboti" or "黄腹角雉（Tragopan caboti）")
        lookup_name = name
        if _CJK_TOKEN.search(name):
            embedded_latin = _NAME.search(name)
            if embedded_latin is not None:
                lookup_name = _canonical_name(embedded_latin.group(0))
                resolved_name = lookup_name
                cjk_only_text = _CJK_TOKEN.search(name.replace(embedded_latin.group(0), " "))
                if cjk_only_text is not None and cjk_only_text.group(0) not in _NON_CJK_TAXA:
                    vernacular = cjk_only_text.group(0)

        if _NAME.fullmatch(lookup_name):
            direct = source_of_loose(lookup_name)
            if direct is not None:
                taxon_block_idx = direct[0]
            else:
                parts = _FULL_NAME_PARTS.match(lookup_name)
                if parts:
                    genus, rest = parts.group(1), parts.group(2)
                    rest_pat = re.sub(r"\\ ", r"\\s+", re.escape(rest))
                    abbrev_pat = rf"{re.escape(genus[0])}\.\s*{rest_pat}"
                    hit = _find_in_excerpts(abbrev_pat, fold=False)
                    if hit is None:
                        folded_rest = re.sub(r"\\ ", r"\\s+", re.escape(_fold_accents(rest)))
                        hit = _find_in_excerpts(rf"{re.escape(genus[0])}\.\s*{folded_rest}", fold=True)
                    if hit is not None and genus in genus_block:
                        taxon_block_idx = hit[0]
                        context_block_idx = genus_block[genus]
                        span_text = f"{genus[0]}. {rest}"
            if taxon_block_idx is None:
                return [], f"taxon_ungrounded:{lookup_name}"
        elif _ABBREV_NAME.fullmatch(lookup_name):
            am = _ABBREV_NAME.fullmatch(lookup_name)
            assert am is not None
            initial, rest = am.group(1), am.group(2)
            hit = source_of_loose(lookup_name)
            if hit is None:
                rest_pat = re.sub(r"\\ ", r"\\s+", re.escape(rest))
                hit = _find_in_excerpts(rf"{re.escape(initial)}\.\s*{rest_pat}", fold=False)
            if hit is None:
                return [], f"taxon_ungrounded:{lookup_name}"
            matches = full_by_abbrev.get((initial, rest.lower()), [])
            if len(matches) == 1:
                resolved_name, context_block_idx = matches[0]
                taxon_block_idx = hit[0]
                span_text = lookup_name
            else:
                g_matches = genera_by_initial.get(initial, [])
                if len(g_matches) == 1:
                    genus, context_block_idx = g_matches[0]
                    resolved_name = f"{genus} {rest}"
                    taxon_block_idx = hit[0]
                    span_text = lookup_name
                else:
                    return [], f"abbrev_ambiguous:{lookup_name}"
        elif _CJK_NAME.fullmatch(lookup_name) and lookup_name not in _NON_CJK_TAXA:
            hit = source_of_loose(lookup_name)
            if hit is not None:
                taxon_block_idx = hit[0]
            else:
                for bi, text in point.excerpts:
                    if lookup_name in re.sub(r"\s+", "", _compact(text)):
                        taxon_block_idx = bi
                        break
            if taxon_block_idx is None:
                return [], f"taxon_ungrounded:{lookup_name}"
            resolved_name = lookup_name
            vernacular = lookup_name
            is_cjk_only = True
            span_text = lookup_name
        else:
            return [], f"invalid_taxon_format:{name}"

        source = doc.blocks[taxon_block_idx]
        spans = [span("coordinate", block, pair.raw_text, is_coord=True), span("taxon", source, span_text)]
        if context_block_idx is not None and context_block_idx != taxon_block_idx and 0 <= context_block_idx < len(doc.blocks):
            spans.append(span("context", doc.blocks[context_block_idx], resolved_name))
        if site_source:
            spans.append(span("locality", site_source, site))
        ids = list(dict.fromkeys(s.block_id for s in spans))
        qc_flags = ["agent_attribution_unverified"]
        if is_cjk_only:
            qc_flags.append("chinese_vernacular_only")
        records.append(
            OccurrenceRecord(
                record_id=f"{doc.doc_id}_p{point.number}_{n}",
                doc_id=doc.doc_id,
                source_file=doc.source_path,
                block_id=block.block_id,
                source_block_ids=ids,
                context_block_ids=ids[1:],
                evidence_spans=spans,
                page_start=block.page_start,
                page_end=block.page_end,
                section_header=block.section_header,
                scientific_name=resolved_name,
                vernacular_name=vernacular,
                verbatim_locality=site or None,
                verbatim_coordinates=pair.raw_text,
                decimal_latitude=pair.latitude,
                decimal_longitude=pair.longitude,
                geodetic_datum="",
                coordinate_source="explicit_parsed",
                verbatim_quote=point.log["quote"],
                occurrence_role_basis="Point agent linked source spans. Attribution requires review.",
                qc_status="warning",
                qc_flags=qc_flags,
            )
        )
    return records, ""


def _normalize_decision_item(item: object) -> object:
    """Normalize dict or relaxed-array LLM decision items into canonical lists."""
    if isinstance(item, list) and len(item) >= 3 and isinstance(item[1], str) and item[1] == "read" and isinstance(item[2], str) and item[2] in _TOOLS:
        return [item[0], item[2], *item[3:]]
    if isinstance(item, dict):
        pid = item.get("id", item.get("point_id"))
        action = item.get("action")
        if pid is None or not isinstance(action, str):
            return item
        if action == "read" and isinstance(item.get("tool"), str) and item["tool"] in _TOOLS:
            if item["tool"] == "search":
                return [pid, "search", item.get("query", "")]
            return [pid, item["tool"]]
        if action == "link":
            sp = item.get("species", item.get("names", item.get("taxon", [])))
            loc = item.get("locality", item.get("site", ""))
            return [pid, "link", sp, "" if loc is None else loc]
        if action == "skip":
            reason = item.get("reason", "")
            return [pid, "skip", reason]
        if action == "search":
            return [pid, "search", item.get("query", "")]
        return [pid, action]
    return item


def _parse_decisions(raw: str) -> list:
    """Parse decision arrays from valid envelopes while rejecting echoed excerpt dicts."""
    valid_actions = _TOOLS | {"link", "skip", "review"}
    parsed = json.loads(_strip_json_fences(raw))
    if isinstance(parsed, list):
        return [_normalize_decision_item(x) for x in parsed]
    if isinstance(parsed, dict):
        for key in ("d", "decisions", "results", "points", "items"):
            if key in parsed and isinstance(parsed[key], list):
                return [_normalize_decision_item(x) for x in parsed[key]]
        # Accept {"1": ["link", ...]} only when values clearly start with a valid action
        if parsed and all(
            isinstance(k, str)
            and k.isdigit()
            and isinstance(v, list)
            and len(v) >= 1
            and isinstance(v[0], str)
            and v[0] in valid_actions
            for k, v in parsed.items()
        ):
            return [[int(k), *v] for k, v in parsed.items()]
        # Accept {"1": {"action": "link", ...}} when every value is a valid action dict
        if parsed and all(
            isinstance(k, str)
            and k.isdigit()
            and isinstance(v, dict)
            and isinstance(v.get("action"), str)
            and v["action"] in valid_actions
            for k, v in parsed.items()
        ):
            return [_normalize_decision_item({**v, "id": int(k)}) for k, v in parsed.items()]
        if isinstance(parsed.get("action"), str) and parsed["action"] in valid_actions and (
            "id" in parsed or "point_id" in parsed
        ):
            return [_normalize_decision_item(parsed)]
        raise KeyError("d")
    raise ValueError("Invalid decision payload")


def run_point_agent(
    doc: ParsedDocument,
    client: BaseLLMClient | None,
    *,
    max_calls: int = 4,
    allow_read: bool = True,
    max_reads: int = 1,
    batch_size: int = 10,
    taxonomy_resolver: Optional[GBIFTaxonomyResolver] = None,
    on_event: Optional[Callable[[dict[str, object]], None]] = None,
) -> tuple[list[OccurrenceRecord], dict]:
    """Batch first observations, then revisit only points that requested a bounded tool read."""
    def _emit(event: dict[str, object]) -> None:
        if on_event is not None:
            on_event(event)

    points = _scan(doc)
    report = dict(
        doc_id=doc.doc_id,
        calls=0,
        prompt_chars=0,
        prompt_tokens=0,
        completion_tokens=0,
        total_tokens=0,
        usage_complete=True,
        points=[p.log for p in points],
    )
    report["document_audit"] = audit_document(doc, report["points"])
    _emit(
        {
            "stage": "scan",
            "doc_id": doc.doc_id,
            "mentions": len(points),
            "sample_coords": [p.log["raw"] for p in points[:5]],
        }
    )
    if client is None:
        for p in points:
            p.log.update(status="pending", reason="scan_only")
        _emit({"stage": "complete", "records": 0, "linked": 0, "excluded": 0, "review": 0, "calls": 0, "tokens": 0, "error": None})
        return [], report

    linked: dict[tuple[str, Optional[float], Optional[float]], OccurrenceRecord] = {}
    taxon_index = _build_doc_taxon_index(doc)
    pending = points.copy()
    split_batches: list[list[_Point]] = []
    step = max(1, batch_size)
    while (split_batches or pending) and report["calls"] < max_calls:
        if split_batches:
            batch = split_batches.pop(0)
        else:
            batch, pending = pending[:step], pending[step:]
        system = SYSTEM + READ if allow_read and report["calls"] + 1 < max_calls else SYSTEM
        payload = {}
        for p in batch:
            texts = [text for _, text in p.excerpts]
            if p.log["actions"]:
                last_action = p.log["actions"][-1]
                texts[-1] = f"Fetched {last_action}: {texts[-1]}"
            payload[p.number] = texts
        prompt = json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
        report["calls"] += 1
        report["prompt_chars"] += len(system) + len(prompt)
        _emit(
            {
                "stage": "llm_start",
                "call": report["calls"],
                "max_calls": max_calls,
                "batch_size": len(batch),
                "point_ids": [p.number for p in batch],
            }
        )
        decisions = None
        last_exc: Exception | None = None
        parse_failed = False
        split_batch = False
        t_call = time.monotonic()
        try:
            raw = client.complete_json(system, prompt)
            usage = client.last_usage
            for field_name in ("prompt_tokens", "completion_tokens", "total_tokens"):
                report[field_name] += usage.get(field_name, 0)
            if not usage.get("total_tokens"):
                report["usage_complete"] = False
            _emit(
                {
                    "stage": "llm_done",
                    "call": report["calls"],
                    "tokens": usage.get("total_tokens", 0),
                    "elapsed_s": round(time.monotonic() - t_call, 2),
                }
            )
            try:
                decisions = _parse_decisions(raw)
                if not isinstance(decisions, list):
                    raise ValueError("Invalid decision list")
            except (json.JSONDecodeError, KeyError, ValueError) as parse_exc:
                last_exc = parse_exc
                if isinstance(parse_exc, json.JSONDecodeError) and len(batch) > 1 and report["calls"] < max_calls:
                    split_batch = True
                elif report["calls"] >= max_calls:
                    parse_failed = True
                else:
                    repair_sys = (
                        'Return ONLY valid JSON with top-level key "d": '
                        '{"d":[[id,"link",["Genus species"],"locality"],[id,"skip","historical"],[id,"review"]]}. '
                        "Never echo excerpts."
                    )
                    report["calls"] += 1
                    report["prompt_chars"] += len(repair_sys) + len(prompt)
                    _emit({"stage": "llm_repair", "call": report["calls"], "error": type(parse_exc).__name__})
                    t_repair = time.monotonic()
                    raw_retry = client.complete_json(repair_sys, prompt)
                    usage = client.last_usage
                    for field_name in ("prompt_tokens", "completion_tokens", "total_tokens"):
                        report[field_name] += usage.get(field_name, 0)
                    if not usage.get("total_tokens"):
                        report["usage_complete"] = False
                    _emit(
                        {
                            "stage": "llm_done",
                            "call": report["calls"],
                            "tokens": usage.get("total_tokens", 0),
                            "elapsed_s": round(time.monotonic() - t_repair, 2),
                        }
                    )
                    try:
                        decisions = _parse_decisions(raw_retry)
                        if not isinstance(decisions, list):
                            raise ValueError("Invalid decision list")
                    except (json.JSONDecodeError, KeyError, ValueError) as retry_exc:
                        last_exc = retry_exc
                        if len(batch) > 1 and report["calls"] < max_calls:
                            split_batch = True
                        else:
                            parse_failed = True
        except Exception as exc:
            # Never print provider payloads or retry a failed HTTP call at the user's expense.
            err = exc if last_exc is None else exc
            report["error"] = type(err).__name__
            if getattr(err, "response", None) is not None:
                report["error"] += f" HTTP {err.response.status_code}"
            report["usage_complete"] = False
            _emit({"stage": "error", "call": report["calls"], "error": f"{type(err).__name__}: {err}"})
            for p in batch + [q for sb in split_batches for q in sb] + pending:
                p.log["reason"] = "request_or_response_error"
            break
        if split_batch:
            mid = len(batch) // 2
            report.setdefault("batch_splits", []).append(
                {"call": report["calls"], "points": [p.number for p in batch]}
            )
            _emit({"stage": "batch_split", "call": report["calls"], "points": [p.number for p in batch]})
            split_batches = [batch[:mid], batch[mid:]] + split_batches
            continue
        if parse_failed:
            err_name = type(last_exc).__name__ if last_exc is not None else "ParseError"
            report.setdefault("batch_errors", []).append(
                {
                    "call": report["calls"],
                    "error": err_name,
                    "points": [p.number for p in batch],
                }
            )
            _emit({"stage": "parse_error", "call": report["calls"], "error": err_name, "points": [p.number for p in batch]})
            for p in batch:
                p.log.setdefault("calls", []).append(report["calls"])
                p.log["reason"] = "parse_error"
            continue
        for p in batch:
            p.log.setdefault("calls", []).append(report["calls"])
            rows = [
                d
                for d in decisions
                if isinstance(d, list)
                and len(d) >= 2
                and (
                    (type(d[0]) is int and d[0] == p.number)
                    or (isinstance(d[0], str) and d[0].isdigit() and int(d[0]) == p.number)
                )
                and isinstance(d[1], str)
            ]
            if len(rows) != 1:
                p.log["reason"] = "missing_or_duplicate_decision"
                continue
            _, action, *args = rows[0]
            if action in _TOOLS and (
                (action == "search" and len(args) == 1 and isinstance(args[0], str))
                or (action != "search" and len(args) <= 1)
            ):
                if report["calls"] >= max_calls:
                    p.log["reason"] = "budget"
                elif not allow_read or len(p.log["actions"]) >= max_reads:
                    p.log["reason"] = "read_limit"
                elif action == "search" and _search(doc, p, args[0]):
                    p.log["actions"].append(f"search:{args[0][:40]}")
                    _emit({"stage": "tool_read", "point_id": p.number, "action": f"search:{args[0][:40]}"})
                    pending.append(p)
                elif action != "search" and _read(doc, p, action):
                    p.log["actions"].append(action)
                    _emit({"stage": "tool_read", "point_id": p.number, "action": action})
                    pending.append(p)
                else:
                    p.log["reason"] = "no_new_context"
                continue
            if action == "skip" and len(args) == 1 and isinstance(args[0], str):
                norm_skip = _SKIP_ALIASES.get(args[0].strip().lower(), args[0].strip().lower())
                if norm_skip in _SKIP:
                    p.log.update(status="excluded", reason=norm_skip)
                    continue
            if action == "link" and len(args) in (1, 2):
                sp_raw = args[0]
                loc_raw = "" if len(args) == 1 or args[1] is None else args[1]
                sp_list = [sp_raw] if isinstance(sp_raw, str) else sp_raw
                if isinstance(sp_list, list) and not sp_list:
                    p.log["reason"] = "ambiguous"
                    continue
                if (
                    isinstance(sp_list, list)
                    and sp_list
                    and all(isinstance(name, str) for name in sp_list)
                    and isinstance(loc_raw, str)
                ):
                    records, detail = _link(doc, p, sp_list, loc_raw, taxon_index=taxon_index)
                    if not records:
                        p.log["reason"] = "unsupported_evidence"
                        p.log["rejected_candidate"] = {
                            "species": sp_list,
                            "locality": loc_raw,
                            "detail": detail,
                        }
                        continue
                    for rec in records:
                        key = (rec.scientific_name, rec.decimal_latitude, rec.decimal_longitude)
                        kept = linked.setdefault(key, rec)
                        p.log["records"].append(kept.record_id)
                    p.log.update(status="linked", reason="source_matched")
                    continue
            if action == "review":
                p.log["reason"] = "ambiguous"
            else:
                p.log["reason"] = "invalid_decision"
                p.log["invalid_row"] = rows[0]

    records_out = list(linked.values())
    if taxonomy_resolver is not None and records_out:
        taxonomy_resolver.enrich_records(records_out)
    _emit(
        {
            "stage": "complete",
            "records": len(records_out),
            "linked": sum(p.log["status"] == "linked" for p in points),
            "excluded": sum(p.log["status"] == "excluded" for p in points),
            "review": sum(p.log["status"] == "review" for p in points),
            "calls": report["calls"],
            "tokens": report["total_tokens"],
            "error": report.get("error"),
        }
    )
    return records_out, report
