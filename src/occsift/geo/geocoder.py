"""Offline local CSV gazetteer lookup with disk JSON caching (no external map APIs)."""

from __future__ import annotations

import csv
import json
import re
from abc import ABC, abstractmethod
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from occsift.config import GeocodingConfig


@dataclass(frozen=True)
class GeocodeResult:
    """Matched gazetteer point with estimated spatial uncertainty radius."""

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
    """Abstract offline locality lookup with cache support."""

    def __init__(self, cache: Optional[GeoCache] = None) -> None:
        self.cache = cache

    @abstractmethod
    def _query_remote(self, query: str) -> Optional[GeocodeResult]:
        """Look up a single normalized locality query."""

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
    """Instantiate the offline local CSV gazetteer lookup, or return None if disabled."""
    if not config.enabled:
        return None
    cache = GeoCache(config.cache_path)
    if not config.gazetteer_path:
        raise ValueError("Offline gazetteer enabled but `geocoding.gazetteer_path` is missing.")
    return LocalGazetteerGeocoder(gazetteer_path=config.gazetteer_path, cache=cache)
