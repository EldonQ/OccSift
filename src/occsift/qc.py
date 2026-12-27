"""Non-destructive grounding verification and spatial/taxonomic quality control."""

from __future__ import annotations

import difflib
import re
import statistics
from collections import defaultdict

from occsift.config import QCConfig
from occsift.geo.coords import haversine_km, parse_coordinate_pair
from occsift.schemas import OccurrenceRecord

_SEVERE_FLAGS = {
    "missing_verbatim_quote",
    "ungrounded_quote",
    "out_of_range_coords",
    "zero_coords",
}
_RELATION_FLAGS = {
    "species_not_in_quote",
    "locality_not_in_quote",
    "coordinates_not_in_quote",
    "relation_evidence_incomplete",
}


def _normalize_text(text: str) -> str:
    lowered = re.sub(r"\u00ad\s*", "", text).lower()
    lowered = re.sub(r"[^\w\u4e00-\u9fff]+", " ", lowered)
    return re.sub(r"\s+", " ", lowered).strip()


def compute_grounding_score(quote: str | None, source_text: str) -> float:
    """Compute similarity in [0, 1] verifying that `quote` comes from `source_text`."""
    if not quote or not quote.strip():
        return 0.0
    norm_quote = _normalize_text(quote)
    norm_source = _normalize_text(source_text)
    if not norm_quote or not norm_source:
        return 0.0
    if norm_quote in norm_source:
        return 1.0

    # Token containment (works well for whitespace-separated languages)
    q_tokens = norm_quote.split()
    s_tokens_set = set(norm_source.split())
    token_recall = (
        sum(1 for t in q_tokens if t in s_tokens_set) / len(q_tokens)
        if q_tokens
        else 0.0
    )

    # Sliding-window SequenceMatcher over normalized source
    q_len = len(norm_quote)
    if len(norm_source) <= q_len:
        seq_ratio = difflib.SequenceMatcher(None, norm_quote, norm_source).ratio()
    else:
        step = max(10, q_len // 4)
        win = min(len(norm_source), int(q_len * 1.25) + 20)
        best = 0.0
        for start in range(0, max(1, len(norm_source) - win + step), step):
            segment = norm_source[start : start + win]
            ratio = difflib.SequenceMatcher(None, norm_quote, segment).ratio()
            if ratio > best:
                best = ratio
        seq_ratio = best

    return round(max(seq_ratio, 0.5 * seq_ratio + 0.5 * token_recall), 4)


def _species_supported(name: str, quote: str) -> bool:
    return _normalize_text(name) in _normalize_text(quote)


def _locality_supported(locality: str, quote: str) -> bool:
    normalized_locality = _normalize_text(locality)
    normalized_quote = _normalize_text(quote)
    if not normalized_locality:
        return True
    if normalized_locality in normalized_quote:
        return True
    if re.search(r"[\u4e00-\u9fff]", locality):
        match = difflib.SequenceMatcher(None, normalized_locality, normalized_quote).find_longest_match()
        return match.size >= 3 and match.size / len(normalized_locality) >= 0.35
    stopwords = {"site", "locality", "near", "the", "of", "at", "in", "and", "station", "place", "area", "zone"}
    tokens = [token for token in normalized_locality.split() if token not in stopwords and len(token) >= 2]
    quote_tokens = set(normalized_quote.split())
    return bool(tokens) and all(token in quote_tokens for token in tokens)


def _coordinates_supported(record: OccurrenceRecord, quote: str) -> bool:
    if record.coordinate_source == "geocoded":
        return False
    if record.verbatim_coordinates:
        if _normalize_text(record.verbatim_coordinates) in _normalize_text(quote):
            return True
    parsed = parse_coordinate_pair(quote)
    return (
        parsed is not None
        and record.decimal_latitude is not None
        and record.decimal_longitude is not None
        and abs(parsed.latitude - record.decimal_latitude) <= 1e-4
        and abs(parsed.longitude - record.decimal_longitude) <= 1e-4
    )


def apply_duplicate_qc(records: list[OccurrenceRecord]) -> list[OccurrenceRecord]:
    seen: dict[tuple[str, str, float | None, float | None], str] = {}
    for record in records:
        flags = [flag for flag in record.qc_flags if flag != "duplicate_record"]
        lat, lon = record.decimal_latitude, record.decimal_longitude
        key = (
            record.scientific_name.strip().lower(),
            (record.verbatim_locality or "").strip().lower(),
            round(lat, 4) if lat is not None else None,
            round(lon, 4) if lon is not None else None,
        )
        if key in seen:
            flags.append("duplicate_record")
            record.duplicate_of = seen[key]
        else:
            seen[key] = record.record_id
            record.duplicate_of = None
        record.qc_flags = list(dict.fromkeys(flags))
    return records


def apply_relation_qc(records: list[OccurrenceRecord]) -> list[OccurrenceRecord]:
    for record in records:
        flags = [flag for flag in record.qc_flags if flag not in _RELATION_FLAGS]
        quote = record.verbatim_quote or ""
        relation_flags: list[str] = []
        if not quote.strip():
            relation_flags.append("relation_evidence_incomplete")
        else:
            if not _species_supported(record.scientific_name, quote):
                relation_flags.append("species_not_in_quote")
            if record.verbatim_locality and not _locality_supported(record.verbatim_locality, quote):
                relation_flags.append("locality_not_in_quote")
            if (
                record.decimal_latitude is not None
                and record.decimal_longitude is not None
                and not _coordinates_supported(record, quote)
            ):
                relation_flags.append("coordinates_not_in_quote")
            if relation_flags:
                relation_flags.append("relation_evidence_incomplete")
        record.relation_grounding_score = 0.0 if relation_flags else 1.0
        record.qc_flags = list(dict.fromkeys(flags + relation_flags))
        flag_set = set(record.qc_flags)
        if flag_set & _SEVERE_FLAGS:
            record.qc_status = "fail"
        elif flag_set:
            record.qc_status = "warning"
        else:
            record.qc_status = "pass"
    return records


def classify_occurrence_roles(records: list[OccurrenceRecord]) -> list[OccurrenceRecord]:
    for record in records:
        quote = _normalize_text(record.verbatim_quote or "")
        raw_quote = record.verbatim_quote or ""
        header = _normalize_text(record.section_header)
        name = _normalize_text(record.scientific_name)
        event_signal = re.search(r"collect|record|found|observ|seen|photograph|captur|sampl|holotype|paratype|station|voucher|\b\d{1,2}\s+[a-z]+\s+\d{4}\b", quote)
        citation_start = re.match(r"^([a-z][a-z-]+) [a-z]{1,3} ", quote)
        citation_start_word = citation_start.group(1) if citation_start else ""
        record.occurrence_role = "candidate_occurrence"
        record.occurrence_role_basis = "no non-occurrence signal"
        if "data availability" in header or "references" in header or (
            "|" not in raw_quote
            and not event_signal
            and citation_start
            and citation_start_word not in {"a", "an", "and", "the", "collected", "recorded", "found", "observed", "sampled"}
            and re.search(r"\b(?:19|20)\d{2}\b", quote[:160])
        ):
            record.occurrence_role = "bibliography"
            record.occurrence_role_basis = "bibliography or data-availability context"
        elif "comparative material" in quote:
            record.occurrence_role = "comparative_material"
            record.occurrence_role_basis = "comparative-material wording"
        elif "association with" in raw_quote.lower() and name in raw_quote.lower().split("association with", 1)[1] and name not in raw_quote.lower().split("association with", 1)[0]:
            record.occurrence_role = "associated_taxon"
            record.occurrence_role_basis = "associated taxon in association wording"
        elif f" on {name}" in quote:
            record.occurrence_role = "host_association"
            record.occurrence_role_basis = "taxon appears after host preposition"
        elif quote.startswith("distribution") or "geographical distribution" in quote[:180] or "distribution including" in quote or ("distribution" in header and not event_signal):
            record.occurrence_role = "distribution"
            record.occurrence_role_basis = "distribution wording or section"
        elif any(
            phrase in quote
            for phrase in ("genus was erected", "most recently described", "previously described")
        ) or (
            not event_signal
            and any(phrase in quote for phrase in ("to date", "and a pilargid", "distribution including"))
        ):
            record.occurrence_role = "background"
            record.occurrence_role_basis = "background taxonomic or historical wording"
    return records


def run_qc(
    records: list[OccurrenceRecord],
    chunk_map: dict[str, str],
    config: QCConfig,
    existing_mismatch_ids: set[str] | None = None,
) -> list[OccurrenceRecord]:
    """Attach grounding scores and non-destructive QC flags/statuses to records."""
    mismatch_ids = existing_mismatch_ids or set()
    species_coords: dict[str, list[tuple[int, float, float]]] = defaultdict(list)

    for idx, rec in enumerate(records):
        flags: list[str] = list(rec.qc_flags)
        if rec.record_id in mismatch_ids and "coord_parser_mismatch" not in flags:
            flags.append("coord_parser_mismatch")

        source_text = chunk_map.get(rec.chunk_id, "")
        score = compute_grounding_score(rec.verbatim_quote, source_text)
        rec.grounding_score = score

        if not rec.verbatim_quote or not rec.verbatim_quote.strip():
            flags.append("missing_verbatim_quote")
        elif score < config.min_grounding_score:
            flags.append("ungrounded_quote")

        if rec.taxon_match_type == "NONE":
            flags.append("unresolved_taxon")

        lat, lon = rec.decimal_latitude, rec.decimal_longitude
        if lat is None or lon is None:
            flags.append("missing_coordinates")
        else:
            if not (-90.0 <= lat <= 90.0 and -180.0 <= lon <= 180.0):
                flags.append("out_of_range_coords")
            else:
                if abs(lat) < 1e-6 and abs(lon) < 1e-6:
                    flags.append("zero_coords")
                if abs(lat - lon) < 1e-6 and abs(lat) > 1e-3:
                    flags.append("equal_lat_lon")
                if float(lat).is_integer() and float(lon).is_integer():
                    flags.append("low_precision_coords")
                species_coords[rec.scientific_name.strip().lower()].append((idx, lat, lon))

        # Preserve insertion order while deduplicating flags
        rec.qc_flags = list(dict.fromkeys(flags))

    # Per-species spatial outlier check via robust MAD distance from centroid
    for _, pts in species_coords.items():
        if len(pts) < config.min_records_for_outlier:
            continue
        med_lat = statistics.median(p[1] for p in pts)
        med_lon = statistics.median(p[2] for p in pts)
        dists = [haversine_km(med_lat, med_lon, p[1], p[2]) for p in pts]
        med_dist = statistics.median(dists)
        abs_devs = [abs(d - med_dist) for d in dists]
        mad = statistics.median(abs_devs)
        scaled_mad = 1.4826 * mad
        if scaled_mad < 1e-6:
            continue
        cutoff = med_dist + config.outlier_mad_threshold * scaled_mad
        for (rec_idx, _, _), dist in zip(pts, dists):
            if dist > cutoff and "spatial_outlier" not in records[rec_idx].qc_flags:
                records[rec_idx].qc_flags.append("spatial_outlier")

    apply_duplicate_qc(records)
    apply_relation_qc(records)
    return classify_occurrence_roles(records)
