"""Local catalogue and page-level tools for JATS studies with XLSX supplements."""
from __future__ import annotations

import hashlib
import re
import tempfile
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from pathlib import Path

import openpyxl
import pymupdf

from occsift.bundle import discover_bundle
from occsift.geo.coords import iter_coordinate_pairs
from occsift.table_xml import expanded_rows


def _text(node):
    return " ".join("".join(node.itertext()).split()) if node is not None else ""


def pairs(text):
    return [(c.latitude, c.longitude) for _, _, c in iter_coordinate_pairs(text)]


def _field(label):
    s = label.strip().lower()
    if s.startswith(("voucher", "specimen id", "catalogue no")):
        return "voucher"
    if s.startswith(("species", "taxon", "scientific name")):
        return "species"
    if s in ("locality", "site", "location"):
        return "locality"
    if s.startswith("lat") and "lon" in s:
        return "pair"
    if s.startswith(("latitude", "longitude")):
        return s[:3]
    return s


@dataclass
class Table:
    title: str
    label: str
    fields: list[str]
    rows: list[tuple[str, dict]]
    kind: str
    notes: tuple[str, ...] = ()


def _table(title, label, grid, prefix, transposed=False):
    for i, row in enumerate(grid[:10]):
        fields = [_field(v) for v in row]
        if "locality" not in fields:
            continue
        if "pair" in fields or {"lat", "lon"} <= set(fields):
            kind = "sites"
        elif {"species", "voucher"} <= set(fields):
            kind = "matrix" if transposed else "vouchers"
        else:
            continue
        key = "voucher" if kind != "sites" else "locality"
        rows = []
        notes = []
        for j, values in enumerate(grid[i + 1:], i + 2):
            if values and values[0] and len(set(values)) == 1:
                notes.append(values[0])
                continue
            item = dict(zip(fields, values))
            if item.get(key):
                ref = openpyxl.utils.get_column_letter(j) if transposed else str(j)
                rows.append((f"{prefix}!{ref}", item))
        if rows:
            return Table(title[:85], label, fields, rows, kind, tuple(notes))
    return None


def catalogue(path: Path):
    xml = path if path.suffix.lower() in (".jats", ".xml") else path.with_suffix(".xml")
    manifest = discover_bundle(xml)
    root = ET.parse(xml).getroot()
    ids = {p: f"p{i}" for i, p in enumerate(root.findall(".//body//p"), 1)}
    paragraphs = {key: _text(p) for p, key in ids.items()}
    treatments = {}
    for section in root.findall(".//body//{*}taxon-treatment"):
        name = section.find("./{*}nomenclature//{*}taxon-name")
        if name is not None:
            parts = [_text(el) for el in name.findall(".//{*}taxon-name-part")
                     if el.get("taxon-name-part-type") in ("genus", "species")]
            if len(parts) == 2 and all(parts):
                treatments.update({ids[p]: " ".join(parts) for p in section.iter("p") if p in ids})
    tables = {}
    sources = {xml.name: manifest.files[0].sha256}
    for i, elem in enumerate(root.findall(".//body//table-wrap"), 1):
        label = _text(elem.find("label")).rstrip(".") or f"Table {i}"
        key = f"T{i}"
        tables[key] = _table(_text(elem.find("caption")), label, expanded_rows(elem), key)
    for n, file in enumerate((f for f in manifest.files if f.suffix == ".xlsx"), 1):
        book = openpyxl.load_workbook(file.path, data_only=True)
        sources[Path(file.path).name] = file.sha256
        for sheet in book:
            grid = [["" if v is None else str(v).strip() for v in row] for row in sheet.values]
            # Only propagate labels over actual Excel merges, never over ordinary blanks.
            for cells in sheet.merged_cells.ranges:
                for r, c in cells.cells:
                    grid[r - 1][c - 1] = grid[cells.min_row - 1][cells.min_col - 1]
            key = f"X{n}:{sheet.title}"
            title = grid[0][0] if grid and grid[0] else ""
            tables[key] = (_table(title, sheet.title, grid, key) or
                           _table(title, sheet.title, list(zip(*grid)), key, True))
        book.close()
    pdf = xml.with_suffix(".pdf")
    if pdf.is_file():
        sources[pdf.name] = hashlib.sha256(pdf.read_bytes()).hexdigest()
    return dict(doi=_text(root.find(".//article-id[@pub-id-type='doi']")), sources=sources,
                paragraphs=paragraphs, treatments=treatments, tables={k: v for k, v in tables.items() if v},
                pdf=pdf if pdf.is_file() else None)


def site_rows(table):
    rows = []
    for ref, row in table.rows:
        raw = row.get("pair") or f"{row.get('lat', '')}, {row.get('lon', '')}"
        xy = pairs(raw)
        cited = any(n.startswith("*") and re.search(r"\bfrom\b.*\d{4}", n)
                    for n in table.notes) and row["locality"].endswith("*")
        rows.append(dict(ref=ref, number=next(iter(row.values())), locality=row["locality"], cited=cited,
                         coordinates=xy[0] if len(xy) == 1 else None))
    return rows


def verify_page(pdf, table, sites, mineru=None):
    """Find the single best table page locally. Never send an entire article as fallback."""
    coords = {s["coordinates"] for s in sites if s["coordinates"]}
    with pymupdf.open(pdf) as doc:
        candidates = []
        for p in doc:
            text = p.get_text()
            if re.search(r"\b" + re.escape(table.label) + r"\s*\.", text, re.I):
                candidates.append((len(set(pairs(text)) & coords), p.number, text))
        if not candidates or (len(candidates) > 1 and sorted(candidates)[-2][0] == max(candidates)[0]):
            return {"error": "no_unique_table_page"}
        count, page, text = max(candidates)
        result = dict(page=page + 1, pages=len(doc), target_pairs=len(coords), local_pairs=count)
        if mineru:
            with pymupdf.open() as sub, tempfile.TemporaryDirectory() as folder:
                sub.insert_pdf(doc, from_page=page, to_page=page, links=False, annots=False)
                path = Path(folder) / f"table-page-{page + 1}.pdf"
                sub.save(path, garbage=4, deflate=True, no_new_id=True)
                result["page_sha256"] = hashlib.sha256(path.read_bytes()).hexdigest()
                try:
                    parsed = mineru.parse_pdf(path)
                    text = "\n".join(b.text for b in parsed.blocks).replace("|", " ")
                    result["mineru_pairs"] = len(set(pairs(text)) & coords)
                except Exception as exc:
                    status = getattr(getattr(exc, "response", None), "status_code", None)
                    result["mineru_error"] = f"HTTP {status}" if status else type(exc).__name__
        found = set(pairs(text))
        result["unchecked"] = [s["ref"] for s in sites if s["coordinates"] not in found]
        return result
