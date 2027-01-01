"""Portable outputs for the spatial command. No remote map tiles or document uploads."""

from __future__ import annotations

import base64
import csv
import io
import json
import zipfile
from dataclasses import asdict
from pathlib import Path

import shapely
import shapefile
from PIL import Image

from occsift.geo.reference import Atlas, reference_files
from occsift.postprocess.spatial import BUFFER_KM, GAP_FACTOR, GAP_KM, Site, read_sites, screen, summarize


def _json(data) -> str:
    return json.dumps(data, ensure_ascii=False, allow_nan=False, separators=(",", ":"))


def _relief(path: Path) -> str:
    with zipfile.ZipFile(path) as z:
        with Image.open(io.BytesIO(z.read("HYP_50M_SR_W.tif"))) as image:
            buf = io.BytesIO()
            image.save(buf, "JPEG", quality=82)
    return base64.b64encode(buf.getvalue()).decode("ascii")


def _places(path: Path) -> list:
    with shapefile.Reader(str(path)) as reader:
        return sorted([r.SCALERANK, round(r.LONGITUDE, 4), round(r.LATITUDE, 4), r.NAME_ZH or r.NAME]
                      for r in reader.iterRecords(fields=["SCALERANK", "LONGITUDE", "LATITUDE", "NAME_ZH", "NAME"]))


def _table_row(site: Site) -> dict:
    row = asdict(site)
    row["flags"] = "|".join(site.flags)
    comparison = row.pop("comparison")
    for key in ("label", "id", "lon", "lat", "locality", "map_label", "km"):
        row["comparison_" + key] = comparison.get(key)
    # Quotes and names can be untrusted spreadsheet input.
    for key, value in row.items():
        if isinstance(value, str) and value.lstrip().startswith(("=", "+", "-", "@")):
            row[key] = "'" + value
    return row


def export_report(out: Path, sites: list[Site], summary: dict, atlas: Atlas, files: dict) -> None:
    out.mkdir(parents=True, exist_ok=True)
    (out / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    with (out / "spatial.csv").open("w", encoding="utf-8-sig", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=_table_row(Site("", "", "", "", None, None)).keys())
        writer.writeheader()
        writer.writerows(_table_row(s) for s in sites)
    features = [{"type": "Feature", "geometry": {"type": "Point", "coordinates": [s.lon, s.lat]}
                 if s.surface else None, "properties": asdict(s)} for s in sites]
    (out / "spatial.geojson").write_text(_json({"type": "FeatureCollection", "features": features}), encoding="utf-8")

    # Only simplify the map. All checks above use the original polygons.
    coast = shapely.to_geojson(shapely.set_precision(atlas.land.simplify(0.015, preserve_topology=False), 0.0001))
    display = {"summary": summary, "rows": [f["properties"] for f in features],
               "places": _places(files["places"]) if "places" in files else [],
               "coast": json.loads(coast), "relief": _relief(files["relief"]) if "relief" in files else ""}
    template = Path(__file__).with_name("spatial_map.html").read_text(encoding="utf-8")
    html = template.replace("__SPATIAL_DATA__", _json(display).replace("<", r"\u003c"))
    (out / "map.html").write_text(html, encoding="utf-8")


def run_spatial(sources: list[Path], out: Path, cache: Path, download: bool, relief: bool) -> dict:
    sites, summary = read_sites(sources)
    files = reference_files(cache, download, relief)
    atlas = Atlas.load(files)
    screen(sites, atlas)
    summary.update(
        inputs=[p.parent.name if p.name == "occurrences.json" else p.name for p in sources],
        occurrence=summarize([s for s in sites if s.kind == "occurrence"]),
        review=summarize([s for s in sites if s.kind == "review"]),
        parameters={"base_buffer_km": BUFFER_KM, "gap_km": GAP_KM, "gap_factor": GAP_FACTOR,
                    "reference": "Natural Earth 10m 5.1.1", "relief": relief},
    )
    export_report(out, sites, summary, atlas, files)
    return summary
