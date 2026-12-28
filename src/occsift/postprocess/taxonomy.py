"""Optional taxon-agnostic taxonomic name resolution against the GBIF Backbone."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

import httpx

from occsift.config import TaxonomyConfig
from occsift.schemas import OccurrenceRecord


def normalize_scientific_name(name: str) -> str:
    cleaned = re.sub(r"\([A-Z][A-Za-z-]+\)", " ", name)
    cleaned = re.sub(r"\b(?:sp|ssp|subsp)\.?\s+nov\.?", " ", cleaned, flags=re.IGNORECASE)
    return " ".join(cleaned.split())


def normalize_taxon_query(name: str) -> str:
    """Fix minor OCR spacing glitches (e.g., 'Lipiniellasp.' -> 'Lipiniella sp.') before lookup."""
    cleaned = normalize_scientific_name(name)
    cleaned = re.sub(r"([a-z])(spp?\.)$", r"\1 \2", cleaned, flags=re.IGNORECASE)
    return cleaned


@dataclass(frozen=True)
class TaxonMatchResult:
    """Normalized taxonomic backbone match returned by GBIF."""

    accepted_name: Optional[str]
    taxon_rank: Optional[str]
    kingdom: Optional[str]
    usage_key: Optional[int]
    match_type: str


class GBIFTaxonomyResolver:
    """Resolves extracted scientific names against GBIF Species Match API with disk caching."""

    API_URL = "https://api.gbif.org/v1/species/match"

    def __init__(
        self,
        config: TaxonomyConfig,
        http_client: Optional[httpx.Client] = None,
    ) -> None:
        self.config = config
        self._external_client = http_client
        self._cache_path = Path(config.cache_path)
        self._cache: dict[str, dict[str, object]] = {}
        if self._cache_path.is_file():
            try:
                self._cache = json.loads(self._cache_path.read_text(encoding="utf-8"))
            except Exception:
                self._cache = {}

    def _save_cache(self) -> None:
        self._cache_path.parent.mkdir(parents=True, exist_ok=True)
        self._cache_path.write_text(
            json.dumps(self._cache, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

    def resolve(self, scientific_name: str) -> Optional[TaxonMatchResult]:
        """Resolve a single scientific name; returns None if network fails."""
        query = normalize_taxon_query(scientific_name)
        if not query or not re.search(r"[A-Za-z]", query):
            return None

        cache_key = query.lower()
        if cache_key in self._cache:
            entry = self._cache[cache_key]
            return TaxonMatchResult(
                accepted_name=entry.get("accepted_name"),  # type: ignore[arg-type]
                taxon_rank=entry.get("taxon_rank"),  # type: ignore[arg-type]
                kingdom=entry.get("kingdom"),  # type: ignore[arg-type]
                usage_key=entry.get("usage_key"),  # type: ignore[arg-type]
                match_type=str(entry.get("match_type", "NONE")),
            )

        close_after = self._external_client is None
        client = self._external_client or httpx.Client(timeout=self.config.timeout_s)
        try:
            resp = client.get(self.API_URL, params={"name": query})
            resp.raise_for_status()
            data = resp.json()
        except Exception:
            return None
        finally:
            if close_after:
                client.close()

        match_type = str(data.get("matchType") or "NONE").upper()
        if match_type == "NONE":
            result = TaxonMatchResult(
                accepted_name=None,
                taxon_rank=None,
                kingdom=None,
                usage_key=None,
                match_type="NONE",
            )
        else:
            accepted = (
                data.get("canonicalName")
                or data.get("species")
                or data.get("genus")
                or data.get("scientificName")
            )
            usage_key = data.get("usageKey")
            result = TaxonMatchResult(
                accepted_name=str(accepted) if accepted else None,
                taxon_rank=str(data["rank"]) if data.get("rank") else None,
                kingdom=str(data["kingdom"]) if data.get("kingdom") else None,
                usage_key=int(usage_key) if usage_key is not None else None,
                match_type=match_type,
            )

        self._cache[cache_key] = {
            "accepted_name": result.accepted_name,
            "taxon_rank": result.taxon_rank,
            "kingdom": result.kingdom,
            "usage_key": result.usage_key,
            "match_type": result.match_type,
        }
        self._save_cache()
        return result

    def enrich_records(self, records: list[OccurrenceRecord]) -> list[OccurrenceRecord]:
        """Attach GBIF taxonomic metadata to a list of OccurrenceRecords in place."""
        for rec in records:
            match = self.resolve(rec.scientific_name)
            if match is None:
                continue
            rec.accepted_scientific_name = match.accepted_name
            rec.taxon_rank = match.taxon_rank
            rec.kingdom = match.kingdom
            rec.gbif_usage_key = match.usage_key
            rec.taxon_match_type = match.match_type
        return records
