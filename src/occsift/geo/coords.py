"""Deterministic coordinate parsing (DMS, DDM, DD, Chinese formats) and Haversine distance."""

from __future__ import annotations

import math
import re
from collections.abc import Iterator
from dataclasses import dataclass
from typing import Optional


@dataclass(frozen=True)
class ParsedCoordinate:
    """Normalized WGS84 decimal coordinate parsed from raw text."""

    latitude: float
    longitude: float
    precision_deg: float
    raw_text: str


# Matches a single coordinate component with optional Chinese/English hemisphere prefix or suffix
_COMPONENT_RE = re.compile(
    r"(?P<pre_dir>北纬|南纬|东经|西经|[NSEW])?\s*"
    r"(?P<sign>[+-])?\s*"
    r"(?P<deg>\d{1,3}(?:\.\d+)?)\s*(?:[°度]|deg)?\s*"
    r"(?:(?P<min>\d{1,2}(?:\.\d+)?)\s*[′'’分]\s*)?"
    r"(?:(?P<sec>\d{1,2}(?:\.\d+)?)\s*[″\"”秒]\s*)?"
    r"(?P<post_dir>[NSEW])?",
    re.IGNORECASE,
)

_UNICODE_MINUS_RE = re.compile(r"(?<!\w)[\u2010-\u2015\u2043\u2212\ufe63\uff0d]\s*(?=\d)")
_DD_PAIR_RE = re.compile(
    r"(?<![\d.])(?P<lat>[+-]?\d{1,3}(?:[.,]\d+)?)\s*[,;]\s*"
    r"(?P<lon>[+-]?\d{1,3}(?:[.,]\d+)?)(?![\d.])"
)


def _normalize_hemisphere(pre_dir: Optional[str], post_dir: Optional[str]) -> Optional[str]:
    token = (pre_dir or post_dir or "").strip()
    if not token:
        return None
    mapping = {
        "北纬": "N",
        "南纬": "S",
        "东经": "E",
        "西经": "W",
        "N": "N",
        "S": "S",
        "E": "E",
        "W": "W",
    }
    return mapping.get(token.upper(), mapping.get(token))


def _eval_component(match: re.Match[str]) -> Optional[tuple[float, Optional[str], float]]:
    deg = float(match.group("deg"))
    minutes_str = match.group("min")
    seconds_str = match.group("sec")
    sign_str = match.group("sign")
    hemisphere = _normalize_hemisphere(match.group("pre_dir"), match.group("post_dir"))

    # Require at least one degree/minute/second marker, decimal point, or hemisphere indicator
    raw = match.group(0)
    has_marker = any(sym in raw for sym in ("°", "度", "′", "'", "’", "分", "″", '"', "”", "秒", "."))
    if not (has_marker or hemisphere):
        return None

    minutes = float(minutes_str) if minutes_str else 0.0
    seconds = float(seconds_str) if seconds_str else 0.0
    if minutes >= 60.0 or seconds >= 60.0:
        return None

    value = deg + minutes / 60.0 + seconds / 3600.0
    if sign_str == "-" or hemisphere in {"S", "W"}:
        value = -abs(value)

    # Estimate precision in degrees
    if seconds_str is not None:
        precision = 1.0 / 3600.0
    elif minutes_str is not None:
        precision = 1.0 / 60.0
    elif "." in match.group("deg"):
        decimals = len(match.group("deg").split(".")[1])
        precision = 10.0 ** (-decimals)
    else:
        precision = 1.0

    return value, hemisphere, precision


_SPACED_DMS_SUFFIX_RE = re.compile(
    r"(?<![A-Za-z\d°º˚∘.])(\d{1,3})[ \t]+([0-5]?\d)[ \t]+([0-5]?\d(?:\.\d+)?)[ \t]*([NSEW])(?![A-Za-z])",
    re.IGNORECASE,
)
_SPACED_DMS_PREFIX_RE = re.compile(
    r"(?<![A-Za-z\d])([NSEW])[ \t]+(\d{1,3})[ \t]+([0-5]?\d)[ \t]+([0-5]?\d(?:\.\d+)?)(?![\d°º˚∘.])",
    re.IGNORECASE,
)
_SPACED_DDM_SUFFIX_RE = re.compile(
    r"(?<![A-Za-z\d°º˚∘.])(\d{1,3})[ \t]+([0-5]?\d\.\d+)[ \t]*([NSEW])(?![A-Za-z])",
    re.IGNORECASE,
)


def _normalize_symbol_free_dms(text: str) -> str:
    """Convert symbol-free space-separated DMS/DDM tokens anchored by N/S/E/W into standard markers."""
    def _sub_suffix_dms(m: re.Match[str]) -> str:
        deg, minute, sec, hemi = int(m.group(1)), int(m.group(2)), float(m.group(3)), m.group(4)
        if deg <= 180 and minute < 60 and sec < 60.0:
            return f"{m.group(1)}°{m.group(2)}'{m.group(3)}\"{hemi}"
        return m.group(0)

    def _sub_prefix_dms(m: re.Match[str]) -> str:
        hemi, deg, minute, sec = m.group(1), int(m.group(2)), int(m.group(3)), float(m.group(4))
        if deg <= 180 and minute < 60 and sec < 60.0:
            return f"{hemi} {m.group(2)}°{m.group(3)}'{m.group(4)}\""
        return m.group(0)

    def _sub_suffix_ddm(m: re.Match[str]) -> str:
        deg, minute, hemi = int(m.group(1)), float(m.group(2)), m.group(3)
        if deg <= 180 and minute < 60.0:
            return f"{m.group(1)}°{m.group(2)}'{hemi}"
        return m.group(0)

    out = _SPACED_DMS_SUFFIX_RE.sub(_sub_suffix_dms, text)
    out = _SPACED_DMS_PREFIX_RE.sub(_sub_prefix_dms, out)
    out = _SPACED_DDM_SUFFIX_RE.sub(_sub_suffix_ddm, out)
    return out


def parse_coordinate_pair(text: str) -> Optional[ParsedCoordinate]:
    """Parse a latitude/longitude pair from unstructured coordinate text."""
    if not text or not text.strip():
        return None

    # Clean common labels such as "lat:" / "lon:" / "verbatimLatitude:" / "decimalLongitude:"
    cleaned = re.sub(
        r"\b(?:(?:verbatim|decimal)\s*)?(?:lat(?:itude)?|lon(?:g(?:itude)?)?|lng)\s*[:=]?\s*",
        "",
        text,
        flags=re.I,
    )
    cleaned = _UNICODE_MINUS_RE.sub("-", cleaned)
    cleaned = cleaned.replace("º", "°").replace("˚", "°").replace("∘", "°")
    cleaned = re.sub(r"(?<=\d)\s*(?:''|‘‘|’’|′′)\s*(?=[NSEW])", '"', cleaned, flags=re.I)
    # Some papers print both minutes and seconds with a single prime.
    # Require the full triplet to avoid turning ordinary DDM minutes into seconds.
    cleaned = re.sub(
        r"(\d{1,3}\s*°\s*[0-5]?\d\s*['′’]\s*[0-5]?\d(?:\.\d+)?)\s*['′’](?=\s*[NSEW](?![A-Za-z]))",
        r'\1"', cleaned, flags=re.I,
    )
    cleaned = _normalize_symbol_free_dms(cleaned)
    cleaned = re.sub(
        r"(?P<whole>\d{1,3})\.(?P<fraction>\d+)\s+(?P<tail>\d{1,3})(?=\s*°\s*[NSEW])",
        lambda match: f"{match.group('whole')}.{match.group('fraction')}{match.group('tail')}",
        cleaned,
        flags=re.IGNORECASE,
    )
    cleaned = re.sub(
        r"(?P<prefix>北纬|南纬|东经|西经)\s*(?P<whole>\d{1,3})\.(?P<fraction>\d+)\s+(?P<tail>\d{1,3})(?=\s*°)",
        lambda match: f"{match.group('prefix')}{match.group('whole')}.{match.group('fraction')}{match.group('tail')}",
        cleaned,
    )

    decimal_pair = _DD_PAIR_RE.search(cleaned)
    if decimal_pair is not None:
        lat_token = decimal_pair.group("lat")
        lon_token = decimal_pair.group("lon")
        lat = float(lat_token.replace(",", "."))
        lon = float(lon_token.replace(",", "."))
        if -90.0 <= lat <= 90.0 and -180.0 <= lon <= 180.0:
            lat_decimals = len(lat_token.replace(",", ".").partition(".")[2])
            lon_decimals = len(lon_token.replace(",", ".").partition(".")[2])
            return ParsedCoordinate(
                latitude=round(lat, 6),
                longitude=round(lon, 6),
                precision_deg=max(10.0 ** (-lat_decimals), 10.0 ** (-lon_decimals)),
                raw_text=text.strip(),
            )

    components: list[tuple[float, Optional[str], float]] = []
    for match in _COMPONENT_RE.finditer(cleaned):
        parsed = _eval_component(match)
        if parsed is not None:
            components.append(parsed)

    if len(components) < 2:
        return None

    first, second = components[0], components[1]
    val1, hemi1, prec1 = first
    val2, hemi2, prec2 = second

    # Determine which is latitude and which is longitude
    if hemi1 in {"E", "W"} and hemi2 in {"N", "S"}:
        lat, lon = val2, val1
    elif hemi1 in {"N", "S"} and hemi2 in {"E", "W"}:
        lat, lon = val1, val2
    elif hemi1 in {"E", "W"} or hemi2 in {"N", "S"}:
        lat, lon = val2, val1
    else:
        # Default order: latitude first, longitude second
        lat, lon = val1, val2

    if not (-90.0 <= lat <= 90.0 and -180.0 <= lon <= 180.0):
        return None

    return ParsedCoordinate(
        latitude=round(lat, 6),
        longitude=round(lon, 6),
        precision_deg=max(prec1, prec2),
        raw_text=text.strip(),
    )


_UNICODE_MINUS_CHARS = "\u2010\u2011\u2012\u2013\u2014\u2015\u2043\u2212\ufe63\uff0d"
_UNICODE_MINUS_TRANS = str.maketrans({ch: "-" for ch in _UNICODE_MINUS_CHARS})
_ANGLE = (
    r"[+\-−]?\d{1,3}(?:\.\d+)?"
    r"(?:\s*[°º˚∘度](?:\s*\d{1,2}(?:\.\d+)?\s*['′’分]"
    r"(?:\s*\d{1,2}(?:\.\d+)?\s*(?:[\"″”秒]|''|′′|['′’](?=\s*[NSEW])))?)?)?"
)
_SPACED_DMS = r"(?:(?<![A-Za-z])\d{1,3}[ \t]+[0-5]?\d[ \t]+[0-5]?\d(?:\.\d+)?|(?<![A-Za-z])\d{1,3}[ \t]+[0-5]?\d\.\d+)"
_HEMI_ANGLE = rf"(?:{_SPACED_DMS}|{_ANGLE})"
_DIR = r"(?:北纬|南纬|东经|西经|[NSWE])"
_LABELED_SEP = r"(?:\s*[,，;；/]\s*|\s+)(?:(?:verbatim|decimal)\s*)?(?:lon(?:g(?:itude)?)?|lng|lat(?:itude)?)\s*[:=]\s*"
_SEPARATOR = rf"(?:{_LABELED_SEP}|\s*[,，、;；/]\s*|\s+)"
_SIGNED_DD_PAIR = (
    r"(?:[+\-]\s*\d{1,2}\.\d{2,}\s*[,，;；]\s*[+\-]?\s*\d{1,3}\.\d{2,}"
    r"|\d{1,2}\.\d{2,}\s*[,，;；]\s*[+\-]\s*\d{1,3}\.\d{2,})"
)
_UNSIGNED_DD_PAIR = r"\d{1,2}\.\d{3,}\s*[,，;；]\s*\d{1,3}\.\d{3,}"
_LABELED_DD_PAIR = (
    r"(?:(?:verbatim|decimal)\s*)?lat(?:itude)?\s*[:=]\s*[+\-−]?\d{1,2}\.\d+"
    r"\s*[,，;；/]?\s*(?:(?:verbatim|decimal)\s*)?(?:lon(?:g(?:itude)?)?|lng)\s*[:=]\s*[+\-−]?\d{1,3}\.\d+"
)
_ZH_LABELED_PAIR = (
    rf"(?P<zda>纬度|经度)\s*[:：]?\s*(?P<zx>{_ANGLE})\s*[,，、;；/]?\s*"
    rf"(?P<zdb>纬度|经度)\s*[:：]?\s*(?P<zy>{_ANGLE})"
)
_PRINTED_PAIR = re.compile(
    rf"(?<![\d.+\-−])(?:"
    rf"(?P<a>{_HEMI_ANGLE})\s*(?P<ad>[NSEW]){_SEPARATOR}(?P<b>{_HEMI_ANGLE})\s*(?P<bd>[NSEW])(?![A-Za-z])"
    rf"|(?P<da>{_DIR})\s*(?P<x>{_HEMI_ANGLE}){_SEPARATOR}(?P<db>{_DIR})\s*(?P<y>{_HEMI_ANGLE})(?![\d.])"
    rf"|{_ZH_LABELED_PAIR}(?![\dNSEW°º])"
    rf"|(?P<ldd>{_LABELED_DD_PAIR})(?![\dNSEW°º])"
    rf"|(?P<dd>{_SIGNED_DD_PAIR}|{_UNSIGNED_DD_PAIR})(?![\dNSEW°º])"
    r")",
    re.IGNORECASE,
)


def iter_coordinate_pairs(text: str) -> Iterator[tuple[int, int, ParsedCoordinate]]:
    """Enumerate printed pairs with exact offsets. Bare decimals use latitude first."""
    # 1-to-1 character translation preserves exact offsets into `text`
    normalized = text.translate(_UNICODE_MINUS_TRANS)
    for match in _PRINTED_PAIR.finditer(normalized):
        raw = text[match.start() : match.end()]
        if match["zda"]:
            if match["zda"] == match["zdb"]:
                continue
            zx, zy = match["zx"], match["zy"]
            canonical = f"{zy}, {zx}" if match["zda"] == "经度" else f"{zx}, {zy}"
        elif match["ldd"]:
            canonical = match.group().replace("，", ",").replace("、", ",").replace("；", ";")
            canonical = re.sub(
                r"(?:(?:verbatim|decimal)\s*)?(?:lon(?:g(?:itude)?)?|lng|lat(?:itude)?)\s*[:=]\s*",
                "",
                canonical,
                flags=re.IGNORECASE,
            )
            parts = [p.strip() for p in re.split(r"[,;/]|\s+", canonical.strip()) if p.strip()]
            if len(parts) != 2:
                continue
            canonical = f"{parts[0]}, {parts[1]}"
        elif match["dd"]:
            canonical = match.group().replace("，", ",").replace("、", ",").replace("；", ";")
            canonical = re.sub(r"([+\-])\s+(?=\d)", r"\1", canonical)
        else:
            a, b = match["a"] or match["x"], match["b"] or match["y"]
            da = _normalize_hemisphere(match["ad"], match["da"])
            db = _normalize_hemisphere(match["bd"], match["db"])
            if (da in ("N", "S")) == (db in ("N", "S")):
                continue
            if any(n.startswith(("-", "−")) and h in ("N", "E") for n, h in ((a, da), (b, db))):
                continue
            canonical = f"{a}{da}, {b}{db}"
        pair = parse_coordinate_pair(canonical)
        if pair:
            yield match.start(), match.end(), ParsedCoordinate(
                pair.latitude, pair.longitude, pair.precision_deg, raw
            )


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Great-circle distance between two WGS84 coordinates in kilometers."""
    r_earth = 6371.0088
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    d_phi = math.radians(lat2 - lat1)
    d_lambda = math.radians(lon2 - lon1)
    a = math.sin(d_phi / 2.0) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(d_lambda / 2.0) ** 2
    return 2.0 * r_earth * math.asin(min(1.0, math.sqrt(a)))
