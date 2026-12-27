"""Pluggable locality-to-coordinate geocoders with local JSON caching."""

from __future__ import annotations

import csv
import json
import re
import time
from abc import ABC, abstractmethod
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

import httpx

from occsift.config import GeocodingConfig
from occsift.geo.coords import haversine_km


@dataclass(frozen=True)
class GeocodeResult:
    """Geocoded point with estimated spatial uncertainty radius."""

    latitude: float
    longitude: float
    uncertainty_m: Optional[float]
    provider: str
    matched_name: str


class GeoCache:
    """Simple disk-backed JSON cache keyed by normalized locality query."""

    def __init__(self, cache_path: str | Path) -> None:
        self.path = Path(cache_path)
        self._data: dict[str, dict[str, object]] = {}
        if self.path.is_file():
            try:
                self._data = json.loads(self.path.read_text(encoding="utf-8"))
            except Exception:
                self._data = {}

    def get(self, key: str) -> Optional[GeocodeResult]:
        entry = self._data.get(key)
        if not entry:
            return None
        return GeocodeResult(
            latitude=float(entry["latitude"]),
            longitude=float(entry["longitude"]),
            uncertainty_m=float(entry["uncertainty_m"]) if entry.get("uncertainty_m") is not None else None,
            provider=str(entry.get("provider", "cache")),
            matched_name=str(entry.get("matched_name", "")),
        )

    def put(self, key: str, result: GeocodeResult) -> None:
        self._data[key] = {
            "latitude": result.latitude,
            "longitude": result.longitude,
            "uncertainty_m": result.uncertainty_m,
            "provider": result.provider,
            "matched_name": result.matched_name,
        }
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(
            json.dumps(self._data, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )


class BaseGeocoder(ABC):
    """Abstract geocoder with cache lookup."""

    def __init__(self, cache: Optional[GeoCache] = None) -> None:
        self.cache = cache

    @abstractmethod
    def _query_remote(self, query: str) -> Optional[GeocodeResult]:
        """Execute network lookup for a single locality query."""

    def geocode(self, query: str) -> Optional[GeocodeResult]:
        normalized = re.sub(r"\s+", " ", query.strip())
        if not normalized:
            return None
        cache_key = f"{self.__class__.__name__}:{normalized.lower()}"
        if self.cache is not None:
            cached = self.cache.get(cache_key)
            if cached is not None:
                return cached
        res = self._query_remote(normalized)
        if res is not None and self.cache is not None:
            self.cache.put(cache_key, res)
        return res


class NominatimGeocoder(BaseGeocoder):
    """OpenStreetMap Nominatim geocoder (1 req/s rate limit respected)."""

    def __init__(
        self,
        user_agent: str = "occsift/0.1",
        timeout_s: float = 15.0,
        cache: Optional[GeoCache] = None,
    ) -> None:
        super().__init__(cache=cache)
        self.user_agent = user_agent
        self.timeout_s = timeout_s
        self._last_call = 0.0

    def _query_remote(self, query: str) -> Optional[GeocodeResult]:
        elapsed = time.monotonic() - self._last_call
        if elapsed < 1.05:
            time.sleep(1.05 - elapsed)
        self._last_call = time.monotonic()

        try:
            with httpx.Client(timeout=self.timeout_s) as client:
                resp = client.get(
                    "https://nominatim.openstreetmap.org/search",
                    params={"q": query, "format": "jsonv2", "limit": 1},
                    headers={"User-Agent": self.user_agent},
                )
                resp.raise_for_status()
                items = resp.json()
        except Exception:
            return None

        if not items:
            return None
        top = items[0]
        lat = float(top["lat"])
        lon = float(top["lon"])
        uncertainty_m: Optional[float] = None
        bbox = top.get("boundingbox")
        if isinstance(bbox, list) and len(bbox) == 4:
            s_lat, n_lat, w_lon, e_lon = [float(x) for x in bbox]
            diag_km = haversine_km(s_lat, w_lon, n_lat, e_lon)
            uncertainty_m = round((diag_km * 1000.0) / 2.0, 1)

        return GeocodeResult(
            latitude=round(lat, 6),
            longitude=round(lon, 6),
            uncertainty_m=uncertainty_m,
            provider="nominatim",
            matched_name=str(top.get("display_name", query)),
        )


class AmapGeocoder(BaseGeocoder):
    """Amap (Gaode) geocoder for Chinese locality descriptions."""

    def __init__(
        self,
        api_key: str,
        timeout_s: float = 15.0,
        cache: Optional[GeoCache] = None,
    ) -> None:
        super().__init__(cache=cache)
        self.api_key = api_key
        self.timeout_s = timeout_s

    def _query_remote(self, query: str) -> Optional[GeocodeResult]:
        try:
            with httpx.Client(timeout=self.timeout_s) as client:
                resp = client.get(
                    "https://restapi.amap.com/v3/geocode/geo",
                    params={"address": query, "key": self.api_key},
                )
                resp.raise_for_status()
                data = resp.json()
        except Exception:
            return None

        if data.get("status") != "1" or not data.get("geocodes"):
            return None
        top = data["geocodes"][0]
        loc = top.get("location", "")
        if "," not in loc:
            return None
        lon_str, lat_str = loc.split(",", 1)
        return GeocodeResult(
            latitude=round(float(lat_str), 6),
            longitude=round(float(lon_str), 6),
            uncertainty_m=5000.0,
            provider="amap",
            matched_name=str(top.get("formatted_address", query)),
        )


class AutoRoutingGeocoder(BaseGeocoder):
    """Routes CJK locality strings to Amap (if key present) and falls back to Nominatim."""

    _CJK_RE = re.compile(r"[\u4e00-\u9fff]")

    def __init__(
        self,
        nominatim: NominatimGeocoder,
        amap: Optional[AmapGeocoder] = None,
        cache: Optional[GeoCache] = None,
    ) -> None:
        super().__init__(cache=cache)
        self.nominatim = nominatim
        self.amap = amap

    def _query_remote(self, query: str) -> Optional[GeocodeResult]:
        if self.amap is not None and self._CJK_RE.search(query):
            res = self.amap.geocode(query)
            if res is not None:
                return res
        return self.nominatim.geocode(query)


class LocalGazetteerGeocoder(BaseGeocoder):
    """Offline locality-to-coordinate lookup backed by a user-supplied CSV gazetteer."""

    def __init__(
        self,
        gazetteer_path: str | Path,
        cache: Optional[GeoCache] = None,
    ) -> None:
        super().__init__(cache=cache)
        self.gazetteer_path = Path(gazetteer_path)
        if not self.gazetteer_path.is_file():
            raise FileNotFoundError(f"Gazetteer CSV not found: {self.gazetteer_path}")
        self._index: dict[str, GeocodeResult] = {}
        self._load_csv()

    def _load_csv(self) -> None:
        with self.gazetteer_path.open("r", encoding="utf-8-sig", newline="") as fh:
            reader = csv.DictReader(fh)
            for row in reader:
                lowered = {k.strip().lower(): (v or "").strip() for k, v in row.items() if k}
                name = (
                    lowered.get("name")
                    or lowered.get("locality")
                    or lowered.get("verbatimlocality")
                    or lowered.get("place")
                    or ""
                )
                lat_s = (
                    lowered.get("latitude")
                    or lowered.get("lat")
                    or lowered.get("decimallatitude")
                    or ""
                )
                lon_s = (
                    lowered.get("longitude")
                    or lowered.get("lon")
                    or lowered.get("lng")
                    or lowered.get("decimallongitude")
                    or ""
                )
                if not (name and lat_s and lon_s):
                    continue
                unc_s = lowered.get("uncertainty_m") or lowered.get("coordinateuncertaintyinmeters") or ""
                unc = float(unc_s) if unc_s else None
                key = re.sub(r"\s+", " ", name.lower())
                self._index[key] = GeocodeResult(
                    latitude=round(float(lat_s), 6),
                    longitude=round(float(lon_s), 6),
                    uncertainty_m=unc,
                    provider="gazetteer",
                    matched_name=name,
                )

    def _query_remote(self, query: str) -> Optional[GeocodeResult]:
        key = re.sub(r"\s+", " ", query.strip().lower())
        if key in self._index:
            return self._index[key]
        # Also try matching the leading comma-separated locality token
        head = key.split(",")[0].strip()
        return self._index.get(head)


def create_geocoder(config: GeocodingConfig) -> Optional[BaseGeocoder]:
    """Instantiate configured geocoder or return None if geocoding is disabled."""
    if not config.enabled:
        return None
    cache = GeoCache(config.cache_path)
    if config.provider == "gazetteer":
        if not config.gazetteer_path:
            raise ValueError("Gazetteer provider selected but `geocoding.gazetteer_path` is missing.")
        return LocalGazetteerGeocoder(gazetteer_path=config.gazetteer_path, cache=cache)
    amap_key = config.resolve_amap_key()
    nominatim = NominatimGeocoder(
        user_agent=config.user_agent,
        timeout_s=config.timeout_s,
        cache=cache,
    )
    if config.provider == "amap":
        if not amap_key:
            raise ValueError("Amap geocoder selected but `amap_api_key` / AMAP_API_KEY is missing.")
        return AmapGeocoder(api_key=amap_key, timeout_s=config.timeout_s, cache=cache)
    if config.provider == "auto":
        amap = AmapGeocoder(api_key=amap_key, timeout_s=config.timeout_s, cache=cache) if amap_key else None
        return AutoRoutingGeocoder(nominatim=nominatim, amap=amap, cache=cache)
    return nominatim
