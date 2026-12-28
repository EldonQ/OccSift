"""Heterogeneous spreadsheet/CSV ingestion (.xlsx, .xls, .csv) with hybrid deterministic + optional LLM column mapping."""

from __future__ import annotations

import hashlib
import json
import math
import re
from pathlib import Path
from typing import Optional

import pandas as pd

from occsift.config import OccSiftConfig
from occsift.pipeline.extractor import _strip_json_fences
from occsift.geo.coords import parse_coordinate_pair
from occsift.geo.geocoder import BaseGeocoder
from occsift.llm.base import BaseLLMClient
from occsift.llm.clients import MockLLMClient
from occsift.pipeline.merging import consolidate_records
from occsift.postprocess.qc import run_qc
from occsift.schemas import CoordinateSource, EvidenceSpan, OccurrenceRecord
from occsift.parsers.table_ids import cell_id, row_id

TABULAR_SUFFIXES = {".xlsx", ".xls", ".csv"}

_ALIAS_MAP: dict[str, set[str]] = {
    "scientific_name": {
        "scientificname",
        "scientific_name",
        "species-latin",
        "species_latin",
        "latin_name",
        "latinname",
        "taxon",
        "species",
        "binomial",
        "学名",
        "拉丁学名",
        "物种学名",
        "拉丁名",
    },
    "vernacular_name": {
        "vernacularname",
        "vernacular_name",
        "species-chinese",
        "species_chinese",
        "chinese_name",
        "common_name",
        "中文名",
        "物种名称",
        "物种",
        "俗名",
        "名称",
    },
    "decimal_latitude": {
        "decimallatitude",
        "decimal_latitude",
        "latitude",
        "lat",
        "纬度",
        "北纬",
    },
    "decimal_longitude": {
        "decimallongitude",
        "decimal_longitude",
        "longitude",
        "lon",
        "lng",
        "long",
        "经度",
        "东经",
    },
    "verbatim_coordinates": {
        "verbatimcoordinates",
        "verbatim_coordinates",
        "coordinates",
        "coord",
        "coords",
        "经纬度",
        "坐标",
    },
    "verbatim_locality": {
        "verbatimlocality",
        "verbatim_locality",
        "name of point",
        "name_of_point",
        "locality",
        "site",
        "station",
        "location",
        "sampling site",
        "采样点",
        "点位名称",
        "样点名称",
        "地点",
        "采集地",
    },
    "country": {"country", "国家"},
    "state_province": {"stateprovince", "state_province", "province", "state", "region", "省份", "省", "流域"},
    "event_date": {
        "eventdate",
        "event_date",
        "sampling date",
        "sampling_date",
        "date",
        "collection_date",
        "采样日期",
        "调查时间",
        "日期",
        "时间",
    },
    "elevation_m": {"elevation", "elevation_m", "altitude", "minimumelevationinmeters", "海拔"},
    "depth_m": {"depth", "depth_m", "minimumdepthinmeters", "水深", "深度"},
}


def _norm_header(name: object) -> str:
    collapsed = re.sub(r"\s+", " ", str(name).replace("\n", " ").replace("\r", " ")).strip().lower()
    return collapsed


def _deterministic_column_map(columns: list[str]) -> dict[str, str]:
    mapping: dict[str, str] = {}
    norm_to_orig = {_norm_header(c): c for c in columns}
    for field, aliases in _ALIAS_MAP.items():
        for alias in aliases:
            if alias in norm_to_orig:
                mapping[field] = norm_to_orig[alias]
                break
    return mapping


def _llm_infer_column_map(
    columns: list[str],
    sample_rows: list[dict[str, object]],
    llm_client: BaseLLMClient,
) -> dict[str, str]:
    sys_prompt = (
        "You map spreadsheet column headers to canonical biodiversity fields. "
        "Return ONLY JSON mapping canonical field names "
        "(scientific_name, vernacular_name, decimal_latitude, decimal_longitude, "
        "verbatim_coordinates, verbatim_locality, country, state_province, event_date, "
        "elevation_m, depth_m) to exact input column names or null."
    )
    user_prompt = (
        f"Columns: {json.dumps(columns, ensure_ascii=False)}\n"
        f"Sample rows: {json.dumps(sample_rows, ensure_ascii=False, default=str)}\n"
        "Return JSON object only."
    )
    try:
        raw = llm_client.complete_json(sys_prompt, user_prompt)
        parsed = json.loads(_strip_json_fences(raw))
        if not isinstance(parsed, dict):
            return {}
        col_set = set(columns)
        return {
            k: v
            for k, v in parsed.items()
            if k in _ALIAS_MAP and isinstance(v, str) and v in col_set
        }
    except Exception:
        return {}


def _clean_cell(val: object) -> Optional[str]:
    if val is None:
        return None
    if isinstance(val, float) and math.isnan(val):
        return None
    text = str(val).strip()
    if not text or text.lower() in {"nan", "none", "null", "na"}:
        return None
    return text


def _parse_float(val: object) -> Optional[float]:
    cleaned = _clean_cell(val)
    if cleaned is None:
        return None
    try:
        num = float(cleaned)
        if math.isnan(num) or math.isinf(num):
            return None
        return num
    except ValueError:
        return None


def _normalize_date(val: object) -> Optional[str]:
    cleaned = _clean_cell(val)
    if cleaned is None:
        return None
    # Handle numeric YYYYMMDD or YYYYMMDD.0 common in Excel survey sheets
    m_num = re.fullmatch(r"(\d{4})(\d{2})(\d{2})(?:\.0+)?", cleaned)
    if m_num:
        return f"{m_num.group(1)}-{m_num.group(2)}-{m_num.group(3)}"
    return cleaned


def _read_tabular_sheets(file_path: Path) -> list[tuple[str, pd.DataFrame]]:
    suffix = file_path.suffix.lower()
    if suffix == ".csv":
        for enc in ("utf-8-sig", "utf-8", "gb18030", "latin-1"):
            try:
                return [("csv", pd.read_csv(file_path, encoding=enc))]
            except UnicodeDecodeError:
                continue
        return [("csv", pd.read_csv(file_path, encoding="utf-8", errors="replace"))]

    if suffix in {".xlsx", ".xls"}:
        xl = pd.ExcelFile(file_path)
        sheets: list[tuple[str, pd.DataFrame]] = []
        for sheet_name in xl.sheet_names:
            df = xl.parse(sheet_name)
            sheets.append((str(sheet_name), df))
        return sheets

    raise ValueError(f"Unsupported tabular file format: {suffix}")


def extract_tabular_file(
    path: str | Path,
    config: OccSiftConfig,
    llm_client: Optional[BaseLLMClient] = None,
    geocoder: Optional[BaseGeocoder] = None,
) -> list[OccurrenceRecord]:
    """Extract OccurrenceRecords from heterogeneous .xlsx, .xls, or .csv datasets."""
    file_path = Path(path)
    if not file_path.is_file():
        raise FileNotFoundError(f"Tabular file not found: {file_path}")

    doc_id = f"{file_path.stem}_{hashlib.sha1(str(file_path.resolve()).encode('utf-8')).hexdigest()[:8]}"
    sheets = _read_tabular_sheets(file_path)

    records: list[OccurrenceRecord] = []
    chunk_map: dict[str, str] = {}
    counter = 0

    for sheet_idx, (sheet_name, raw_df) in enumerate(sheets, start=1):
        df = raw_df.dropna(how="all").dropna(axis=1, how="all")
        if df.empty:
            continue

        # Normalize DataFrame column names to strings
        df = df.copy()
        df.columns = [re.sub(r"\s+", " ", str(c).replace("\n", " ").replace("\r", " ")).strip() for c in df.columns]
        columns = list(df.columns)

        col_map = _deterministic_column_map(columns)
        if (
            "scientific_name" not in col_map
            and llm_client is not None
            and not isinstance(llm_client, MockLLMClient)
        ):
            sample_rows = df.head(3).to_dict(orient="records")
            llm_map = _llm_infer_column_map(columns, sample_rows, llm_client)
            for k, v in llm_map.items():
                col_map.setdefault(k, v)

        if "scientific_name" not in col_map and "vernacular_name" not in col_map:
            continue

        for row_idx, (_, row) in enumerate(df.iterrows(), start=1):
            sci = _clean_cell(row.get(col_map["scientific_name"])) if "scientific_name" in col_map else None
            vern = _clean_cell(row.get(col_map["vernacular_name"])) if "vernacular_name" in col_map else None
            if not sci and not vern:
                continue
            resolved_sci = sci or vern or ""

            lat = _parse_float(row.get(col_map["decimal_latitude"])) if "decimal_latitude" in col_map else None
            lon = _parse_float(row.get(col_map["decimal_longitude"])) if "decimal_longitude" in col_map else None
            verbatim_coords = (
                _clean_cell(row.get(col_map["verbatim_coordinates"]))
                if "verbatim_coordinates" in col_map
                else None
            )
            locality = (
                _clean_cell(row.get(col_map["verbatim_locality"]))
                if "verbatim_locality" in col_map
                else None
            )
            country = _clean_cell(row.get(col_map["country"])) if "country" in col_map else None
            province = (
                _clean_cell(row.get(col_map["state_province"]))
                if "state_province" in col_map
                else None
            )
            event_date = (
                _normalize_date(row.get(col_map["event_date"]))
                if "event_date" in col_map
                else None
            )
            elevation_m = (
                _parse_float(row.get(col_map["elevation_m"]))
                if "elevation_m" in col_map
                else None
            )
            depth_m = _parse_float(row.get(col_map["depth_m"])) if "depth_m" in col_map else None

            coord_source: CoordinateSource = "missing"
            uncertainty_m: Optional[float] = None
            if lat is not None and lon is not None:
                coord_source = "explicit_parsed"
            elif verbatim_coords:
                parsed = parse_coordinate_pair(verbatim_coords)
                if parsed is not None:
                    lat = parsed.latitude
                    lon = parsed.longitude
                    coord_source = "explicit_parsed"
                    uncertainty_m = round(parsed.precision_deg * 111_320.0, 1)

            if (lat is None or lon is None) and geocoder is not None:
                q_parts = [p for p in (locality, province, country) if p]
                if q_parts:
                    geo_res = geocoder.geocode(", ".join(q_parts))
                    if geo_res is not None:
                        lat = geo_res.latitude
                        lon = geo_res.longitude
                        uncertainty_m = geo_res.uncertainty_m
                        coord_source = "geocoded"

            counter += 1
            rec_id = f"{doc_id}_r{counter:04d}"
            table_id = f"{doc_id}_sheet{sheet_idx}"
            rid = row_id(table_id, row_idx)
            chunk_id = rid
            field_cell_ids = {
                field: cell_id(table_id, row_idx, columns.index(column) + 1)
                for field, column in col_map.items()
                if column in columns
            }
            summary_parts = [
                f"{k}={_clean_cell(v)}"
                for k, v in row.items()
                if _clean_cell(v) is not None
            ]
            quote = f"Sheet '{sheet_name}' row {row_idx}: " + "; ".join(summary_parts[:10])
            chunk_map[chunk_id] = quote
            field_values = {
                "scientific_name": resolved_sci,
                "vernacular_name": vern,
                "verbatim_locality": locality,
                "country": country,
                "state_province": province,
                "verbatim_coordinates": verbatim_coords or f"{lat}, {lon}",
                "decimal_latitude": lat,
                "decimal_longitude": lon,
                "event_date": event_date,
                "elevation_m": elevation_m,
                "depth_m": depth_m,
            }
            evidence_spans = []
            for field, target_cell_id in field_cell_ids.items():
                if field == "scientific_name":
                    role = "taxon"
                elif field == "verbatim_locality":
                    role = "locality"
                elif field in {"verbatim_coordinates", "decimal_latitude", "decimal_longitude"}:
                    role = "coordinate"
                else:
                    role = "relation"
                text = field_values.get(field)
                if text in (None, ""):
                    continue
                evidence_spans.append(
                    EvidenceSpan(
                        role=role,
                        block_id=table_id,
                        page_start=1,
                        page_end=1,
                        text=str(text),
                        table_id=table_id,
                        row_id=rid,
                        cell_id=target_cell_id,
                    )
                )

            records.append(
                OccurrenceRecord(
                    record_id=rec_id,
                    doc_id=doc_id,
                    source_file=str(file_path),
                    chunk_id=chunk_id,
                    block_id=table_id,
                    table_id=table_id,
                    row_id=rid,
                    cell_ids=list(field_cell_ids.values()),
                    source_block_ids=[table_id],
                    evidence_spans=evidence_spans,
                    page_start=1,
                    page_end=1,
                    section_header=f"Sheet: {sheet_name}",
                    scientific_name=resolved_sci,
                    vernacular_name=vern,
                    verbatim_locality=locality,
                    country=country,
                    state_province=province,
                    verbatim_coordinates=verbatim_coords,
                    decimal_latitude=round(lat, 6) if lat is not None else None,
                    decimal_longitude=round(lon, 6) if lon is not None else None,
                    geodetic_datum="WGS84",
                    coordinate_source=coord_source,
                    coordinate_uncertainty_m=uncertainty_m,
                    event_date=event_date,
                    elevation_m=elevation_m,
                    depth_m=depth_m,
                    verbatim_quote=quote,
                    notes=f"tabular_import:{sheet_name}",
                )
            )

    if config.qc.merge_duplicates:
        records, _ = consolidate_records(records)
    return run_qc(records, chunk_map=chunk_map, config=config.qc)
