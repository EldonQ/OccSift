"""Read-only geographic screening of exported occurrences and unresolved mentions."""

from __future__ import annotations

import json
import math
import re
import statistics
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from pathlib import Path

from occsift.geo.coords import iter_coordinate_pairs, parse_coordinate_pair
from occsift.geo.reference import GEOD, Atlas

BUFFER_KM = 5
GAP_KM = 100
GAP_FACTOR = 10
_MARINE = re.compile(r"\b(?:intertidal|seawater|sea water|offshore|ocean|deep[- ]sea|coral reef|marine sediment|seabed)\b|海水|潮间带|外海|深海", re.I)
_LAND = re.compile(r"\b(?:forest|woodland|meadow|grassland|soil|plantation|montane|alpine|mountain)\b|森林|林地|草甸|土壤|林下", re.I)


@dataclass
class Site:
    doc: str
    id: str
    kind: str
    name: str
    lat: float | None
    lon: float | None
    locality: str = ""
    raw: str = ""
    quote: str = ""
    country: str = ""
    province: str = ""
    datum: str = ""
    uncertainty_m: float | None = None
    reason: str = ""
    block: str = ""
    flags: list[str] = field(default_factory=list)
    surface: str = ""
    expected: str = ""
    observed: str = ""
    map_label: str = ""
    area_check: str = "unknown"
    habitat: str = ""
    habitat_check: str = "unknown"
    step_deg: float | None = None
    radius_km: float | None = None
    peer_km: float | None = None
    median_km: float | None = None
    other_records_here: int = 0
    comparison: dict = field(default_factory=dict)
    status: str = "limited"

    def __post_init__(self) -> None:
        for key in ("lon", "lat", "uncertainty_m"):
            value = getattr(self, key)
            if value is not None and not math.isfinite(value):
                setattr(self, key, None)

    @property
    def valid(self) -> bool:
        return (self.lat is not None and self.lon is not None and
                -90 <= self.lat <= 90 and -180 <= self.lon <= 180 and (self.lat, self.lon) != (0, 0))

    def distance(self, other: Site) -> float:
        return GEOD.inv(self.lon, self.lat, other.lon, other.lat)[2] / 1000

    def compare(self, other: Site, label: str) -> None:
        self.comparison = dict(id=other.id, lon=other.lon, lat=other.lat, locality=other.locality,
                               map_label=other.map_label,
                               label=label, km=round(self.distance(other), 3))


def _occurrence(r: dict) -> Site:
    return Site(r["doc_id"], r["record_id"], "occurrence", r["scientific_name"],
                r.get("decimal_latitude"), r.get("decimal_longitude"),
                r.get("verbatim_locality") or "", r.get("verbatim_coordinates") or "",
                r.get("verbatim_quote") or "", r.get("country") or "", r.get("state_province") or "",
                r.get("geodetic_datum") or "", r.get("coordinate_uncertainty_m"), block=r.get("block_id") or "")


def _mention(doc: str, p: dict) -> Site:
    candidate = p.get("rejected_candidate") or {}
    return Site(doc, f"{doc}#p{p['id']}", "review", ", ".join(candidate.get("species") or []),
                p.get("lat"), p.get("lon"), candidate.get("locality") or "", p.get("raw") or "",
                p.get("quote") or "", reason=p.get("reason") or "", block=p.get("block") or "")


def _read(path: Path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def read_sites(sources: list[Path]) -> tuple[list[Site], dict]:
    """Use each exported record once. Ledger mentions and records have different units."""
    files = set()
    for source in sources:
        found = list(source.rglob("occurrences.json")) if source.is_dir() else [source]
        if not found or any(not f.is_file() or f.name != "occurrences.json" for f in found):
            raise ValueError(f"No occurrences.json export in {source}")
        files.update(f.resolve() for f in found)

    docs = set()
    ledger_counts = Counter()
    sites = []
    for path in sorted(files):
        records = [_occurrence(r) for r in _read(path)]
        ledger_path = path.with_name("points.json")
        ledger = _read(ledger_path) if ledger_path.exists() else {}
        ids = {r.doc for r in records}
        if ledger:
            ids.add(ledger["doc_id"])
        if len(ids) > 1 or docs.intersection(ids):
            raise ValueError(f"Mixed or repeated document at {path}. Choose one extraction per document.")
        docs.update(ids)
        sites.extend(records)
        by_id = {r.id: r for r in records}
        previous = None
        for p in ledger.get("points", []):
            ledger_counts[p["status"]] += 1
            mention = _mention(ledger["doc_id"], p)
            if p["status"] == "review":
                sites.append(mention)
            elif p["status"] == "linked":
                linked = [by_id[i] for i in p.get("records", []) if i in by_id]
                names = {r.locality for r in linked if (r.lat, r.lon) == (mention.lat, mention.lon) and r.locality}
                if len(names) == 1:
                    mention.locality = names.pop()
            # A literal 'ibid.' immediately before this coordinate is a reason to compare,
            # never permission to fill a locality or to turn a review item into an occurrence.
            prefix = mention.quote.partition(mention.raw)[0] if mention.raw and mention.quote.count(mention.raw) == 1 else ""
            if (previous and previous.block and previous.block == mention.block
                    and previous.valid and mention.valid
                    and re.search(r"(?:\bibid\.?|同上)\s*[(（]?\s*$", prefix, re.I)
                    and mention.distance(previous) >= GAP_KM):
                targets = [mention] if p["status"] == "review" else [
                    r for r in records if r.id in p.get("records", []) and (r.lon, r.lat) == (mention.lon, mention.lat)]
                for target in targets:
                    target.flags.append("ibid_gap")
                    target.compare(previous, "previous")
            previous = mention if p["status"] in {"linked", "review"} else None
    return sites, {"documents": len(files), "ledger": dict(ledger_counts)}


def _excerpt(s: Site) -> tuple[str, str]:
    """Read place names before the coordinate, and habitat on either side of it."""
    # Do not treat rejected locality proposals as evidence.
    place = s.locality if s.kind == "occurrence" else ""
    if not s.raw or s.quote.count(s.raw) != 1:
        return place, place
    before, after = s.quote.split(s.raw)
    before = re.split(r"[;；。\n]|\)\.\s+|[）)]，", before)[-1]
    after = re.split(r"[;；。•\n]|\)\.\s+|[）)]，", after)[0]
    return before, " ".join([place, before, after])


def screen_site(s: Site, atlas: Atlas) -> None:
    """Check one fresh site against the reference layers before any peer comparisons."""
    if not s.valid:
        s.flags.append("missing" if None in (s.lat, s.lon) else "zero" if (s.lat, s.lon) == (0, 0) else "bounds")
        return
    if s.datum and re.sub(r"[\s:_-]", "", s.datum.lower()) not in {"wgs84", "wgs1984", "epsg4326", "4326"}:
        s.flags.append("datum")
        return
    if s.lon == s.lat:
        s.flags.append("equal_axes")
    parsed = next((p for _, _, p in iter_coordinate_pairs(s.raw)), None)
    if not parsed and re.fullmatch(r"\s*[+-]?\d+(?:\.\d+)?\s*[,;]\s*[+-]?\d+(?:\.\d+)?\s*", s.raw):
        parsed = parse_coordinate_pair(s.raw)
    if parsed:
        s.step_deg = parsed.precision_deg
        if max(abs(parsed.latitude - s.lat), abs(parsed.longitude - s.lon)) > 0.00001:
            s.flags.append("raw_mismatch")
    # The nominal coarsest angular step is a conservative guard, not an uncertainty estimate.
    s.radius_km = max(BUFFER_KM, (s.uncertainty_m or 0) / 1000, 112 * (s.step_deg or 0))
    s.surface, exact, near = atlas.locate(s.lon, s.lat, s.radius_km)
    s.observed = " / ".join(sorted({f"{atlas.regions[i].country} · {atlas.regions[i].name}" for i in exact}))
    if len(exact) == 1:
        area = atlas.regions[next(iter(exact))]
        s.map_label = area.aliases[-1] if area.aliases else area.name
    before, text = _excerpt(s)
    marine, land = _MARINE.search(text), _LAND.search(text)
    if bool(marine) != bool(land):
        s.habitat = (marine or land).group()
        if s.surface in {"land", "offshore"}:
            s.habitat_check = "match" if bool(land) == (s.surface == "land") else "conflict"
            if s.habitat_check == "conflict":
                s.flags.append("habitat")
        else:
            s.habitat_check = "buffer"

    country, province = atlas.expected(s.country, s.province, s.locality if s.kind == "occurrence" else "")
    if province is None and not s.province:
        country, province = atlas.expected(s.country or country, "", before)
    if province is not None:
        region = atlas.regions[province]
        s.expected = f"{region.country} · {region.name}"
    elif country:
        s.expected = country
    if s.expected:
        def matches(indices):
            if province is not None:
                return province in indices
            return any(atlas.regions[i].country == country for i in indices)

        if matches(exact):
            s.area_check = "match"
        elif matches(near) or s.surface in {"coastal", "uncertain"}:
            s.area_check = "buffer"
        elif s.surface == "offshore":
            # A country in a station name is not a claim that a marine point is on land.
            s.area_check = "offshore"
        else:
            s.area_check = "conflict"
            s.flags.append("region")
        if s.area_check in {"conflict", "offshore"} and not marine:
            for lon, lat, reason in [(s.lat, s.lon, "swap"), (-s.lon, s.lat, "flip_lon"),
                                     (s.lon, -s.lat, "flip_lat")]:
                if abs(lat) <= 90 and matches(atlas.locate(lon, lat, s.radius_km)[1]):
                    s.flags.append(reason)
                    break


def _neighbors(sites: list[Site]) -> None:
    groups = defaultdict(lambda: defaultdict(list))
    counts = Counter()
    cities = defaultdict(list)
    for s in sites:
        if s.kind != "occurrence" or not s.surface:
            continue
        counts[s.doc, s.lon, s.lat] += 1
        if s.area_check in {"match", "buffer"}:
            for city in re.findall(r"\b[\w-]+ city\b", s.locality.casefold()):
                cities[s.doc, s.expected, city].append(s)
        if s.name.strip():
            groups[s.doc, s.name.strip().casefold()][s.lon, s.lat].append(s)
    for s in sites:
        if s.surface:
            s.other_records_here = counts[s.doc, s.lon, s.lat] - int(s.kind == "occurrence")
        if "region" in s.flags and not s.comparison:
            for city in re.findall(r"\b[\w-]+ city\b", s.locality.casefold()):
                candidates = cities[s.doc, s.expected, city]
                if candidates:
                    s.compare(min(candidates, key=s.distance), "same_city")
                    break
    for locations in groups.values():
        if len(locations) < 2:
            continue
        unique = [items[0] for items in locations.values()]
        closest = [min((s.distance(t), i) for i, t in enumerate(unique) if t is not s) for s in unique]
        median = statistics.median(km for km, _ in closest)
        for rows, (km, i) in zip(locations.values(), closest):
            for s in rows:
                s.peer_km = round(km, 3)
                if len(unique) >= 4:
                    s.median_km = round(median, 3)
                    if km >= GAP_KM and km > GAP_FACTOR * median:
                        s.flags.append("isolated")
                        if not s.comparison:
                            s.compare(unique[i], "nearest")


def screen(sites: list[Site], atlas: Atlas) -> None:
    for s in sites:
        screen_site(s, atlas)
    _neighbors(sites)
    for s in sites:
        if s.flags:
            s.status = "review"
        elif "match" in (s.area_check, s.habitat_check):
            s.status = "consistent"


def summarize(sites: list[Site]) -> dict:
    return {
        "rows": len(sites),
        "mapped": sum(bool(s.surface) for s in sites),
        "unique_coordinates": len({(s.lon, s.lat) for s in sites if s.surface}),
        "status": dict(Counter(s.status for s in sites)),
        "flags": dict(Counter(f for s in sites for f in s.flags)),
        "area_check": dict(Counter(s.area_check for s in sites)),
        "habitat_check": dict(Counter(s.habitat_check for s in sites)),
        "surface": dict(Counter(s.surface or "unknown" for s in sites)),
        "neighbor_test": sum(s.median_km is not None for s in sites),
    }
