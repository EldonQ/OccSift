"""Offline regression cases. No benchmark or Natural Earth downloads required."""

import csv
import json
from pathlib import Path

import pytest
from typer.testing import CliRunner

pytest.importorskip("pyproj")
pytest.importorskip("shapefile")
pytest.importorskip("shapely", minversion="2.0")
pytest.importorskip("PIL")

from shapely.geometry import box

from occsift.cli import app
from occsift.geo.reference import Atlas, Region, reference_files
from occsift.postprocess import spatial_report
from occsift.postprocess.spatial import Site, read_sites, screen, summarize


@pytest.fixture
def atlas():
    return Atlas(box(10, 20, 40, 40), [
        (Region("CN", "China", "Yunnan", ("云南省",)), box(10, 20, 25, 40)),
        (Region("CN", "China", "Fujian", ("福建省",)), box(25, 20, 40, 40)),
    ])


def point(lon, name="Species a", **opts):
    return Site("doc", f"{name}-{lon}", "occurrence", name, 28, lon, **opts)


def test_matching_uses_source_not_rejected_or_next_locality(atlas):
    a = point(15, locality="云南省某村")
    b = point(15, locality="China • Yunnan Province")
    c = point(15, raw="28.000, 15.000", quote="specimen (28.000, 15.000). China: Fujian Province: next")
    d = point(15, locality="Fujian Province")
    d.kind = "review"
    screen([a, b, c, d], atlas)
    assert a.area_check == b.area_check == "match"
    assert a.status == b.status == "consistent"
    assert c.area_check == d.area_check == "unknown"
    assert c.status == d.status == "limited"
    assert d.other_records_here == 3


def test_same_city_reference_and_disagreement_do_not_move_point(atlas):
    outside = point(22, locality="Fujian Province, Zhangzhou City")
    inside = point(33, name="Other species", locality="Zhangzhou City, Fujian Province")
    screen([outside, inside], atlas)
    assert outside.flags == ["region", "swap"]
    assert outside.comparison["label"] == "same_city"
    assert outside.comparison["id"] == inside.id
    assert outside.lon == 22 and outside.lat == 28
    assert inside.status == "consistent"


def test_geographic_buffer_is_not_evidence(atlas):
    border = point(24.99, province="Fujian")
    wide = point(24.8, province="Fujian", uncertainty_m=35000)
    coarse = point(24.95, province="Fujian", raw="28.0, 24.95")
    land = point(19, locality="intertidal seawater")
    coast = point(10.01, locality="seawater")
    sea = point(1, locality="seawater", country="China")
    forest = point(2, locality="Forest")
    screen([border, wide, coarse, land, coast, sea, forest], atlas)
    assert border.area_check == wide.area_check == coarse.area_check == "buffer"
    assert coarse.radius_km > 10 and coarse.uncertainty_m is None
    assert wide.radius_km == 35
    assert land.flags == forest.flags == ["habitat"]
    assert coast.surface == "coastal" and coast.status == "limited"
    assert sea.area_check == "offshore" and sea.habitat_check == "match" and not sea.flags


@pytest.mark.parametrize(("lat", "lon", "flag"), [
    (0, 0, "zero"), (92, 8, "bounds"), (None, 3, "missing"), (float("nan"), 17, "missing"),
])
def test_invalid_points_are_kept_unmapped(atlas, lat, lon, flag):
    row = Site("doc", "r", "occurrence", "Taxon", lat, lon)
    screen([row], atlas)
    assert row.flags == [flag]
    assert summarize([row])["mapped"] == 0


def test_hemispheres_datum_and_uncertainty(atlas):
    flipped = point(-15, locality="Yunnan Province")
    other = point(20, datum="NAD27")
    raw = point(15, raw="28.000, 16.000")
    screen([flipped, other, raw], atlas)
    assert "flip_lon" in flipped.flags
    assert other.flags == ["datum"] and not other.surface
    assert raw.flags == ["raw_mismatch"]
    assert atlas.locate(179.999, 15, 5)[0] == "uncertain"


def test_neighbors_count_distinct_coordinates_per_document_and_taxon(atlas):
    cluster = [point(x) for x in [14, 14, 14.01, 14.02, 18]]
    other = point(18.001)
    other.doc = "other"
    few = [point(x, "Second species") for x in [14, 14, 14.01, 19]]
    screen(cluster + few + [other], atlas)
    assert cluster[-1].flags == ["isolated"]
    assert cluster[-1].comparison["id"] == cluster[-2].id
    assert not any(s.flags for s in cluster[:-1] + few + [other])
    assert few[-1].median_km is None and other.peer_km is None
    assert 0.9 < cluster[0].peer_km < 1.1


def write_sample(path: Path):
    path.mkdir(exist_ok=True)
    (path / "occurrences.json").write_text(json.dumps([
        dict(doc_id="x", record_id="r", scientific_name="=test", decimal_longitude=120.79,
             decimal_latitude=40.6, verbatim_quote="</script><script>bad()</script>"),
        dict(doc_id="x", record_id="n", scientific_name="No coordinates"),
    ]), encoding="utf-8")
    ledger = {"doc_id": "x", "points": [
        dict(id=1, block="same", status="linked", records=["r"], lat=40.60, lon=120.79),
        dict(id=2, block="same", status="review", lat=36.06, lon=120.34, raw="120.34° E, 36.06° N",
             quote="ibid. (120.34° E, 36.06° N)", rejected_candidate={"locality": "Yunnan Province"}),
        dict(id=3, block="new", status="review", lat=40, lon=100, raw="40, 100", quote="ibid. (40, 100)"),
        dict(id=4, block="new", status="excluded", lat=30, lon=100),
    ]}
    (path / "points.json").write_text(json.dumps(ledger), encoding="utf-8")


def test_ledger_scope_duplicate_runs_and_ibid(tmp_path):
    write_sample(tmp_path / "first")
    sites, meta = read_sites([tmp_path, tmp_path / "first" / "occurrences.json"])
    assert len(sites) == 4 and meta["ledger"]["excluded"] == 1
    assert sites[2].kind == "review" and sites[2].flags == ["ibid_gap"]
    assert sites[2].comparison["km"] == pytest.approx(505.484, abs=.002)
    assert not sites[3].flags
    write_sample(tmp_path / "second")
    with pytest.raises(ValueError, match="repeated"):
        read_sites([tmp_path])


def test_cli_offline_and_portable_exports(tmp_path, monkeypatch, atlas):
    source = tmp_path / "example"
    write_sample(source)
    original = {f: f.read_bytes() for f in source.iterdir()}
    with pytest.raises(ValueError, match="--download"):
        reference_files(tmp_path, False, False)
    monkeypatch.setattr(spatial_report, "reference_files", lambda *_: {})
    monkeypatch.setattr(Atlas, "load", lambda *_: atlas)
    out = tmp_path / "out"
    result = CliRunner().invoke(app, ["spatial", str(source), "-o", str(out)])
    assert result.exit_code == 0, result.exception
    assert all(f.read_bytes() == raw for f, raw in original.items())
    summary = json.loads((out / "summary.json").read_text("utf-8"))
    assert summary["occurrence"]["rows"] == summary["review"]["rows"] == 2
    geo = json.loads((out / "spatial.geojson").read_text("utf-8"))["features"]
    assert geo[0]["geometry"]["coordinates"] == [120.79, 40.6]
    assert geo[1]["geometry"] is None
    with (out / "spatial.csv").open(encoding="utf-8-sig") as fh:
        table = list(csv.DictReader(fh))
    assert len(table) == 4 and table[0]["name"] == "'=test"
    html = (out / "map.html").read_text("utf-8")
    assert "<script>bad()" not in html and "__SPATIAL_DATA__" not in html
    assert "ibid_gap" in html and r"\u003c/script>" in html
