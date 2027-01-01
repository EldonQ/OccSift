"""Replay controlled coordinate changes on copies of spatially matched exports."""

import argparse
import json
from collections import Counter
from dataclasses import replace
from pathlib import Path

from occsift.geo.reference import Atlas, reference_files
from occsift.postprocess.spatial import read_sites, screen_site


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("sources", type=Path, nargs="+")
    parser.add_argument("--reference-dir", type=Path, default=Path(".cache/spatial"))
    parser.add_argument("--out", type=Path, default=Path("output/spatial/perturbations.json"))
    args = parser.parse_args()
    atlas = Atlas.load(reference_files(args.reference_dir, download=False, relief=False))
    sites, _ = read_sites(args.sources)
    matched = []
    results = {k: Counter() for k in ("flip_lon", "flip_lat", "swap")}
    for site in sites:
        if site.kind != "occurrence":
            continue
        baseline = replace(site, flags=[])
        screen_site(baseline, atlas)
        if baseline.area_check != "match":
            continue
        x, y = site.lon, site.lat
        matched.append((x, y))
        for rule, lon, lat in [("flip_lon", -x, y), ("flip_lat", x, -y), ("swap", y, x)]:
            if abs(lat) > 90 or (lon, lat) == (x, y):
                continue
            altered = replace(site, lon=lon, lat=lat, flags=[])
            screen_site(altered, atlas)
            counts = results[rule]
            counts["valid_transforms"] += 1
            counts["specific_hint" if rule in altered.flags else "no_hint_" + altered.area_check] += 1
    report = {
        "protocol": "Use area-matched rows. Change decimal coordinates only. Exclude no-ops and out-of-bounds swaps. "
                    "Count the exact transformation hint, ignoring generic mismatches. Not an estimate of field accuracy.",
        "baseline_rows": len(matched),
        "baseline_unique_coordinates": len(set(matched)),
        "experiments": results,
    }
    args.out.parent.mkdir(exist_ok=True, parents=True)
    args.out.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
