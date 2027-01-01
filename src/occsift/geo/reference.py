"""Local, versioned Natural Earth layers for coarse geographic checks."""

from __future__ import annotations

import hashlib
import re
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path

import httpx
import shapefile
import shapely
from pyproj import Geod
from shapely.geometry import Point, Polygon, shape

GEOD = Geod(ellps="WGS84")
# Natural Earth public domain archives. The shaded relief is display-only.
_LAYERS = {
    "land": ("5.1.1/10m_physical/ne_10m_land", "e547d749445eaa0964aba76738090ec88f5e63c4585122170f98c67a7ea922dc"),
    "admin": ("5.1.1/10m_cultural/ne_10m_admin_1_states_provinces", "efc59726337323058f9446210adc96673179cd344e053666ee3d28cb58ba2b05"),
    "relief": ("50m_raster/HYP_50M_SR_W", "57d89405e8f7d1e5d1cca11701d394b3d45aea75b301a6992ad5571eff64527a"),
    "places": ("5.1.2/10m_cultural/ne_10m_populated_places", "cd149186f03d2603e0410da399b980a4357d0ac32d3a2305a49ed3dffcc41d7b"),
}


def reference_files(cache: Path, download: bool, relief: bool) -> dict[str, Path]:
    files = {}
    for key, (source, digest) in _LAYERS.items():
        if key in {"relief", "places"} and not relief:
            continue
        path = cache / (source.split("/")[-1] + ".zip")
        if not path.is_file():
            if not download:
                raise ValueError(f"Missing {path}. Run once with --download to cache Natural Earth.")
            cache.mkdir(parents=True, exist_ok=True)
            response = httpx.get(f"https://naturalearth.s3.amazonaws.com/{source}.zip", timeout=120)
            response.raise_for_status()
            if hashlib.sha256(response.content).hexdigest() != digest:
                raise ValueError(f"Unexpected Natural Earth download for {key}.")
            path.write_bytes(response.content)
        if hashlib.sha256(path.read_bytes()).hexdigest() != digest:
            raise ValueError(f"Unexpected checksum for {path}. Check the local reference file.")
        files[key] = path
    return files


@dataclass(frozen=True)
class Region:
    code: str
    country: str
    name: str
    aliases: tuple[str, ...] = ()


def _read_regions(path: Path):
    with shapefile.Reader(str(path)) as reader:
        for feature in reader.iterShapeRecords():
            r = feature.record
            region = Region(r.iso_a2, r.admin, r.name_en or r.name, (r.name, r.name_zh))
            geom = shape(feature.shape.__geo_interface__)
            yield region, geom if geom.is_valid else shapely.make_valid(geom)


class Atlas:
    """Index admin polygons and physical land separately. Input is always (lon, lat)."""

    @classmethod
    def load(cls, files: dict[str, Path]) -> Atlas:
        with shapefile.Reader(str(files["land"])) as reader:
            land = shapely.coverage_union_all([shape(s.__geo_interface__) for s in reader.iterShapes()])
        return cls(land, _read_regions(files["admin"]))

    def __init__(self, land, regions):
        self.land = land
        shapely.prepare(self.land)
        self.coast = shapely.STRtree(shapely.get_parts(land.boundary))
        self.regions, polygons = zip(*regions)
        self.index = shapely.STRtree(polygons)
        self.countries = {}
        self.provinces = defaultdict(set)
        self.chinese = {}
        for i, region in enumerate(self.regions):
            self.countries[region.country.casefold()] = region.country
            if region.code and region.code != "-99":
                self.countries[region.code.casefold()] = region.country
            for name in (region.name, *region.aliases):
                if name:
                    self.provinces[name.casefold()].add(i)
                    if region.code == "CN" and name.endswith(("省", "市", "自治区")):
                        self.chinese[name] = i
        for alias, code in {"usa": "us", "united states": "us", "uk": "gb", "pr china": "cn",
                            "中国": "cn", "republic of korea": "kr", "viet nam": "vn"}.items():
            if code in self.countries:
                self.countries[alias] = self.countries[code]

    def expected(self, country: str, province: str, locality: str) -> tuple[str, int | None]:
        """Only explicit names. No reverse lookup used to choose among homonyms."""
        parts = re.split(r"[,，•;；|:：()\n.]+", locality.casefold())
        names = {part.strip() for part in parts}
        countries = {self.countries[n] for n in names if len(n) > 2 and n in self.countries}
        if "中国" in locality and "cn" in self.countries:
            countries.add(self.countries["cn"])
        if country:
            country = self.countries.get(country.strip().casefold(), "")
        elif len(countries) == 1:
            country = countries.pop()
        elif countries:
            return "", None
        indices = {idx for name, idx in self.chinese.items() if name in locality}
        for token in names:
            # Avoid matching city names and common nouns as provinces.
            match = re.fullmatch(r"(.+?)\s+(?:prov(?:ince)?|state|(?:\w+ )?autonomous region)", token)
            if match:
                indices.update(self.provinces.get(match[1], ()))
        if province:
            indices = self.provinces.get(province.strip().casefold(), set())
        if country:
            indices = {i for i in indices if self.regions[i].country == country}
        return country, next(iter(indices)) if len(indices) == 1 else None

    def locate(self, lon: float, lat: float, radius_km: float) -> tuple[str, set[int], set[int]]:
        """Return surface, covering admin units, and units touched by a geodesic search circle."""
        point = Point(lon, lat)
        exact = set(self.index.query(point, predicate="intersects").tolist())
        ring = [GEOD.fwd(lon, lat, az, radius_km * 1000)[:2] for az in range(0, 360, 10)]
        # Do not interpret a circle crossing the map seam or either pole as a planar polygon.
        if radius_km >= 1000 or any(abs(x - lon) > 180 for x, _ in ring):
            return "uncertain", exact, set()
        area = Polygon(ring)
        near = set(self.index.query(area, predicate="intersects").tolist())
        if len(self.coast.query(area, predicate="intersects")):
            surface = "coastal"
        else:
            surface = "land" if self.land.covers(point) else "offshore"
        return surface, exact, near
