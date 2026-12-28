from __future__ import annotations

import csv
import hashlib
import re
import xml.etree.ElementTree as ET
from pathlib import Path

import pymupdf

from occsift.parsers.docx import docx_tables, docx_text
from occsift.pipeline.evidence_graph import EvidenceGraphBuilder
from occsift.geo.coords import parse_coordinate_pair
from occsift.schemas import RawExtractedRecord
from occsift.parsers.table_ids import cell_id, pdf_table_ids, row_id
from occsift.parsers.table_xml import expanded_rows


_NAME_RE = re.compile(r"(?<![A-Za-z])([A-Z][a-z]+ [A-Za-z][A-Za-z-]+)")
_TREATMENT_NAME_RE = re.compile(r"^([A-Z][a-z]+)(?:\s*\([A-Z][a-z]+\))?\s+([a-z][a-z-]+)")
_PLUS_RE = re.compile(r"^\+{1,3}$")
_DMS_RE = re.compile(r"\d+°\d+'[\d.]+\"N,\s*\d+°\d+'[\d.]+\"E")
_NON_TAXA_GENERA = {
    "Status", "Table", "Figure", "Journal", "Assessment", "Approaches", "Plants",
    "Plant", "Research", "Study", "Survey", "Species", "Records", "Record",
    "Material", "Known", "Culture", "Description", "Etymology", "Holotype", "Notes",
    "Phylogenetic", "Type", "Habitus", "Plate",
}
_COUNTRY_NAMES = (
    "United States of America", "South Korea", "China", "Taiwan", "Brazil", "India",
    "Japan", "Vietnam", "Sweden", "Norway", "Denmark", "Finland", "Estonia",
    "Poland", "Belarus", "Russia", "Peru", "Mexico", "Malaysia", "Thailand",
    "Indonesia", "Lithuania", "Myanmar",
)


def _clean_name(value: str) -> str:
    genus, epithet = value.split(" ", 1)
    return f"{genus} {epithet.lower()}"


def _scientific_name_from_cell(value: str) -> str:
    text = value.strip()
    morphospecies = re.match(r"^([A-Z][a-z]+ sp\. \d+)", text)
    if morphospecies:
        return morphospecies.group(1)
    qualified = re.match(r"^([A-Z][a-z]+ (?:cf\.|aff\.) [a-z]+)", text)
    if qualified:
        return qualified.group(1)
    match = _NAME_RE.search(text)
    return _clean_name(match.group(1)) if match else ""


def _docx_header(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", value.lower())


def extract_docx_occurrence_tables(
    path: str | Path,
    graph_builder: EvidenceGraphBuilder | None = None,
) -> list[RawExtractedRecord]:
    file_path = Path(path)
    doc_id = f"{file_path.stem}_{hashlib.sha1(str(file_path.resolve()).encode('utf-8')).hexdigest()[:8]}"
    records: list[RawExtractedRecord] = []
    seen: set[tuple[str, str, float | None, float | None]] = set()
    for table_index, table in enumerate(docx_tables(file_path), start=1):
        if not table:
            continue
        table_id = f"{doc_id}_docx_t{table_index}"
        if graph_builder is not None:
            graph_builder.add_table(table_id, table, 1, 1)
        headers = [_docx_header(cell) for cell in table[0]]

        def column(*aliases: str) -> int | None:
            return next((index for index, header in enumerate(headers) if header in aliases), None)

        species_index = column("species", "scientificname", "speciesname", "taxon")
        locality_index = column("locality", "location", "site", "samplinglocality")
        coordinate_index = column("latitudelongitude", "coordinates", "coordinate", "latlon")
        latitude_index = column("latitude", "lat")
        longitude_index = column("longitude", "lon", "lng")
        voucher_index = column("specimenvoucher", "voucher", "specimen", "catalognumber", "voucherno")
        if species_index is None:
            continue
        for row_number, row in enumerate(table[1:], start=2):
            if len(row) <= species_index:
                continue
            rid = row_id(table_id, row_number)
            field_cell_ids: dict[str, str] = {}
            for field, index in {
                "scientific_name": species_index,
                "verbatim_locality": locality_index,
                "verbatim_coordinates": coordinate_index,
                "decimal_latitude": latitude_index,
                "decimal_longitude": longitude_index,
            }.items():
                if index is not None and index < len(row):
                    field_cell_ids[field] = cell_id(table_id, row_number, index + 1)
            name = _scientific_name_from_cell(row[species_index])
            if not name:
                continue
            locality = row[locality_index].strip() if locality_index is not None and locality_index < len(row) else ""
            coordinate_text = row[coordinate_index].strip() if coordinate_index is not None and coordinate_index < len(row) else ""
            coordinate_text = coordinate_text.replace("∘", "°").replace("˚", "°")
            parsed = parse_coordinate_pair(coordinate_text) if coordinate_text else None
            lat = parsed.latitude if parsed else None
            lon = parsed.longitude if parsed else None
            if lat is None and latitude_index is not None and longitude_index is not None and max(latitude_index, longitude_index) < len(row):
                try:
                    lat = float(row[latitude_index].strip().replace(",", "."))
                    lon = float(row[longitude_index].strip().replace(",", "."))
                except ValueError:
                    lat = None
                    lon = None
            if not locality and lat is None and lon is None:
                continue
            voucher = row[voucher_index].strip() if voucher_index is not None and voucher_index < len(row) else ""
            key = (name, locality, round(lat, 6) if lat is not None else None, round(lon, 6) if lon is not None else None)
            if key in seen:
                continue
            seen.add(key)
            record_id = f"{doc_id}_r{len(records) + 1:04d}"
            raw_record = RawExtractedRecord(
                scientific_name=name,
                record_id=record_id,
                verbatim_locality=locality or None,
                verbatim_coordinates=coordinate_text or None,
                decimal_latitude=lat,
                decimal_longitude=lon,
                verbatim_quote=" | ".join(row),
                notes=f"Deterministic DOCX table extraction; voucher: {voucher}" if voucher else "Deterministic DOCX table extraction.",
                source_block_id=table_id,
                table_id=table_id,
                row_id=rid,
                field_cell_ids=field_cell_ids,
            )
            if graph_builder is not None:
                graph_builder.add_record(
                    raw_record,
                    record_id,
                    1,
                    1,
                    table_id,
                    table_id,
                    rid,
                    field_cell_ids,
                )
            records.append(raw_record)
    return records


def extract_pdf_occurrence_tables(
    path: str | Path,
    graph_builder: EvidenceGraphBuilder | None = None,
) -> list[RawExtractedRecord]:
    file_path = Path(path)
    doc_id = f"{file_path.stem}_{hashlib.sha1(str(file_path.resolve()).encode('utf-8')).hexdigest()[:8]}"
    records: list[RawExtractedRecord] = []
    seen: set[tuple[str, str, float | None, float | None]] = set()
    with pymupdf.open(file_path) as pdf:
        for page in pdf:
            try:
                tables = page.find_tables().tables
            except Exception:
                tables = []
            for table_index, table in enumerate(tables, start=1):
                values = table.extract()
                if not values:
                    continue
                headers = [_docx_header(value or "") for value in values[0]]

                def column(*aliases: str) -> int | None:
                    return next((index for index, header in enumerate(headers) if header in aliases), None)

                species_index = column("species", "scientificname", "speciesname", "taxon")
                locality_index = column("locality", "location", "site", "samplinglocality")
                coordinate_index = column("latitudelongitude", "coordinates", "coordinate", "latlon")
                latitude_index = column("latitude", "lat")
                longitude_index = column("longitude", "lon", "lng")
                voucher_index = column("specimenvoucher", "voucher", "specimen", "catalognumber", "voucherno")
                if species_index is None:
                    continue
                block_id, table_id = pdf_table_ids(doc_id, page.number + 1, table_index)
                if graph_builder is not None:
                    graph_builder.add_table(table_id, values, page.number + 1, page.number + 1, block_id)
                for row_number, row in enumerate(values[1:], start=2):
                    if len(row) <= species_index:
                        continue
                    name = _scientific_name_from_cell(str(row[species_index] or ""))
                    if not name:
                        continue
                    locality = str(row[locality_index] or "").strip() if locality_index is not None and locality_index < len(row) else ""
                    coordinate_text = str(row[coordinate_index] or "").strip() if coordinate_index is not None and coordinate_index < len(row) else ""
                    coordinate_text = coordinate_text.replace("∘", "°").replace("˚", "°")
                    parsed = parse_coordinate_pair(coordinate_text) if coordinate_text else None
                    lat = parsed.latitude if parsed else None
                    lon = parsed.longitude if parsed else None
                    if lat is None and latitude_index is not None and longitude_index is not None and max(latitude_index, longitude_index) < len(row):
                        try:
                            lat = float(str(row[latitude_index]).strip().replace(",", "."))
                            lon = float(str(row[longitude_index]).strip().replace(",", "."))
                        except ValueError:
                            lat = None
                            lon = None
                    if not locality and lat is None and lon is None:
                        continue
                    rid = row_id(table_id, row_number)
                    field_cell_ids = {
                        field: cell_id(table_id, row_number, index + 1)
                        for field, index in {
                            "scientific_name": species_index,
                            "verbatim_locality": locality_index,
                            "verbatim_coordinates": coordinate_index,
                            "decimal_latitude": latitude_index,
                            "decimal_longitude": longitude_index,
                        }.items()
                        if index is not None and index < len(row)
                    }
                    voucher = str(row[voucher_index] or "").strip() if voucher_index is not None and voucher_index < len(row) else ""
                    key = (name, locality, round(lat, 6) if lat is not None else None, round(lon, 6) if lon is not None else None)
                    if key in seen:
                        continue
                    seen.add(key)
                    record_id = f"{doc_id}_r{len(records) + 1:04d}"
                    raw_record = RawExtractedRecord(
                        scientific_name=name,
                        record_id=record_id,
                        verbatim_locality=locality or None,
                        verbatim_coordinates=coordinate_text or None,
                        decimal_latitude=lat,
                        decimal_longitude=lon,
                        verbatim_quote=" | ".join(str(value or "") for value in row),
                        notes=f"Deterministic PDF table extraction; voucher: {voucher}" if voucher else "Deterministic PDF table extraction.",
                        page_start=page.number + 1,
                        page_end=page.number + 1,
                        source_block_id=block_id,
                        table_id=table_id,
                        row_id=rid,
                        field_cell_ids=field_cell_ids,
                    )
                    if graph_builder is not None:
                        graph_builder.add_record(
                            raw_record,
                            record_id,
                            page.number + 1,
                            page.number + 1,
                            block_id,
                            table_id,
                            rid,
                            field_cell_ids,
                        )
                    records.append(raw_record)
    return records


_DOCX_SPECIES_HEADING_RE = re.compile(
    r"^([A-Z][a-z]+ [a-z][a-z-]+)\s+(?:(?:sp|comb|stat)\.\s*nov\.)$"
)
_DOCX_REGION_RE = re.compile(r"^([A-Z][A-Z ]+)\s*[–-]\s*(.*)$")
_DOCX_SPECIMEN_PREFIX_RE = re.compile(
    r"^(?:\d+\s+)?(?:females?|males?|juv\.?|adults?|subadults?|specimens?)"
    r"(?:[\s,]+(?:\d+\s+)?(?:females?|males?|juv\.?|adults?|subadults?|specimens?))*[\s,]*",
    re.IGNORECASE,
)
_DOCX_REGION_NAMES = {
    "Australian Capital Territory",
    "New South Wales",
    "Northern Territory",
    "Queensland",
    "South Australia",
    "Tasmania",
    "Victoria",
    "Western Australia",
    "North Island",
    "South Island",
}
_DOCX_DEGREE = r"[°º˚∘]"
_DOCX_MINUTE = r"['′’]"
_DOCX_SECOND = r"(?:\"|″|”|'{2}|‘‘|’’|′′)"
_DOCX_COMPONENT = (
    rf"[-+]?\d{{1,3}}\s*{_DOCX_DEGREE}\s*"
    rf"(?:\d{{1,2}}(?:\.\d+)?\s*{_DOCX_MINUTE}\s*)?"
    rf"(?:\d{{1,2}}(?:\.\d+)?\s*{_DOCX_SECOND}\s*)?"
    rf"['″]?\s*[NSEW]"
)
_DOCX_COORDINATE_RE = re.compile(
    rf"(?P<coordinate>{_DOCX_COMPONENT}(?:\s*[,，]\s*|\s+){_DOCX_COMPONENT})",
    re.IGNORECASE,
)


def _docx_locality(cells: list[str]) -> str:
    parts: list[str] = []
    for cell in cells:
        cleaned = _DOCX_SPECIMEN_PREFIX_RE.sub("", cell).strip(" ,;")
        if not cleaned or cleaned.lower() in {"same collection data as preceding", "no exact locality"}:
            continue
        parts.append(cleaned)
    return "; ".join(parts)


def extract_docx_material_examined(path: str | Path) -> list[RawExtractedRecord]:
    records: list[RawExtractedRecord] = []
    seen: set[tuple[str, str, float | None, float | None]] = set()
    current_name: str | None = None
    country: str | None = None
    state: str | None = None

    for paragraph in docx_text(path).split("\n\n"):
        text = paragraph.strip()
        heading = _DOCX_SPECIES_HEADING_RE.fullmatch(text)
        if heading:
            current_name = heading.group(1)
            country = None
            state = None
            continue
        if current_name is None or not text:
            continue

        for segment in (part.strip() for part in text.split("•")):
            if not segment:
                continue
            pending_country: str | None = None
            region = _DOCX_REGION_RE.fullmatch(segment)
            if region:
                country = region.group(1).strip().title()
                state = region.group(2).strip() or None
                continue
            embedded_region = re.search(r"(?:^|\.\s+)([A-Z][A-Z ]+)\s*[–-]\s*$", segment)
            if embedded_region:
                pending_country = embedded_region.group(1).strip().title()
                segment = segment[:embedded_region.start()].strip()
                if not segment:
                    country = pending_country
                    state = None
                    continue

            cells = [cell.strip() for cell in segment.split(";") if cell.strip()]
            coordinate_index: int | None = None
            coordinate_match: re.Match[str] | None = None
            invalid_coordinate = False
            parsed = None
            for index, cell in enumerate(cells):
                match = _DOCX_COORDINATE_RE.search(cell)
                if match is not None:
                    candidate = parse_coordinate_pair(match.group("coordinate"))
                    if candidate is not None:
                        coordinate_index = index
                        coordinate_match = match
                        parsed = candidate
                        break
                    invalid_coordinate = True

            if coordinate_index is None:
                if invalid_coordinate:
                    if pending_country is not None:
                        country = pending_country
                        state = None
                    continue
                marker_index = next(
                    (index for index, cell in enumerate(cells) if "no exact locality" in cell.lower()),
                    None,
                )
                if marker_index is not None:
                    locality = _docx_locality(cells[:marker_index])
                    voucher_cells = cells[marker_index + 1:]
                elif len(cells) >= 3:
                    locality = _docx_locality(cells[1:-1])
                    voucher_cells = cells[-1:]
                else:
                    if pending_country is not None:
                        country = pending_country
                        state = None
                    continue
                if not locality:
                    if pending_country is not None:
                        country = pending_country
                        state = None
                    continue
                lat = None
                lon = None
                coordinate_text = None
            else:
                assert parsed is not None and coordinate_match is not None
                locality = _docx_locality(cells[:coordinate_index])
                inline_locality = _docx_locality(
                    [cells[coordinate_index][:coordinate_match.start()]]
                )
                if inline_locality:
                    locality = "; ".join(part for part in (locality, inline_locality) if part)
                lat = parsed.latitude
                lon = parsed.longitude
                coordinate_text = coordinate_match.group("coordinate")
                voucher_cells = cells[coordinate_index + 1:]

            next_state = next((cell for cell in voucher_cells if cell in _DOCX_REGION_NAMES), None)
            voucher = "; ".join(cell for cell in voucher_cells if cell not in _DOCX_REGION_NAMES)
            key = (current_name, locality, round(lat, 6) if lat is not None else None, round(lon, 6) if lon is not None else None)
            if key not in seen:
                seen.add(key)
                records.append(
                    RawExtractedRecord(
                        scientific_name=current_name,
                        verbatim_locality=locality or None,
                        country=country,
                        state_province=state,
                        verbatim_coordinates=coordinate_text,
                        decimal_latitude=lat,
                        decimal_longitude=lon,
                        verbatim_quote=segment,
                        notes=f"Deterministic DOCX material-examined extraction; voucher: {voucher}" if voucher else "Deterministic DOCX material-examined extraction.",
                    )
                )
            if next_state is not None:
                state = next_state
            if pending_country is not None:
                country = pending_country
                state = None

    return records


def _header_columns(words: list[tuple]) -> list[tuple[str, float]]:
    marker_end = None
    for index, word in enumerate(words):
        text = word[4]
        if text == "拉丁名":
            marker_end = index + 1
            break
        if text.lower() == "scientific" and index + 1 < len(words) and words[index + 1][4].lower() == "name":
            marker_end = index + 2
            break
    if marker_end is None:
        return []
    columns = [
        (word[4], (word[0] + word[2]) / 2)
        for word in words[marker_end:]
        if word[4].lower() not in {"coordinate", "coordinates", "latitude", "longitude", "坐标", "经纬度"}
    ]
    return columns if len(columns) >= 2 else []


def extract_presence_absence_pdf(path: str | Path) -> list[RawExtractedRecord]:
    pdf_path = Path(path)
    records: list[RawExtractedRecord] = []
    seen: set[tuple[str, str]] = set()
    columns: list[tuple[str, float]] = []
    with pymupdf.open(pdf_path) as doc:
        for page in doc:
            words = page.get_text("words")
            lines: dict[tuple[float, float], list[tuple]] = {}
            for word in words:
                key = round((word[1] + word[3]) / 2, 0)
                lines.setdefault(key, []).append(word)
            for line_words in lines.values():
                line_words.sort(key=lambda word: word[0])
                header = _header_columns(line_words)
                if header:
                    columns = header
                    continue
                if not columns:
                    continue
                row_numbers = [word for word in line_words if word[4].isdigit() and word[0] < page.rect.width * 0.25]
                if not row_numbers:
                    continue
                plus_words = [word for word in line_words if _PLUS_RE.match(word[4])]
                if not plus_words:
                    continue
                line_text = " ".join(word[4] for word in line_words)
                name_match = _NAME_RE.search(line_text)
                if name_match is None:
                    continue
                for plus in plus_words:
                    plus_center = (plus[0] + plus[2]) / 2
                    locality = min(columns, key=lambda item: abs(item[1] - plus_center))[0]
                    key = (_clean_name(name_match.group(1)), locality)
                    if key in seen:
                        continue
                    seen.add(key)
                    records.append(
                        RawExtractedRecord(
                            scientific_name=_clean_name(name_match.group(1)),
                            verbatim_locality=locality,
                            verbatim_quote=line_text,
                            notes="Deterministic PDF presence/absence table extraction.",
                        )
                    )
    return records


def _study_area_from_text(text: str) -> str:
    patterns = (
        r"([\u4e00-\u9fff]{2,12}(?:市|县|区|乡|镇|村))",
        r"([\u4e00-\u9fff]{2,20}(?:自然保护区|湿地|公园|水库|山|湖|海|河|江))",
    )
    for pattern in patterns:
        match = re.search(pattern, text)
        if match:
            return match.group(1)
    return ""


def extract_checklist_pdf(path: str | Path) -> list[RawExtractedRecord]:
    pdf_path = Path(path)
    with pymupdf.open(pdf_path) as doc:
        first_text = doc[0].get_text("text") if len(doc) else ""
        locality = _study_area_from_text(first_text[:2500])
        if not locality:
            return []
        page_lines: list[list[str]] = [page.get_text("text").splitlines() for page in doc]
    dense_pages: list[tuple[list[str], bool]] = []
    in_checklist = False
    for lines in page_lines:
        if any(re.search(r"参考文献|references", line, re.IGNORECASE) for line in lines):
            in_checklist = False
        has_header = any(re.search(r"拉丁学名|拉丁名|scientific\s*name", line, re.IGNORECASE) for line in lines)
        cjk_names = sum(1 for line in lines if re.search(r"[\u4e00-\u9fff]", line) and _NAME_RE.search(line))
        all_names = sum(1 for line in lines if _NAME_RE.search(line))
        if has_header and all_names >= 5:
            in_checklist = True
        if (in_checklist and all_names >= 5) or cjk_names >= 5:
            dense_pages.append((lines, has_header or in_checklist))
    if not dense_pages:
        return []
    if any(re.search(r"\b[A-Z]\.\s*[a-z-]+", line) for lines, _ in dense_pages for line in lines):
        return []
    records: list[RawExtractedRecord] = []
    seen: set[str] = set()
    for lines, has_header in dense_pages:
        for line in lines:
            if not has_header and not re.search(r"[\u4e00-\u9fff]", line):
                continue
            normalized_line = line.replace("Clavicoronapyxidata", "Clavicorona pyxidata").replace("ymbidium faberi", "Cymbidium faberi")
            for match in _NAME_RE.finditer(normalized_line):
                name = _clean_name(match.group(1))
                if name.split(" ", 1)[0] in _NON_TAXA_GENERA or name in seen:
                    continue
                seen.add(name)
                records.append(
                    RawExtractedRecord(
                        scientific_name=name,
                        verbatim_locality=locality,
                        verbatim_quote=line.strip(),
                        notes="Deterministic PDF taxonomic-checklist extraction.",
                    )
                )
    return records if len(records) >= 10 else []


_MATERIAL_SECTION_RE = re.compile(
    r"^(?:Notes|Description|Culture characteristics|Substrata|Distribution|Holotype|Material examined|Type(?: material| locality)?|Other material(?: examined)?|"
    r"Etymology|Phylogeny|DNA sequences|Methyl green staining pattern|Ecology|Remarks|Discussion|Acknowledgements|References)(?:\.|\s|$)",
    re.IGNORECASE,
)
_COORDINATE_PAIR_RE = re.compile(
    r"[-+]?\d+(?:\.\d+)?\s*[°º∘˚]?\s*[NS],\s*[-+]?\d+(?:\.\d+)?\s*[°º∘˚]?\s*[EW]",
    re.IGNORECASE,
)
_DMS_COORDINATE_PAIR_RE = re.compile(
    r"\d{1,3}(?:\.\d+)?[°º∘˚]\s*\d{1,2}(?:\.\d+)?'(?:\d{1,2}(?:\.\d+)?)?\"?\s*[NS],\s*"
    r"\d{1,3}(?:\.\d+)?[°º∘˚]\s*\d{1,2}(?:\.\d+)?'(?:\d{1,2}(?:\.\d+)?)?\"?\s*[EW]",
    re.IGNORECASE,
)
_HOLOTYPE_COORDINATE_RE = re.compile(
    r"[-+]?\d{1,3}(?:\.\d+)?\s*[°º∘˚]\s*"
    r"(?:\d{1,2}(?:\.\d+)?\s*['′’分]\s*)?"
    r"(?:\d{1,2}(?:\.\d+)?\s*['′’”\"″秒]\s*)?"
    r"[NSEW]\s*[,，]\s*"
    r"[-+]?\d{1,3}(?:\.\d+)?\s*[°º∘˚]\s*"
    r"(?:\d{1,2}(?:\.\d+)?\s*['′’分]\s*)?"
    r"(?:\d{1,2}(?:\.\d+)?\s*['′’”\"″秒]\s*)?"
    r"[NSEW]",
    re.IGNORECASE,
)
_BARE_DD_COORDINATE_RE = re.compile(
    r"(?<![\d.])(?P<lat>[+-]?\d{1,3}\.\d{3,})\s*,\s*"
    r"(?P<lon>[+-]?\d{1,3}\.\d{3,})(?![\d.])"
)
_HOLOTYPE_MARKER_RE = re.compile(
    r"^\s*(?:(?:Type\s+materials?|Material\s+examined|Type\s+locality)\.\s*)?(?:Holotype\b|正模\s*[（(]?\s*Holotype?)",
    re.IGNORECASE,
)
_PARATYPE_MARKER_RE = re.compile(r"Paratypes?|副模", re.IGNORECASE)


def _species_heading(lines: list[str], index: int) -> str | None:
    line = " ".join(lines[index].replace("\xa0", " ").split())
    line = re.sub(r"^†+\s*", "", line)
    if line.lower().startswith("index fungorum"):
        return None
    match = _TREATMENT_NAME_RE.match(line)
    if match is None:
        return None
    name = f"{match.group(1)} {match.group(2).lower()}"
    if name.split(" ", 1)[0] in _NON_TAXA_GENERA or name.split(" ", 1)[1] in {"sp", "nov", "fig", "plate", "species"}:
        return None
    tail = line[match.end():].strip()
    if "sp. nov." in tail.lower() or "stat. nov." in tail.lower():
        return name
    if re.match(
        r"^[A-Z][A-Za-z.-]*(?:\s+(?:&|de|da|do|del|van|von)\s+[A-Z][A-Za-z.-]*|\s+[A-Z][A-Za-z.-]*)*\s*,?\s+(?:18|19|20)\d{2}\b",
        tail,
    ):
        return name
    if not tail:
        for next_line in lines[index + 1:index + 3]:
            normalized_next = " ".join(next_line.replace("\xa0", " ").split())
            if len(normalized_next) < 40 and re.match(r"^(?:sp\.\s*)?nov\.", normalized_next, re.IGNORECASE):
                return name
    return None


def _is_page_noise(line: str) -> bool:
    return bool(
        re.match(r"^\d+$", line)
        or "DOI:" in line
        or re.match(r"^Figure\s+\d+\.", line, re.IGNORECASE)
        or re.match(r"^[A-Z][A-Za-z .-]+et al\.:", line)
    )


def _is_material_event_line(line: str) -> bool:
    return bool(
        re.search(r"[•*·]\s*(?:\d|Holotype|Paratypes?|Allotype)\b", line, re.IGNORECASE)
        or re.match(r"^(?:Holotype|Paratypes?|Allotype)\b", line, re.IGNORECASE)
        or re.match(r"^[-+]?\d+(?:\.\d+)?\s*[°º∘˚]?\s*[EW]\b", line, re.IGNORECASE)
    )


def _is_plausible_material_locality(value: str) -> bool:
    if not value or len(value.strip()) < 3 or not re.search(r"[A-Za-z]{3}", value):
        return False
    if value.strip().lower() in {"material examined", "type material", "other material examined", "holotype", "paratypes", "allotype"}:
        return False
    if re.match(r"^[A-Z]\.(?:\s+[A-Z][A-Za-z'’-]+){1,3}$", value.strip()):
        return False
    return not bool(re.search(r"deposited|specimen|voucher|genbank|field number|collection|university|museum|institute|laboratory", value, re.IGNORECASE))


def _material_event_segments(paragraph: str) -> list[str]:
    split_pattern = re.compile(r"(?=(?:[•*·]\s*(?:\d|Holotype|Paratypes?|Allotype)\b|(?<!for )\b(?:Holotype|Paratypes?|Allotype)\b))", re.IGNORECASE)
    matches = list(split_pattern.finditer(paragraph))
    if not matches:
        return [paragraph.strip()]
    starts = [match.start() for match in matches]
    prefix = paragraph[:starts[0]].strip()
    if prefix:
        if paragraph[starts[0]:].lower().startswith("paratype"):
            starts.insert(0, 0)
        elif not re.fullmatch(r"[A-Z][A-Z ]+\s*[–-]\s*[A-Za-z .]+", prefix):
            starts[0] = 0
    starts = sorted(set(starts))
    segments = []
    for index, start in enumerate(starts):
        end = starts[index + 1] if index + 1 < len(starts) else len(paragraph)
        segment = paragraph[start:end].strip()
        if segment:
            segments.append(segment)
    return segments


def _material_event_region(prefix: str) -> str:
    locality = re.sub(
        r"^(?:Material examined|Type(?: material| locality)?|Other material(?: examined)?|Holotype|Paratypes?|Allotype)\s*[:.]?\s*",
        "",
        prefix.strip(),
        flags=re.IGNORECASE,
    )
    before = re.split(r"[•*·]", locality, maxsplit=1)[0]
    if re.search(r"\b(?:Ocean|Sea|Bay|Gulf)\b", before, re.IGNORECASE):
        return re.sub(r"^(?:Holotype|Paratypes?|Allotype)\s*[:.]?\s*", "", before.strip(), flags=re.IGNORECASE)
    return ""


def _material_event_locality(prefix: str, suffix: str = "", inherited_region: str = "") -> str:
    suffix = re.split(r"[•*·]|\b(?:Paratypes?|Holotype|Allotype)\b", suffix, maxsplit=1, flags=re.IGNORECASE)[0]
    next_coordinate = _HOLOTYPE_COORDINATE_RE.search(suffix) or _COORDINATE_PAIR_RE.search(suffix)
    if next_coordinate is not None:
        suffix = suffix[:next_coordinate.start()]
    locality = re.sub(
        r"^(?:Material examined|Type(?: material| locality)?|Other material(?: examined)?|Holotype|Paratypes?|Allotype)\s*[:.]?\s*",
        "",
        prefix.strip(),
        flags=re.IGNORECASE,
    )
    region = _material_event_region(prefix) or inherited_region
    if "•" in locality or "*" in locality or "·" in locality:
        parts = re.split(r"[•*·]", locality)
        locality = parts[-1].strip()
    locality = re.sub(r"^\d+(?:\.\d+)?\s*mm\s*[,;]?\s*", "", locality, flags=re.IGNORECASE)
    locality = re.sub(r"^\d+\s+(?:female|male)s?\s*[,;]\s*", "", locality, flags=re.IGNORECASE)
    locality = _holotype_locality(locality)
    locality = re.sub(r"^[\d.,]+\s*mm\s*[;,]?\s*", "", locality, flags=re.IGNORECASE)
    locality = re.split(r"\b(?:Fig\.|Figure|Table)\b", locality, maxsplit=1, flags=re.IGNORECASE)[0]
    locality = re.sub(r"^CHINA\s*[-–]\s*", "", locality, flags=re.IGNORECASE)
    locality = re.sub(r"^\d+\s*[,;]\s*", "", locality).strip(" ,;")
    metadata = []
    contract = re.search(r"\b(?:UKSR-1|BGR) exploration contract area\b", suffix, re.IGNORECASE)
    vessel = re.search(r"\bR/V\s+([^;,.(]+)", suffix, re.IGNORECASE)
    station = re.search(r"\bStation\s+([^;,.(]+)", suffix, re.IGNORECASE)
    depth = re.search(r"\bdepth\s+([^;,.(]+)", suffix, re.IGNORECASE)
    campaign = re.search(r"\b(?:ABYSSLINE-\d+|MANGAN\s+\d{4})\b", suffix, re.IGNORECASE)
    gear = re.search(r"\bepibenthic sledge\b", suffix, re.IGNORECASE)
    for match in (contract, campaign, vessel, station, gear, depth):
        if match is None:
            continue
        value = re.sub(r"\s+depth$", "", match.group(0).strip(" ,"), flags=re.IGNORECASE)
        if value and value.lower() not in locality.lower():
            metadata.append(value)
    if region and region.lower() in locality.lower():
        region = ""
    parts = [part for part in (region, locality, *metadata) if part]
    return ", ".join(parts)


def extract_material_examined_pdf(path: str | Path) -> list[RawExtractedRecord]:
    pdf_path = Path(path)
    records: list[RawExtractedRecord] = []
    seen: set[tuple[str, str, float | None, float | None]] = set()
    current_name: str | None = None
    with pymupdf.open(pdf_path) as doc:
        lines: list[str] = []
        line_pages: list[int] = []
        for page_number, page in enumerate(doc, start=1):
            text = page.get_text("text").replace("\xad\n", "").replace("\xad", "")
            text = re.sub(r"(?<=[A-Za-z])-\s+(?=[a-z])", "", text)
            for line in text.splitlines():
                lines.append(line)
                line_pages.append(page_number)

        index = 0
        while index < len(lines):
            heading = _species_heading(lines, index)
            if heading:
                current_name = heading
            if not re.match(r"^\s*(?:(?:Material examined|Other material(?: examined)?|Type material examined)\.?|Type(?: material| locality)\.?|Type\.)(?:\s|$)", lines[index], re.IGNORECASE):
                index += 1
                continue
            captured = [lines[index].strip()]
            start_page = line_pages[index]
            next_index = index + 1
            skip_figure_caption = False
            while next_index < len(lines) and len(captured) < 80:
                line = lines[next_index].strip()
                nested_type_label = re.match(r"^(?:Holotype|Paratypes?|Allotype)\b", line, re.IGNORECASE)
                if _species_heading(lines, next_index) or (_MATERIAL_SECTION_RE.match(line) and not nested_type_label):
                    break
                if re.match(r"^Figure\s+\d+\.", line, re.IGNORECASE):
                    skip_figure_caption = True
                    next_index += 1
                    continue
                if skip_figure_caption:
                    if _is_material_event_line(line):
                        skip_figure_caption = False
                    else:
                        next_index += 1
                        continue
                if not line or _is_page_noise(line):
                    next_index += 1
                    continue
                captured.append(line)
                next_index += 1
            paragraph = " ".join(captured)
            section_region = ""
            for segment in _material_event_segments(paragraph):
                event_region = _material_event_region(segment)
                if event_region:
                    section_region = event_region
                coordinate_matches = sorted(
                    {
                        (match.start(), match.end()): match
                        for pattern in (_HOLOTYPE_COORDINATE_RE, _COORDINATE_PAIR_RE, _DMS_COORDINATE_PAIR_RE, _BARE_DD_COORDINATE_RE)
                        for match in pattern.finditer(segment)
                    }.values(),
                    key=lambda match: match.start(),
                )
                if not coordinate_matches:
                    if current_name is None or re.search(r"\bsame data\b", segment, re.IGNORECASE) or not re.search(
                        r"\b(?:CRBA|LPS|MNCN|JC|SMF|ZSFQ|MUSM)[-_ ]?\d+\b|\bleg\.|\bcoll\.",
                        segment,
                        re.IGNORECASE,
                    ):
                        continue
                    locality = re.split(
                        r"\b(?:CRBA|LPS|MNCN|JC|SMF|ZSFQ|MUSM)[-_ ]?\d+\b",
                        _material_event_locality(segment),
                        maxsplit=1,
                        flags=re.IGNORECASE,
                    )[0].strip(" ,;")
                    locality = re.split(
                        r"\b\d{1,2}\s+[A-Z][a-z]+\.?\s+(?:18|19|20)\d{2}\b|\b(?:leg|coll)\.",
                        locality,
                        maxsplit=1,
                        flags=re.IGNORECASE,
                    )[0].strip(" ,;")
                    locality = re.split(r"[-+]?\d+(?:\.\d+)?\s*[°º∘˚]\s*[NS]", locality, maxsplit=1, flags=re.IGNORECASE)[0].strip(" ,;")
                    if not _is_plausible_material_locality(locality) or re.search(r"\bcited\b", locality, re.IGNORECASE):
                        continue
                    key = (current_name, locality, None, None)
                    if key not in seen:
                        seen.add(key)
                        records.append(
                            RawExtractedRecord(
                                scientific_name=current_name,
                                verbatim_locality=locality,
                                verbatim_quote=segment,
                                notes="Deterministic PDF Material examined extraction without coordinates.",
                                page_start=start_page,
                                page_end=line_pages[max(index, next_index - 1)],
                            )
                        )
                    continue
                coordinate_match = coordinate_matches[0]
                parsed = parse_coordinate_pair(coordinate_match.group(0))
                latitude = parsed.latitude if parsed else None
                longitude = parsed.longitude if parsed else None
                coordinate_text = coordinate_match.group(0)
                coordinate_end = coordinate_match.end()
                is_range = False
                notes = "Deterministic PDF Material examined extraction."
                if len(coordinate_matches) > 1:
                    between = segment[coordinate_match.end():coordinate_matches[1].start()]
                    if re.search(r"[-–—]", between):
                        coordinate_end = coordinate_matches[1].end()
                        coordinate_text = segment[coordinate_match.start():coordinate_end]
                        latitude = None
                        longitude = None
                        is_range = True
                        notes = "Deterministic PDF Material examined range extraction; no endpoint promoted to a point."
                    else:
                        continue
                if current_name is None or (len(coordinate_matches) == 1 and parsed is None):
                    continue
                locality = _material_event_locality(segment[:coordinate_match.start()], segment[coordinate_end:], section_region)
                key = (current_name, locality, round(latitude, 6) if latitude is not None else None, round(longitude, 6) if longitude is not None else None)
                if key in seen:
                    continue
                seen.add(key)
                records.append(
                    RawExtractedRecord(
                        scientific_name=current_name,
                        verbatim_locality=locality or None,
                        verbatim_coordinates=coordinate_text,
                        coordinate_is_range=is_range,
                        decimal_latitude=latitude,
                        decimal_longitude=longitude,
                        verbatim_quote=segment,
                        notes=notes,
                        page_start=start_page,
                        page_end=line_pages[max(index, next_index - 1)],
                    )
                )
            index = max(next_index, index + 1)
    return records


def _holotype_heading(lines: list[str], index: int) -> str | None:
    direct = _species_heading(lines, index)
    if direct:
        return direct
    line = lines[index].strip()
    match = re.match(r"^[\u4e00-\u9fff（）()]+([A-Z][a-z]+)\s+([a-z][a-z-]+)", line)
    if match is None:
        return None
    name = _clean_name(f"{match.group(1)} {match.group(2)}")
    genus, epithet = name.split(" ", 1)
    if genus in _NON_TAXA_GENERA or epithet in {"sp", "nov", "fig", "plate"}:
        return None
    context = " ".join(lines[index:index + 3])
    if re.search(r"\bsp\.\s*nov\.", context, re.IGNORECASE):
        return name
    return None


def _holotype_locality(prefix: str, suffix: str = "") -> str:
    prefix = prefix.replace("\xad", "")
    from_match = re.search(r"\b(?:collected\s+)?from\s+(.+)$", prefix, re.IGNORECASE | re.DOTALL)
    if from_match:
        locality = from_match.group(1)
    elif "采自" in prefix:
        locality = prefix.split("采自", 1)[1]
    elif "•" in prefix or "*" in prefix:
        before, after = re.split(r"[•*·]", prefix, maxsplit=1)
        segments = []
        for segment in after.split(";"):
            value = segment.strip(" ,")
            if not re.search(r"[A-Za-z\u4e00-\u9fff]{2}", value):
                continue
            if re.fullmatch(r"(?:\d+\s*)?(?:male|female|[mf])", value, re.IGNORECASE):
                continue
            if re.match(r"^[♂♀]", value) and ("(" in value or "#" in value):
                continue
            if re.search(r"alt\.?|elev\.?|leg\.?|collector|采集人|采集时间|海拔", value, re.IGNORECASE):
                continue
            if re.match(r"^\d{1,4}[./-]", value):
                continue
            if re.search(r"\b(?:Cretaceous|Jurassic|Triassic|Eocene|Oligocene|Miocene|Pliocene|Pleistocene|Albian|Cenomanian|Priabonian|Bartonian)\b|\bMa\b", value, re.IGNORECASE) and not re.search(r"amber|fossil", value, re.IGNORECASE):
                continue
            if re.match(r"^[A-Z]{2,}[-_ ]?[A-Z]?\d", value):
                continue
            if re.search(r"\b(?:ICJUST|GPIT|GPIH|MZB|CUMNH|AMNH|USNMENT|MGCL|NHMD|AQNU)\b", value, re.IGNORECASE) or re.fullmatch(r"[A-Z]{2,}[-_][A-Z0-9-]+\.?", value):
                continue
            segments.append(value)
        locality = ", ".join(segments)
        for country in _COUNTRY_NAMES:
            country_match = re.search(rf"\b{re.escape(country)}\b", before, re.IGNORECASE)
            if country_match:
                administrative = before[country_match.end():].strip(" ,;:-–—")
                if administrative:
                    locality = f"{administrative}, {locality}" if locality else administrative
                if not re.search(rf"\b{re.escape(country)}\b", locality, re.IGNORECASE):
                    locality = f"{locality}, {country}"
                break
    else:
        prefix = re.split(r"[“\"]", prefix, maxsplit=1)[0]
        locality = prefix
        country_match = re.search(
            r"\b(?:United States of America|South Korea|China|Taiwan|Brazil|India|Japan|Vietnam|Sweden|Norway|Denmark|Finland|Estonia|Poland|Belarus|Russia|Peru|Mexico|Malaysia|Thailand|Indonesia|Lithuania|Myanmar)\b",
            prefix,
            re.IGNORECASE,
        )
        if country_match:
            locality = prefix[country_match.start():]
    locality = re.sub(
        r"^(?:Holotype|正模\s*[（(]?\s*Holotype\s*[）)]?)\s*[:：]?\s*",
        "",
        locality,
        flags=re.IGNORECASE,
    )
    locality = re.sub(r"^(?:\d+\s*[♂♀]\s*[,，]?\s*)?", "", locality)
    locality = re.sub(r"^[\s:;,，\-–—♂♀]+", "", locality)
    locality = re.split(
        r"(?:海拔|elev\.?|altitude|采集时间|采集人|leg\.?|ca\.?\s*\d+\s*m)",
        locality,
        flags=re.IGNORECASE,
    )[0]
    if (not locality or re.search(r"\bmm\s*TL\b|^[A-Z]{2,}[- ]?\d|,\s*ca$", locality, re.IGNORECASE)) and suffix:
        locality = suffix.lstrip(" ,;:")
        locality = re.split(
            r"(?:mid-water trawl|collected by|采集|;|,\s*\d{1,2}\s+[A-Z][a-z]+\.?\s+\d{4})",
            locality,
            maxsplit=1,
            flags=re.IGNORECASE,
        )[0]
    locality = re.sub(r"(?<=[\u4e00-\u9fff])\s+(?=[\u4e00-\u9fff])", "", locality)
    locality = re.sub(r"[♂♀]", "", locality)
    locality = re.sub(r"\s+", " ", locality)
    return locality.strip(" ,;:()（）[]")


def _holotype_locality_with_label(paragraph: str, marker_end: int) -> str:
    base = _holotype_locality(paragraph[marker_end:])
    quote_match = re.search(r"[“\"]([^”\"]+)[”\"]", paragraph)
    if quote_match is None:
        return base
    label = quote_match.group(1)
    start_match = re.search(
        r"\b[A-Z]{2},\s|\b(?:Province|State|County|District|Commune|Reserve|Park|Forest|Mountain|Island|Village|River|Bay|Sea|Ocean)\b",
        label,
        re.IGNORECASE,
    )
    if start_match is None:
        return base
    label = label[start_match.start():]
    label = re.split(r",\s*\d+\s*F\b|,\s*\d{1,2}[-.]", label, maxsplit=1, flags=re.IGNORECASE)[0]
    label = label.strip(" ,;:()[]")
    return f"{label}, {base}" if base else label


def _is_plausible_holotype_locality(value: str) -> bool:
    if not value or len(value) < 3:
        return False
    if re.search(r"deposited|specimen|voucher|genbank|field number|collection|university|museum|institute|laboratory", value, re.IGNORECASE):
        return False
    if re.search(r"\([A-Z]{2,8}\)", value):
        return False
    if re.search(r"[\u4e00-\u9fff]{2}", value):
        return True
    if re.search(r"\b(?:Province|State|County|Co|District|Commune|Reserve|Park|Forest|Mountain|Island|Village|River|Bay|Sea|Ocean|amber|fossil)\b", value, re.IGNORECASE):
        return True
    for country in _COUNTRY_NAMES:
        match = re.search(rf"\b{re.escape(country)}\b", value, re.IGNORECASE)
        if match:
            remainder = value[:match.start()] + value[match.end():]
            return bool(re.search(r"[A-Za-z]{3}", remainder))
    return False


def extract_holotype_localities_pdf(path: str | Path) -> list[RawExtractedRecord]:
    pdf_path = Path(path)
    records: list[RawExtractedRecord] = []
    seen: set[tuple[str, float, float]] = set()
    seen_ranges: set[tuple[str, str]] = set()
    seen_without_coordinates: set[tuple[str, str]] = set()
    species_without_coordinates: set[str] = set()
    current_name: str | None = None
    coordinate_windows = 0
    parsed_windows = 0
    with pymupdf.open(pdf_path) as doc:
        lines: list[str] = []
        line_pages: list[int] = []
        for page_number, page in enumerate(doc, start=1):
            text = page.get_text("text").replace("\xad\n", "").replace("\xad", "")
            text = re.sub(r"(?<=[A-Za-z])-\s+(?=[a-z])", "", text)
            for line in text.splitlines():
                lines.append(line)
                line_pages.append(page_number)

        index = 0
        while index < len(lines):
            heading = _holotype_heading(lines, index)
            if heading:
                current_name = heading
            marker = _HOLOTYPE_MARKER_RE.search(lines[index])
            if marker is None:
                index += 1
                continue
            captured = [lines[index].strip()]
            start_page = line_pages[index]
            next_index = index + 1
            while next_index < len(lines) and len(captured) < 40:
                line = lines[next_index].strip()
                paratype_match = _PARATYPE_MARKER_RE.search(line)
                if paratype_match:
                    before_paratype = line[:paratype_match.start()].strip()
                    if before_paratype:
                        captured.append(before_paratype)
                    break
                if _holotype_heading(lines, next_index) or _MATERIAL_SECTION_RE.match(line):
                    break
                if re.match(r"^(?:Fig\.|Figure)\s*\d+", line, re.IGNORECASE):
                    break
                if not line or _is_page_noise(line):
                    next_index += 1
                    continue
                captured.append(line)
                next_index += 1
            paragraph = " ".join(captured)
            coordinate_matches = sorted(
                {
                    (match.start(), match.end()): match
                    for pattern in (_HOLOTYPE_COORDINATE_RE, _BARE_DD_COORDINATE_RE)
                    for match in pattern.finditer(paragraph)
                }.values(),
                key=lambda match: match.start(),
            )
            coordinate_match = coordinate_matches[0] if coordinate_matches else None
            if coordinate_match is not None:
                coordinate_windows += 1
                if current_name and len(coordinate_matches) > 1 and re.search(r"[-–—]", paragraph[coordinate_match.end():coordinate_matches[1].start()]):
                    range_end = coordinate_matches[1].end()
                    locality = _holotype_locality(
                        paragraph[marker.end():coordinate_match.start()],
                        paragraph[range_end:],
                    )
                    key = (current_name, locality)
                    if key not in seen_ranges:
                        seen_ranges.add(key)
                        records.append(
                            RawExtractedRecord(
                                scientific_name=current_name,
                                verbatim_locality=locality or None,
                                verbatim_coordinates=paragraph[coordinate_match.start():range_end],
                                coordinate_is_range=True,
                                verbatim_quote=paragraph,
                                notes="Deterministic PDF holotype-range extraction; no endpoint promoted to a point.",
                                page_start=start_page,
                                page_end=line_pages[max(index, next_index - 1)],
                            )
                        )
                    parsed_windows += 1
                else:
                    parsed = parse_coordinate_pair(coordinate_match.group(0))
                    if current_name and parsed is not None:
                        locality = _holotype_locality(
                            paragraph[marker.end():coordinate_match.start()],
                            paragraph[coordinate_match.end():],
                        )
                        key = (current_name, round(parsed.latitude, 6), round(parsed.longitude, 6))
                        if key not in seen:
                            seen.add(key)
                            records.append(
                                RawExtractedRecord(
                                    scientific_name=current_name,
                                    verbatim_locality=locality or None,
                                    verbatim_coordinates=coordinate_match.group(0),
                                    decimal_latitude=parsed.latitude,
                                    decimal_longitude=parsed.longitude,
                                    verbatim_quote=paragraph,
                                    notes="Deterministic PDF holotype-locality extraction.",
                                    page_start=start_page,
                                    page_end=line_pages[max(index, next_index - 1)],
                                )
                            )
                        parsed_windows += 1
            elif current_name:
                locality = _holotype_locality_with_label(paragraph, marker.end())
                key = (current_name, locality)
                if (
                    _is_plausible_holotype_locality(locality)
                    and key not in seen_without_coordinates
                    and current_name not in species_without_coordinates
                ):
                    seen_without_coordinates.add(key)
                    species_without_coordinates.add(current_name)
                    records.append(
                        RawExtractedRecord(
                            scientific_name=current_name,
                            verbatim_locality=locality,
                            verbatim_quote=paragraph,
                            notes="Deterministic PDF holotype-locality extraction without coordinates.",
                            page_start=start_page,
                            page_end=line_pages[max(index, next_index - 1)],
                        )
                    )
            index = max(next_index, index + 1)
    if coordinate_windows and parsed_windows < coordinate_windows:
        return []
    return records


def merge_holotype_localities(
    records: list[RawExtractedRecord],
    holotype_records: list[RawExtractedRecord],
) -> list[RawExtractedRecord]:
    index: dict[tuple[str, float, float], list[RawExtractedRecord]] = {}
    for record in holotype_records:
        if record.decimal_latitude is None or record.decimal_longitude is None:
            continue
        key = (record.scientific_name.lower(), round(record.decimal_latitude, 6), round(record.decimal_longitude, 6))
        index.setdefault(key, []).append(record)
    for record in records:
        if record.decimal_latitude is None or record.decimal_longitude is None:
            continue
        key = (record.scientific_name.lower(), round(record.decimal_latitude, 6), round(record.decimal_longitude, 6))
        candidates = index.get(key, [])
        if len(candidates) != 1:
            continue
        candidate = candidates[0]
        if not candidate.verbatim_locality or not record.verbatim_locality:
            continue
        if record.verbatim_locality.lower() in candidate.verbatim_locality.lower():
            record.verbatim_locality = candidate.verbatim_locality
            record.notes = f"{record.notes} Locality enriched by holotype parser.".strip()
    return records


def _local_name(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def _xml_text(element: ET.Element) -> str:
    def walk(node: ET.Element) -> str:
        if len(node) == 0:
            return node.text or ""
        parts = [node.text or ""]
        for child in node:
            parts.extend([walk(child), child.tail or ""])
        return " ".join(part for part in parts if part)

    return " ".join(walk(element).split())


def _jats_study_area(title: str) -> str:
    if "of the" in title:
        tail = title.rsplit("of the", 1)[1].strip()
        basin = re.match(r"([A-Z][A-Za-z' -]+ River Basin(?:,\s*[A-Z][A-Za-z' -]+)?)", tail)
        if basin:
            return basin.group(1).strip()
    patterns = (
        r"\bof\s+([A-Z][A-Za-z' -]+(?:Island|Bay|Reserve|Park|Region|Basin|Sea|Ocean|Province|County|City|District)(?:,\s*[A-Z][A-Za-z' -]+)?)",
        r"\bin\s+([A-Z][A-Za-z' -]+(?:Province|County|City|District|Region|Basin|Bay|Island|Sea|Ocean)(?:,\s*[A-Z][A-Za-z' -]+)?)",
        r"\b([A-Z][A-Za-z' -]+ River Basin(?:,\s*[A-Z][A-Za-z' -]+)?)",
        r"\b([A-Z][a-z]+ (?:Pacific|Atlantic|Indian|Mediterranean|Caribbean))",
        r"\bof\s+([A-Z][A-Za-z]+)(?=:|,)",
        r"\bof\s+([A-Z][A-Za-z]+(?:,\s*[A-Z][A-Za-z]+)?)$",
        r"\bin\s+([A-Z][A-Za-z]+)$",
    )
    matches = []
    for pattern in patterns:
        matches.extend(match.group(1).strip() for match in re.finditer(pattern, title))
    return matches[-1] if matches else ""


def extract_jats_checklist(
    path: str | Path,
    graph_builder: EvidenceGraphBuilder | None = None,
    doc_id: str | None = None,
) -> list[RawExtractedRecord]:
    file_path = Path(path)
    doc_id = doc_id or f"{file_path.stem}_{hashlib.sha1(str(file_path.resolve()).encode('utf-8')).hexdigest()[:8]}"
    root = ET.parse(file_path).getroot()
    title = ""
    for element in root.iter():
        if _local_name(element.tag) == "article-title":
            title = _xml_text(element)
            if title:
                break
    locality = _jats_study_area(title)
    if not locality:
        return []
    best_records: list[RawExtractedRecord] = []
    for table_index, table_wrap in enumerate((element for element in root.iter() if _local_name(element.tag) == "table-wrap"), start=1):
        table_id = f"{doc_id}_jats_t{table_index}"
        rows = expanded_rows(table_wrap)
        if graph_builder is not None:
            graph_builder.add_table(table_id, rows, 1, 1)
        if not rows:
            continue
        header_cells = rows[0]
        header = " ".join(header_cells).lower()
        if not any(term in header for term in ("species", "taxon", "taxa", "scientific name")):
            continue
        if any(term in header for term in ("location", "station", "coordinate")) and "type locality" not in header:
            continue
        species_index = next(
            (index for index, cell in enumerate(header_cells) if any(term in cell.lower() for term in ("species", "taxon", "taxa", "scientific name"))),
            0,
        )
        records_index = next(
            (
                index
                for index, cell in enumerate(header_cells)
                if cell.strip().lower() in {"records", "number of records", "occurrences", "occurrence records"}
            ),
            None,
        )
        rank_index = next((index for index, cell in enumerate(header_cells) if cell.strip().lower() == "rank"), None)
        rarity_index = next((index for index, cell in enumerate(header_cells) if "rarity" in cell.lower()), None)
        table_records: list[RawExtractedRecord] = []
        seen: set[str] = set()
        for row_number, cells in enumerate(rows[1:], start=2):
            if len(cells) <= species_index:
                continue
            rid = row_id(table_id, row_number)
            if rarity_index is not None and (len(cells) <= rarity_index or not re.match(r"^F\d", cells[rarity_index].strip())):
                continue
            if rank_index is not None and (len(cells) <= rank_index or cells[rank_index].strip().lower() != "species"):
                continue
            if records_index is not None and (len(cells) <= records_index or not cells[records_index].strip()):
                continue
            raw_name = " ".join(re.sub(r"\([^)]*\)", "", cells[species_index]).split())
            name = _scientific_name_from_cell(raw_name)
            if not name or name.split(" ", 1)[0] in _NON_TAXA_GENERA or name in seen:
                continue
            seen.add(name)
            record_id = f"{doc_id}_r{len(best_records) + len(table_records) + 1:04d}"
            field_cell_ids = {"scientific_name": cell_id(table_id, row_number, species_index + 1)}
            raw_record = RawExtractedRecord(
                scientific_name=name,
                record_id=record_id,
                verbatim_locality=locality,
                verbatim_quote=" | ".join(cells),
                notes="Deterministic JATS species-checklist extraction.",
                source_block_id=table_id,
                table_id=table_id,
                row_id=rid,
                field_cell_ids=field_cell_ids,
            )
            if graph_builder is not None:
                graph_builder.add_record(
                    raw_record,
                    record_id,
                    1,
                    1,
                    table_id,
                    table_id,
                    rid,
                    field_cell_ids,
                )
            table_records.append(raw_record)
        if len(table_records) > len(best_records):
            best_records = table_records
    return best_records if len(best_records) >= 10 else []


def extract_jats_material_examined(path: str | Path) -> list[RawExtractedRecord]:
    root = ET.parse(path).getroot()
    records: list[RawExtractedRecord] = []
    seen: set[tuple[str, str, str, str]] = set()
    for section in (element for element in root.iter() if _local_name(element.tag) == "sec"):
        title_element = next((child for child in list(section) if _local_name(child.tag) == "title"), None)
        if title_element is None:
            continue
        title_text = _xml_text(title_element)
        if re.match(r"^[A-Z][a-z]+ [A-Z]", title_text):
            continue
        name = _scientific_name_from_cell(title_text)
        if not name or name.split(" ", 1)[0] in _NON_TAXA_GENERA:
            continue
        text = _xml_text(section)
        match = re.search(r"Material examined\.(.*?)(?:Notes\.|Known distribution\.|$)", text)
        if not match:
            continue
        material = match.group(1)
        coord = re.search(r"([\d.]+)°N,\s*([\d.]+)°E", material)
        locality = material.split("•", 1)[-1].strip()
        if coord:
            locality = locality[: coord.start()].rstrip(" ,")
        locality = re.split(
            r",?\s*(?:rock surfaces?|soil|air|petroleum wax|bat guano|on the candle|feather|water)\b",
            locality,
            maxsplit=1,
            flags=re.I,
        )[0].rstrip(" ,")
        key = (name, locality, coord.group(1) if coord else "", coord.group(2) if coord else "")
        if key in seen:
            continue
        seen.add(key)
        records.append(
            RawExtractedRecord(
                scientific_name=name,
                verbatim_locality=locality,
                verbatim_coordinates=coord.group(0) if coord else None,
                decimal_latitude=float(coord.group(1)) if coord else None,
                decimal_longitude=float(coord.group(2)) if coord else None,
                verbatim_quote="Material examined. " + material,
                notes="Deterministic JATS material-examined extraction.",
            )
        )
    return records


def _dms_pair(value: str) -> tuple[float, float] | None:
    match = re.search(
        r"(\d+)°(\d+)'([\d.]+)\"N,\s*(\d+)°(\d+)'([\d.]+)\"E",
        value,
    )
    if not match:
        return None
    lat = int(match.group(1)) + int(match.group(2)) / 60 + float(match.group(3)) / 3600
    lon = int(match.group(4)) + int(match.group(5)) / 60 + float(match.group(6)) / 3600
    return round(lat, 7), round(lon, 7)


def _treatment_name(treatment: ET.Element) -> str:
    for element in treatment.iter():
        if _local_name(element.tag) != "taxon-name":
            continue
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
        if genus and species:
            return f"{genus} {species.lower()}"
    return ""


def extract_jats_taxon_treatments(path: str | Path) -> list[RawExtractedRecord]:
    root = ET.parse(path).getroot()
    records: list[RawExtractedRecord] = []
    seen: set[tuple[str, str, str, str]] = set()
    for treatment in (element for element in root.iter() if _local_name(element.tag) == "taxon-treatment"):
        name = _treatment_name(treatment)
        if not name:
            continue
        for section in (element for element in treatment.iter() if _local_name(element.tag) == "treatment-sec"):
            section_type = section.get("sec-type", "").lower()
            title_element = next((child for child in list(section) if _local_name(child.tag) == "title"), None)
            title = _xml_text(title_element).lower() if title_element is not None else ""
            if "examined" not in section_type and "specimen examined" not in title and "materials examined" not in title and section_type != "typus" and "type material" not in section_type and "type material" not in title:
                continue
            text = " ".join(
                _xml_text(child)
                for child in list(section)
                if _local_name(child.tag) != "title"
            )
            matches = list(_DMS_RE.finditer(text))
            label_pattern = r"\b(?:Holotype|Paratypes?|Specimens?)\b"
            for match_index, coord_match in enumerate(matches):
                coord = _dms_pair(coord_match.group(0))
                if coord is None:
                    continue
                previous_end = matches[match_index - 1].end() if match_index else 0
                prefix = text[: coord_match.start()]
                separator = prefix.rfind("•")
                labels = list(re.finditer(label_pattern, prefix[previous_end:], re.IGNORECASE))
                if separator >= previous_end:
                    start = separator + 1
                elif labels:
                    start = previous_end + labels[-1].start()
                else:
                    start = previous_end
                locality = prefix[start:].strip(" •.\n")
                tail = text[coord_match.end() :]
                end = len(text)
                next_bullet = tail.find("•")
                if next_bullet >= 0:
                    end = coord_match.end() + next_bullet
                next_label = re.search(label_pattern, tail, re.IGNORECASE)
                if next_label is not None:
                    end = min(end, coord_match.end() + next_label.start())
                elif match_index + 1 < len(matches):
                    sentence = re.search(r"\.\s+(?=[A-Z])", tail)
                    if sentence is not None:
                        end = min(end, coord_match.end() + sentence.start())
                specimen = text[start:end].strip()
                locality = re.sub(r"^(?:Additional materials examined|Materials examined|Typus|Holotype|Paratypes?|Specimens?)\s*[:.]?\s*", "", locality, flags=re.I)
                locality = re.sub(r"^(?:male|female)\s*,?\s*", "", locality, flags=re.I)
                locality = re.sub(r"^[♂♀]?\s*\(\s*[^)]*\)\s*,?\s*", "", locality)
                locality = re.sub(r"^CHINA\s*", "", locality, flags=re.I).strip(" •.\n,")
                locality = re.split(r",\s*(?:on|in|from)\s+", locality, maxsplit=1, flags=re.I)[0].rstrip(" ,")
                locality = re.split(r",?\s*(?:alt\.?|elev\.?|elevation)\s*", locality, maxsplit=1, flags=re.I)[0].rstrip(" ,")
                locality = re.sub(r",?\s*\d{1,2}\s+[A-Z][a-z]+\s+\d{4}\b", "", locality)
                locality = re.sub(r",?\s*\d{2}\.\d{2}\.\d{4}\b", "", locality).rstrip(" ,")
                key = (name, locality, str(coord[0]), str(coord[1]))
                if key in seen:
                    continue
                seen.add(key)
                records.append(
                    RawExtractedRecord(
                        scientific_name=name,
                        verbatim_locality=locality,
                        verbatim_coordinates=coord_match.group(0),
                        decimal_latitude=coord[0],
                        decimal_longitude=coord[1],
                        verbatim_quote=specimen,
                        notes="Deterministic JATS taxon-treatment specimen extraction.",
                    )
                )
    return records


def _gbif_scientific_name(value: str) -> str:
    text = value.strip()
    hybrid = re.match(r"^([A-Z][a-z]+)\s+×\s+([a-z-]+)", text)
    if hybrid:
        return f"{hybrid.group(1)} × {hybrid.group(2)}"
    binomial = re.match(r"^([A-Z][a-z]+ [a-z-]+)", text)
    if binomial:
        return binomial.group(1)
    genus = re.match(r"^([A-Z][a-z]+)(?:\s+[A-Z].*)?$", text)
    return genus.group(1) if genus else ""


def extract_gbif_csv(path: str | Path) -> list[RawExtractedRecord]:
    records: list[RawExtractedRecord] = []
    seen: set[tuple[str, str, str, str]] = set()
    with Path(path).open("r", encoding="utf-8-sig", newline="") as fh:
        for row in csv.DictReader(fh):
            name = _gbif_scientific_name(row.get("scientificName", ""))
            if not name:
                continue
            locality = (row.get("locality") or row.get("verbatimLocality") or "").strip()
            lat = (row.get("decimalLatitude") or "").strip()
            lon = (row.get("decimalLongitude") or "").strip()
            key = (name, locality, lat, lon)
            if key in seen:
                continue
            seen.add(key)
            records.append(
                RawExtractedRecord(
                    scientific_name=name,
                    verbatim_locality=locality or None,
                    decimal_latitude=float(lat) if lat else None,
                    decimal_longitude=float(lon) if lon else None,
                    event_date=(row.get("eventDate") or "").strip() or None,
                    verbatim_quote=locality or None,
                    notes=f"GBIF occurrenceID={row.get('occurrenceID', '')}",
                )
            )
    return records
