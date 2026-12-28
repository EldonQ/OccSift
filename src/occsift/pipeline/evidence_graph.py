"""Document evidence graph construction and relation-path assembly."""

from __future__ import annotations

import re
import unicodedata
from collections import defaultdict

from occsift.geo.coords import parse_coordinate_pair
from occsift.parsers.document import ensure_document_blocks
from occsift.schemas import (
    DocumentBlock,
    EvidenceEdge,
    EvidenceGraph,
    EvidenceNode,
    EvidenceSpan,
    OccurrenceRecord,
    ParsedDocument,
    RawExtractedRecord,
)
from occsift.postprocess.taxonomy import normalize_scientific_name


class EvidenceGraphBuilder:
    """Incrementally emit graph nodes and edges during extraction."""

    def __init__(self, doc_id: str) -> None:
        self.doc_id = doc_id
        self.nodes: dict[str, EvidenceNode] = {}
        self.edges: list[EvidenceEdge] = []

    def _add_node(self, node: EvidenceNode) -> None:
        self.nodes.setdefault(node.node_id, node)

    def _add_edge(self, source: str, target: str, edge_type: str) -> None:
        self.edges.append(EvidenceEdge(source=source, target=target, edge_type=edge_type))

    def add_table(
        self,
        table_id: str,
        rows: list[list[str]],
        page_start: int,
        page_end: int,
        block_id: str | None = None,
    ) -> None:
        block_id = block_id or table_id
        self._add_node(
            EvidenceNode(
                node_id=block_id,
                node_type="table",
                table_id=table_id,
                block_id=block_id,
                page_start=page_start,
                page_end=page_end,
            )
        )
        for row_index, values in enumerate(rows, start=1):
            row_id = f"{table_id}_r{row_index}"
            self._add_node(
                EvidenceNode(
                    node_id=row_id,
                    node_type="row",
                    text=" | ".join(str(value or "") for value in values),
                    table_id=table_id,
                    block_id=block_id,
                    row_id=row_id,
                    page_start=page_start,
                    page_end=page_end,
                )
            )
            self._add_edge(block_id, row_id, "contains")
            for column_index, value in enumerate(values, start=1):
                cell_id = f"{table_id}_r{row_index}_c{column_index}"
                self._add_node(
                    EvidenceNode(
                        node_id=cell_id,
                        node_type="cell",
                        text=str(value or ""),
                        table_id=table_id,
                        block_id=block_id,
                        row_id=row_id,
                        cell_id=cell_id,
                        page_start=page_start,
                        page_end=page_end,
                    )
                )
                self._add_edge(row_id, cell_id, "contains")

    def add_record(
        self,
        record: RawExtractedRecord,
        record_id: str,
        page_start: int,
        page_end: int,
        block_id: str,
        table_id: str | None = None,
        row_id: str | None = None,
        field_cell_ids: dict[str, str] | None = None,
    ) -> None:
        self._add_node(
            EvidenceNode(
                node_id=record_id,
                node_type="record",
                text=f"{record.scientific_name} | {record.verbatim_locality or ''}",
                page_start=page_start,
                page_end=page_end,
                record_id=record_id,
            )
        )
        if row_id and row_id not in self.nodes:
            self._add_node(
                EvidenceNode(
                    node_id=row_id,
                    node_type="row",
                    block_id=block_id,
                    table_id=table_id,
                    row_id=row_id,
                    page_start=page_start,
                    page_end=page_end,
                )
            )
        if block_id not in self.nodes:
            self._add_node(
                EvidenceNode(
                    node_id=block_id,
                    node_type="block",
                    block_id=block_id,
                    table_id=table_id,
                    row_id=row_id,
                    page_start=page_start,
                    page_end=page_end,
                )
            )
        relation_anchor = row_id or block_id
        if record.verbatim_quote:
            span_id = f"{record_id}_span_relation"
            self._add_node(
                EvidenceNode(
                    node_id=span_id,
                    node_type="span",
                    role="relation",
                    text=record.verbatim_quote,
                    block_id=block_id,
                    table_id=table_id,
                    row_id=row_id,
                    page_start=page_start,
                    page_end=page_end,
                    record_id=record_id,
                )
            )
            self._add_edge(span_id, record_id, "supports")
            self._add_edge(span_id, relation_anchor, "anchored_to")
        for field, cell_id in (field_cell_ids or {}).items():
            if field == "scientific_name":
                role = "taxon"
                text = record.scientific_name
            elif field == "verbatim_locality":
                role = "locality"
                text = record.verbatim_locality or ""
            elif field in {"verbatim_coordinates", "decimal_latitude", "decimal_longitude"}:
                role = "coordinate"
                text = record.verbatim_coordinates or f"{record.decimal_latitude}, {record.decimal_longitude}"
            else:
                role = "relation"
                text = record.verbatim_quote or ""
            if cell_id not in self.nodes:
                self._add_node(
                    EvidenceNode(
                        node_id=cell_id,
                        node_type="cell",
                        text=text,
                        block_id=block_id,
                        table_id=table_id,
                        row_id=row_id,
                        cell_id=cell_id,
                        page_start=page_start,
                        page_end=page_end,
                    )
                )
            span_id = f"{record_id}_span_{field}"
            self._add_node(
                EvidenceNode(
                    node_id=span_id,
                    node_type="span",
                    role=role,
                    text=text,
                    block_id=block_id,
                    table_id=table_id,
                    row_id=row_id,
                    cell_id=cell_id,
                    page_start=page_start,
                    page_end=page_end,
                    record_id=record_id,
                )
            )
            self._add_edge(span_id, record_id, "supports")
            self._add_edge(span_id, cell_id, "anchored_to")

    def build(self) -> EvidenceGraph:
        return EvidenceGraph(nodes=list(self.nodes.values()), edges=self.edges)


def merge_graphs(*graphs: EvidenceGraph) -> EvidenceGraph:
    nodes: dict[str, EvidenceNode] = {}
    edges: list[EvidenceEdge] = []
    for graph in graphs:
        for node in graph.nodes:
            nodes.setdefault(node.node_id, node)
        edges.extend(graph.edges)
    return EvidenceGraph(nodes=list(nodes.values()), edges=edges)


def _anchor_id(span: object) -> str:
    if span.cell_id:
        return span.cell_id
    if span.row_id:
        return span.row_id
    return span.block_id


def apply_relation_paths(records: list[OccurrenceRecord]) -> None:
    for record in records:
        roles = {span.role for span in record.evidence_spans}
        if "taxon" in roles and "locality" in roles and "coordinate" in roles:
            status = "coordinate_complete"
        elif "taxon" in roles and "locality" in roles:
            status = "complete"
        elif "taxon" in roles and roles & {"locality", "coordinate", "relation"}:
            status = "partial"
        else:
            status = "unsupported"
        record.relation_path_status = status
        record.relation_path_node_ids = [record.record_id]
        for index, span in enumerate(record.evidence_spans, start=1):
            span_id = f"{record.record_id}_span_{index}"
            record.relation_path_node_ids.append(span_id)
            record.relation_path_node_ids.append(_anchor_id(span))
        record.relation_path_node_ids = list(dict.fromkeys(record.relation_path_node_ids))


def _normalize(text: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[^\w\u4e00-\u9fff]+", " ", re.sub(r"\u00ad\s*", "", text).lower())).strip()


def _species_names(text: str) -> set[str]:
    host_clean = re.sub(
        r"\b(?:on|host(?:\s+plant)?[:]?)\s+[A-Z][a-z]+(?:\s*\([A-Z][a-z]+\))?\s+[a-z][a-z-]+",
        " ",
        text,
    )
    matches = re.findall(r"\b([A-Z][a-z]{2,}(?:\s*\([A-Z][a-z]+\))?\s+[a-z][a-z-]{2,})\b", host_clean)
    ignored_genera = {
        "adult", "female", "male", "holotype", "paratype", "type", "table", "figure", "section", "page",
        "station", "site", "locality", "country", "province", "county", "city", "district", "river", "lake",
        "mountain", "island", "bay", "sea", "ocean", "park", "reserve", "forest", "wetland", "town", "village",
        "region", "area", "zone", "habitat", "host", "plant", "specimen", "voucher", "collected", "recorded",
        "observed", "found", "sampled", "located", "total", "new", "old", "young", "juvenile", "subadult",
        "additional", "materials", "material", "other",
        "north", "south", "east", "west", "central", "northern", "southern", "eastern", "western",
    }
    ignored_epithets = {
        "male", "female", "et", "al", "and", "or", "with", "leg", "von", "van", "de", "del", "la", "le", "du", "des", "di", "da",
        "dos", "das", "fig", "table", "page", "section", "station", "site", "locality", "country", "province",
        "county", "city", "district", "river", "lake", "mountain", "island", "bay", "sea", "ocean", "park",
        "reserve", "forest", "wetland", "town", "village", "region", "area", "zone", "habitat", "host", "plant",
        "specimen", "voucher", "collected", "recorded", "observed", "found", "sampled", "located", "adult",
        "juvenile", "holotype", "paratype", "type", "new", "old", "young", "north", "south", "east", "west",
        "central", "northern", "southern", "eastern", "western", "species", "spp", "nov", "aff", "cf",
    }
    names = set()
    for name in matches:
        genus = name.split(" ", 1)[0].lower()
        epithet = name.split(" ")[-1].lower()
        if genus in ignored_genera or epithet in ignored_epithets:
            continue
        if not any(vowel in genus + epithet for vowel in "aeiouy"):
            continue
        names.add(_normalize(name))
    return names


def _has_conflicting_species(record: OccurrenceRecord, text: str) -> bool:
    expected = _normalize(record.scientific_name)
    if any(name != expected for name in _species_names(text)):
        return True
    parts = record.scientific_name.split()
    if len(parts) < 2:
        return False
    expected_abbreviation = (parts[0][0].lower(), parts[1].lower())
    abbreviations = {(match.group(1).lower(), match.group(2).lower()) for match in re.finditer(r"(?<![A-Za-z])([A-Z])\.\s+([a-z][a-z-]+)\b", text)}
    return any(name != expected_abbreviation for name in abbreviations)


def _sentence_binds_occurrence(record: OccurrenceRecord, text: str) -> bool:
    tokens = _event_locality_tokens(record, record.verbatim_locality or "")
    for sentence in re.split(r"(?<=[.!?])\s+", text):
        if (
            _taxon_name_in_text(record, sentence)
            and bool(tokens)
            and set(tokens).issubset(set(_normalize(sentence).split()))
            and parse_coordinate_pair(sentence) is not None
        ):
            return True
    return False


def _dated_specimen_binding(text: str) -> bool:
    return (
        parse_coordinate_pair(text) is not None
        and re.search(r"\(\s*[A-Z]{2,}\s*\)|voucher|specimen|holotype|paratype|\bleg\.|\bcollector|正模|副模|检视标本|采集", text, re.IGNORECASE) is not None
        and re.search(
            r"\b\d{1,2}\s+[A-Z][a-z]+\.?\s+(?:18|19|20)[0-9]{2}\b|\b(?:18|19|20)[0-9]{2}[-.−–—]\d{1,2}[-.−–—]\d{1,2}\b|\b(?:18|19|20)[0-9]{2}年\d{1,2}月\d{1,2}日\b|\b\d{1,2}\.\d{1,2}\.(?:18|19|20)[0-9]{2}\b",
            text,
        )
        is not None
    )


def _is_asserting_relation(
    record: OccurrenceRecord,
    text: str,
    anchor: EvidenceNode | None = None,
    assertion_text: str | None = None,
) -> bool:
    if anchor is not None and anchor.node_type in {"table", "row", "cell"}:
        row_text = assertion_text or anchor.text
        if re.search(r"\b(?:not\s+(?:present|recorded|collected|found|observed)|absent|absence|no\s+occurrence|zero\s+occurrence)\b", row_text, re.IGNORECASE):
            return False
        positive = re.search(r"(?<!\S)\+{1,3}(?!\S)|✓|●|\b(?:present|recorded|collected)\b", row_text, re.IGNORECASE) is not None
        station_coordinate = parse_coordinate_pair(row_text) is not None and bool(_station_codes(row_text, coordinate_line=True))
        return _taxon_name_in_text(record, row_text) and (positive or station_coordinate)
    external_taxon = any(
        span.role == "taxon"
        and span.block_id != anchor.block_id
        and _taxon_name_in_text(record, span.text)
        for span in record.evidence_spans
    ) if anchor is not None else False
    if parse_coordinate_pair(text) is not None and not (
        _sentence_binds_occurrence(record, text) or _dated_specimen_binding(text) or external_taxon
    ):
        return False
    if re.search(r"holotype|paratype|type\s+material|type\s+locality|material\s+examined|collect|sampl|recorded|observed|found|present|occurs|正模|副模|检视标本|采集于|采集日期|保存于", text, re.IGNORECASE):
        return True
    if (
        re.search(r"(?:^|[;；]\s*)(?:\d+[）)]\s*)?\d+\s*[♂♀]", text)
        and parse_coordinate_pair(text) is not None
        and re.search(r"\b[A-Z]{2,}[-_ ]?\d+\b|voucher|specimen", text, re.IGNORECASE)
    ):
        return True
    if re.search(r"\b[A-Z]\.\s+[a-z]+.*\b(?:18|19|20)[0-9]{2}\b", text):
        return True
    if _dated_specimen_binding(text):
        return True
    if _normalize(record.scientific_name) not in _normalize(text):
        return False
    tokens = _locality_tokens(record.verbatim_locality or "")
    if parse_coordinate_pair(text) is not None:
        return _sentence_binds_occurrence(record, text)
    return bool(tokens) and set(tokens).issubset(set(_normalize(text).split()))


def _locality_tokens(text: str) -> list[str]:
    cleaned = re.sub(r"\[[^\]]*\]", " ", text.replace("\u00ad", ""))
    cleaned = re.split(r"\b(?:collected|collection|available|the only|type material)\b", cleaned, maxsplit=1, flags=re.IGNORECASE)[0]
    stopwords = {"site", "locality", "near", "the", "of", "at", "in", "and", "station", "place", "area", "zone"}
    return [token for token in _normalize(cleaned).split() if token not in stopwords and len(token) >= 2]


def _event_locality_tokens(record: OccurrenceRecord, text: str) -> set[str]:
    text = re.sub(r"^(?:Figure|Fig\.|Figs\.)\s*\d+[A-Za-z]?\.?\s*", "", text.strip(), flags=re.IGNORECASE)
    tokens = set(_normalize(text).split())
    tokens.difference_update(_normalize(record.scientific_name).split())
    tokens.difference_update(
        {
            "figure", "fig", "figs", "recorded", "shown", "illustrated", "mapped", "distribution",
            "type", "locality", "site", "at", "in", "on", "from", "with", "and", "the", "of", "for",
        }
    )
    return {token for token in tokens if any(character.isalnum() for character in token) and not token.isdigit()}


def _event_scope_compatible(record: OccurrenceRecord, caption_text: str, anchor_text: str) -> bool:
    locality = re.sub(r"\([^)]*\)", " ", record.verbatim_locality or "")
    tokens = _normalize(locality).split()
    if not tokens:
        return False
    generic = {"site", "locality", "near", "the", "of", "at", "in", "and", "station", "place", "area", "zone", "de", "del", "la", "el", "los", "las", "y", "da", "do", "du"}
    caption = _normalize(caption_text)
    anchor = _normalize(anchor_text)
    phrases = []
    minimum_width = 1 if len(tokens) == 1 else 2
    for width in range(min(5, len(tokens)), minimum_width - 1, -1):
        for index in range(len(tokens) - width + 1):
            phrase_tokens = tokens[index : index + width]
            if width == 1 and (len(phrase_tokens[0]) < 3 or phrase_tokens[0] in generic):
                continue
            if all(token in generic for token in phrase_tokens):
                continue
            if phrase_tokens[-1] in generic:
                continue
            if phrase_tokens[0] in generic and not (
                phrase_tokens[0] == "site" and len(phrase_tokens[-1]) == 1
            ):
                continue
            phrases.append(" ".join(phrase_tokens))
    return any(f" {phrase} " in f" {caption} " and f" {phrase} " in f" {anchor} " for phrase in phrases)


def _taxon_name_in_text(record: OccurrenceRecord, text: str) -> bool:
    parts = record.scientific_name.split()
    if not parts:
        return False
    full_pattern = r"(?<![A-Za-z])" + r"\s+".join(re.escape(part) for part in parts) + r"(?![A-Za-z])"
    if re.search(full_pattern, text, re.IGNORECASE):
        return True
    if len(parts) < 2:
        return False
    pattern = rf"(?<![A-Za-z]){re.escape(parts[0][0])}\.\s+{re.escape(parts[1])}(?![A-Za-z])"
    return re.search(pattern, text, re.IGNORECASE) is not None


def _field_supported(record: OccurrenceRecord, span: EvidenceNode, anchor: EvidenceNode) -> bool:
    haystack = _normalize(anchor.text)
    span_text = _normalize(span.text)
    if not span_text:
        return False
    if span.role == "locality" and record.verbatim_locality:
        locality = _normalize(record.verbatim_locality)
        if locality in haystack:
            return True
        if re.search(r"[\u4e00-\u9fff]", record.verbatim_locality):
            return False
        tokens = _locality_tokens(record.verbatim_locality)
        anchor_tokens = set(haystack.split())
        return bool(tokens) and all(token in anchor_tokens for token in tokens)
    if span.role == "taxon":
        return _taxon_name_in_text(record, anchor.text) or _taxon_name_in_text(record, normalize_scientific_name(anchor.text))
    if span_text not in haystack:
        return False
    if span.role == "coordinate":
        if record.coordinate_source == "geocoded":
            return False
        parsed = parse_coordinate_pair(span.text)
        if parsed is None:
            return False
        return (
            record.decimal_latitude is not None
            and record.decimal_longitude is not None
            and abs(parsed.latitude - record.decimal_latitude) <= 1e-4
            and abs(parsed.longitude - record.decimal_longitude) <= 1e-4
        )
    if span.role == "relation":
        quote = _normalize(span.text)
        return bool(quote) and quote in haystack
    return bool(span.text.strip())


def _same_source_unit(anchor: EvidenceNode, relation_anchor: EvidenceNode) -> bool:
    if anchor.table_id or relation_anchor.table_id:
        return bool(
            anchor.table_id
            and relation_anchor.table_id
            and anchor.table_id == relation_anchor.table_id
            and anchor.row_id
            and relation_anchor.row_id
            and anchor.row_id == relation_anchor.row_id
        )
    if anchor.node_id == relation_anchor.node_id:
        return True
    if not anchor.block_id or anchor.block_id != relation_anchor.block_id:
        return False
    if anchor.row_id or relation_anchor.row_id:
        return bool(anchor.row_id and relation_anchor.row_id and anchor.row_id == relation_anchor.row_id)
    return True


def validate_relation_paths(graph: EvidenceGraph, records: list[OccurrenceRecord]) -> None:
    node_index = {node.node_id: node for node in graph.nodes}
    row_nodes = {node.row_id: node for node in graph.nodes if node.node_type == "row" and node.row_id}
    supported_by_record: dict[str, list[tuple[EvidenceNode, EvidenceNode]]] = {}
    anchor_by_span: dict[str, str] = {}
    for edge in graph.edges:
        if edge.edge_type == "anchored_to":
            anchor_by_span.setdefault(edge.source, edge.target)
    for edge in graph.edges:
        if edge.edge_type != "supports":
            continue
        span = node_index.get(edge.source)
        record_node = node_index.get(edge.target)
        if span is None or record_node is None or record_node.node_type != "record":
            continue
        anchor_id = anchor_by_span.get(span.node_id)
        anchor = node_index.get(anchor_id) if anchor_id else None
        if anchor is not None and anchor.node_type in {"document", "heading", "block", "table", "row", "cell"}:
            supported_by_record.setdefault(record_node.node_id, []).append((span, anchor))

    contextualized = {
        (edge.source, edge.target)
        for edge in graph.edges
        if edge.edge_type == "contextualizes"
    }
    station_targets: dict[str, str] = {}
    station_references: dict[str, set[str]] = defaultdict(set)
    event_scopes: dict[str, set[str]] = defaultdict(set)
    for edge in graph.edges:
        if edge.edge_type == "keyed_by":
            station_targets[edge.source] = edge.target
        elif edge.edge_type == "references_key":
            station_references[edge.source].add(edge.target)
        elif edge.edge_type == "scopes":
            event_scopes[edge.target].add(edge.source)

    accepted_span_ids: set[str] = set()
    status_rank = {"unsupported": 0, "partial": 1, "complete": 2, "coordinate_complete": 3}
    for record in records:
        candidates = supported_by_record.get(record.record_id, [])
        relations = [
            (span, anchor)
            for span, anchor in candidates
            if span.role == "relation" and _field_supported(record, span, anchor)
        ]
        best = None
        for relation_span, relation_anchor in relations:
            assertion_text = row_nodes.get(relation_anchor.row_id).text if relation_anchor.row_id in row_nodes else relation_anchor.text
            if not _is_asserting_relation(record, relation_span.text, relation_anchor, assertion_text):
                continue
            valid_roles = {"relation"}
            path_nodes = [record.record_id, relation_span.node_id, relation_anchor.node_id]
            path_spans = [relation_span]
            for span, anchor in candidates:
                if span.role == "relation" or not _field_supported(record, span, anchor):
                    continue
                accepted = False
                if span.role == "taxon":
                    quote_has_taxon = _taxon_name_in_text(record, relation_span.text)
                    if anchor.node_type == "heading":
                        accepted = (anchor.node_id, relation_anchor.node_id) in contextualized and (
                            quote_has_taxon or not _has_conflicting_species(record, relation_span.text)
                        )
                    else:
                        accepted = _same_source_unit(anchor, relation_anchor) and (
                            quote_has_taxon
                            or (
                                _taxon_name_in_text(record, anchor.text)
                                and not _has_conflicting_species(record, relation_span.text)
                            )
                        )
                elif span.role in {"locality", "coordinate"}:
                    station_join = any(
                        station_targets.get(station_id) == anchor.node_id
                        and _normalize_station_key(node_index[station_id].text) in _station_codes(relation_span.text)
                        for station_id in station_references.get(relation_anchor.node_id, set())
                    )
                    shared_scopes = (
                        event_scopes.get(relation_anchor.block_id, set())
                        & event_scopes.get(anchor.block_id, set())
                    )
                    event_scope = any(
                        _event_scope_compatible(record, node_index[scope_id].text, anchor.text)
                        for scope_id in shared_scopes
                    )
                    accepted = (
                        _same_source_unit(anchor, relation_anchor)
                        or _normalize(span.text) in _normalize(relation_span.text)
                        or (span.role == "coordinate" and (station_join or event_scope))
                        or (span.role == "locality" and event_scope)
                    )
                if accepted:
                    valid_roles.add(span.role or "relation")
                    path_spans.append(span)
                    path_nodes.extend([span.node_id, anchor.node_id])
            if {"taxon", "locality", "coordinate"}.issubset(valid_roles):
                status = "coordinate_complete"
            elif {"taxon", "locality"}.issubset(valid_roles):
                status = "complete"
            elif "taxon" in valid_roles and valid_roles & {"locality", "coordinate", "relation"}:
                status = "partial"
            else:
                status = "unsupported"
            candidate = (status_rank[status], len(valid_roles), status, path_nodes, path_spans)
            if best is None or candidate[:2] > best[:2]:
                best = candidate
        if best is None or best[2] == "unsupported":
            record.relation_path_status = "unsupported"
            record.relation_path_node_ids = [record.record_id]
            continue
        record.relation_path_status = best[2]
        record.relation_path_node_ids = list(dict.fromkeys(best[3]))
        accepted_span_ids.update(span.node_id for span in best[4])

    invalid_span_ids = {
        node.node_id
        for node in graph.nodes
        if node.node_type == "span" and node.node_id not in accepted_span_ids
    }
    if invalid_span_ids:
        graph.nodes = [node for node in graph.nodes if node.node_id not in invalid_span_ids]
        graph.edges = [
            edge
            for edge in graph.edges
            if edge.source not in invalid_span_ids and edge.target not in invalid_span_ids
        ]


def build_document_graph(doc: ParsedDocument) -> EvidenceGraph:
    ensure_document_blocks(doc)
    nodes: list[EvidenceNode] = [
        EvidenceNode(
            node_id=doc.doc_id,
            node_type="document",
            text=doc.title,
            page_start=min(page.page_number for page in doc.pages),
            page_end=max(page.page_number for page in doc.pages),
        )
    ]
    edges: list[EvidenceEdge] = []
    node_ids = {doc.doc_id}
    for block in doc.blocks:
        nodes.append(
            EvidenceNode(
                node_id=block.block_id,
                node_type="heading" if block.block_type == "heading" else "table" if block.block_type == "table" else "block",
                text=block.text,
                page_start=block.page_start,
                page_end=block.page_end,
                block_id=block.block_id,
                block_type=block.block_type,
                heading_level=block.heading_level,
                table_id=block.table_id,
            )
        )
        edges.append(EvidenceEdge(source=doc.doc_id, target=block.block_id, edge_type="contains"))
        for context_id in block.context_block_ids:
            if context_id in node_ids:
                edges.append(EvidenceEdge(source=context_id, target=block.block_id, edge_type="contextualizes"))
        node_ids.add(block.block_id)
        if block.caption_block_id:
            caption = next((item for item in doc.blocks if item.block_id == block.caption_block_id), None)
            if caption is not None:
                scope_id = f"{caption.block_id}_event_scope"
                nodes.append(
                    EvidenceNode(
                        node_id=scope_id,
                        node_type="event_scope",
                        text=caption.text,
                        block_id=caption.block_id,
                        page_start=caption.page_start,
                        page_end=caption.page_end,
                    )
                )
                edges.append(EvidenceEdge(source=scope_id, target=block.block_id, edge_type="scopes"))
                edges.append(EvidenceEdge(source=scope_id, target=caption.block_id, edge_type="scopes"))
        for row in block.rows:
            nodes.append(
                EvidenceNode(
                    node_id=row.row_id,
                    node_type="row",
                    text=" | ".join(cell.text for cell in row.cells),
                    page_start=block.page_start,
                    page_end=block.page_end,
                    block_id=block.block_id,
                    table_id=block.table_id,
                    row_id=row.row_id,
                )
            )
            edges.append(EvidenceEdge(source=block.block_id, target=row.row_id, edge_type="contains"))
            for cell in row.cells:
                nodes.append(
                    EvidenceNode(
                        node_id=cell.cell_id,
                        node_type="cell",
                        text=cell.text,
                        page_start=block.page_start,
                        page_end=block.page_end,
                        block_id=block.block_id,
                        table_id=block.table_id,
                        row_id=cell.row_id,
                        cell_id=cell.cell_id,
                    )
                )
                edges.append(EvidenceEdge(source=row.row_id, target=cell.cell_id, edge_type="contains"))
    figure_captions: dict[str, DocumentBlock] = {}
    for block in doc.blocks:
        match = re.match(r"^(?:Figure|Fig\.|Figs\.)\s*(\d+[A-Za-z]?)\b", block.text.strip(), re.IGNORECASE)
        if match:
            figure_captions[match.group(1).upper()] = block
    for block in doc.blocks:
        references = set(re.findall(r"\b(?:Figure|Fig\.|Figs\.)\s*(\d+[A-Za-z]?)\b", block.text, re.IGNORECASE))
        for reference in references:
            caption = figure_captions.get(reference.upper())
            if caption is None or caption.block_id == block.block_id:
                continue
            scope_id = f"{caption.block_id}_event_scope"
            if scope_id not in node_ids:
                nodes.append(
                    EvidenceNode(
                        node_id=scope_id,
                        node_type="event_scope",
                        text=caption.text,
                        block_id=caption.block_id,
                        page_start=caption.page_start,
                        page_end=caption.page_end,
                    )
                )
                node_ids.add(scope_id)
            for target_id in {caption.block_id, block.block_id}:
                edge = EvidenceEdge(source=scope_id, target=target_id, edge_type="scopes")
                if edge not in edges:
                    edges.append(edge)
    return EvidenceGraph(nodes=nodes, edges=edges)


def build_record_graph(records: list[OccurrenceRecord]) -> EvidenceGraph:
    apply_relation_paths(records)
    nodes: list[EvidenceNode] = []
    edges: list[EvidenceEdge] = []
    for record in records:
        nodes.append(
            EvidenceNode(
                node_id=record.record_id,
                node_type="record",
                text=f"{record.scientific_name} | {record.verbatim_locality or ''}",
                page_start=record.page_start,
                page_end=record.page_end,
                record_id=record.record_id,
            )
        )
        for index, span in enumerate(record.evidence_spans, start=1):
            span_id = f"{record.record_id}_span_{index}"
            nodes.append(
                EvidenceNode(
                    node_id=span_id,
                    node_type="span",
                    text=span.text,
                    role=span.role,
                    page_start=span.page_start,
                    page_end=span.page_end,
                    block_id=span.block_id,
                    table_id=span.table_id,
                    row_id=span.row_id,
                    cell_id=span.cell_id,
                    record_id=record.record_id,
                )
            )
            edges.append(EvidenceEdge(source=span_id, target=record.record_id, edge_type="supports"))
            edges.append(EvidenceEdge(source=span_id, target=_anchor_id(span), edge_type="anchored_to"))
    return EvidenceGraph(nodes=nodes, edges=edges)


def canonicalize_graph(
    graph: EvidenceGraph,
    valid_record_ids: set[str] | None = None,
) -> EvidenceGraph:
    nodes: dict[str, EvidenceNode] = {}
    span_aliases: dict[str, str] = {}
    span_keys: dict[tuple[object, ...], str] = {}
    for node in graph.nodes:
        if valid_record_ids is not None:
            if node.node_type == "record" and node.node_id not in valid_record_ids:
                continue
            if node.node_type == "span" and node.record_id not in valid_record_ids:
                continue
        if node.node_type == "span":
            key = (
                node.record_id,
                node.role,
                node.block_id,
                re.sub(r"\s+", " ", node.text.strip()),
                node.table_id,
                node.row_id,
                node.cell_id,
                node.page_start,
                node.page_end,
            )
            canonical_id = span_keys.get(key)
            if canonical_id is not None:
                span_aliases[node.node_id] = canonical_id
                continue
            span_keys[key] = node.node_id
        span_aliases[node.node_id] = node.node_id
        nodes.setdefault(node.node_id, node)
    edges: list[EvidenceEdge] = []
    seen_edges: set[tuple[str, str, str]] = set()
    for edge in graph.edges:
        source = span_aliases.get(edge.source, edge.source)
        target = span_aliases.get(edge.target, edge.target)
        key = (source, target, edge.edge_type)
        if key in seen_edges:
            continue
        if source not in nodes or target not in nodes:
            raise ValueError(f"Dangling evidence edge: {source} -> {target}")
        seen_edges.add(key)
        edges.append(EvidenceEdge(source=source, target=target, edge_type=edge.edge_type))
    return EvidenceGraph(nodes=list(nodes.values()), edges=edges)


def _normalize_station_key(value: str) -> str:
    return re.sub(r"\s+", "", unicodedata.normalize("NFKC", value).upper())


def _station_codes(text: str, coordinate_line: bool = False) -> set[str]:
    if coordinate_line or parse_coordinate_pair(text) is not None:
        text = re.sub(r"\b[EN]\s*[0-9]{1,3}\b", "", text)
    return {_normalize_station_key(match.group(1)) for match in re.finditer(r"\b([A-Z]{1,4}-?[0-9]{1,3}(?:-[A-Z0-9]+)?)\b", text)}


def _coordinate_pair_count(text: str) -> int:
    decimal = r"[-+]?\d{1,2}(?:\.\d+)?\s*[NS]?\s*[,;]\s*[-+]?\d{1,3}(?:\.\d+)?\s*[EW]?"
    dms = r"\d{1,2}\s*[˚°](?:\s*\d{1,2}(?:['′]\s*\d{1,2}(?:\.\d+)?[\"″])?)?\s*[NS]\s*[,;]?\s*\d{1,3}\s*[˚°](?:\s*\d{1,2}(?:['′]\s*\d{1,2}(?:\.\d+)?[\"″])?)?\s*[EW]"
    prefix = r"[NS]\s*\d{1,2}\s*[˚°]?\s*[,;]?\s*[EW]\s*\d{1,3}\s*[˚°]?"
    return (
        len(re.findall(decimal, text))
        + len(re.findall(dms, text, re.IGNORECASE))
        + len(re.findall(prefix, text, re.IGNORECASE))
    )


def build_station_graph(doc: ParsedDocument, records: list[OccurrenceRecord]) -> EvidenceGraph:
    ensure_document_blocks(doc)
    candidates: dict[str, list[tuple[object, str, object]]] = defaultdict(list)
    for block in doc.blocks:
        for line in block.text.splitlines():
            parsed = parse_coordinate_pair(line)
            codes = _station_codes(line, coordinate_line=parsed is not None)
            if len(codes) == 1 and parsed is not None and _coordinate_pair_count(line) == 1:
                candidates[next(iter(codes))].append((block, line.strip(), parsed))
    unique: dict[str, tuple[object, str, object]] = {}
    for key, entries in candidates.items():
        distinct = {(round(entry[2].latitude, 6), round(entry[2].longitude, 6)) for entry in entries}
        if len(distinct) == 1:
            unique[key] = entries[0]
    nodes: list[EvidenceNode] = []
    edges: list[EvidenceEdge] = []
    node_ids = {key: f"{doc.doc_id}_station_{key}" for key in unique}
    for key, (block, line, parsed) in unique.items():
        node_id = node_ids[key]
        nodes.append(
            EvidenceNode(
                node_id=node_id,
                node_type="station_key",
                text=key,
                block_id=block.block_id,
                table_id=block.table_id,
                row_id=getattr(block, "row_id", None),
                page_start=block.page_start,
                page_end=block.page_end,
            )
        )
        edges.append(EvidenceEdge(source=node_id, target=block.block_id, edge_type="keyed_by"))
        for record in records:
            if record.coordinate_source == "geocoded":
                continue
            if record.decimal_latitude is None or record.decimal_longitude is None:
                continue
            if abs(parsed.latitude - record.decimal_latitude) > 1e-4 or abs(parsed.longitude - record.decimal_longitude) > 1e-4:
                continue
            for span in record.evidence_spans:
                if span.role != "relation":
                    continue
                relation_keys = _station_codes(span.text)
                if key not in relation_keys:
                    continue
                edges.append(EvidenceEdge(source=_anchor_id(span), target=node_id, edge_type="references_key"))
                if not any(item.role == "coordinate" and item.block_id == block.block_id and item.text == line for item in record.evidence_spans):
                    record.evidence_spans.append(
                        EvidenceSpan(
                            role="coordinate",
                            block_id=block.block_id,
                            page_start=block.page_start,
                            page_end=block.page_end,
                            text=line,
                            table_id=block.table_id,
                            row_id=getattr(block, "row_id", None),
                            cell_id=getattr(block, "cell_id", None),
                            bbox=block.bbox,
                        )
                    )
                break
    return EvidenceGraph(nodes=nodes, edges=edges)


def build_evidence_graph(doc: ParsedDocument, records: list[OccurrenceRecord]) -> EvidenceGraph:
    station_graph = build_station_graph(doc, records)
    graph = canonicalize_graph(
        merge_graphs(build_document_graph(doc), build_record_graph(records), station_graph),
        {record.record_id for record in records},
    )
    validate_relation_paths(graph, records)
    return graph
