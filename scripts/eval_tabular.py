"""Offline benchmark of occsift.tabular on real heterogeneous Chinese ecological survey tables."""

from __future__ import annotations

import argparse
import json
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from occsift.config import OccSiftConfig  # noqa: E402
from occsift.postprocess.export import export_darwin_core_csv, export_geojson  # noqa: E402
from occsift.parsers.tabular import extract_tabular_file  # noqa: E402

TABLES_DIR = ROOT / "examples" / "sample_raw" / "tables"
DEFAULT_OUT_DIR = ROOT / "benchmarks" / "runs" / "tabular_benchmark_v1"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out-dir", type=Path, default=DEFAULT_OUT_DIR)
    args = parser.parse_args()
    OUT_DIR = args.out_dir.resolve()
    cfg = OccSiftConfig()
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    files = sorted(p for p in TABLES_DIR.iterdir() if p.is_file() and p.suffix.lower() in {".xls", ".xlsx", ".csv"})
    rows: list[dict[str, Any]] = []
    tot_records = 0
    tot_geo = 0
    tot_valid_wgs = 0
    tot_nonempty_sp = 0
    tot_nonempty_loc = 0
    tot_elapsed = 0.0

    with tempfile.TemporaryDirectory() as tmpdir:
        tmp = Path(tmpdir)
        for path in files:
            t0 = time.monotonic()
            records = extract_tabular_file(path, cfg)
            elapsed = round(time.monotonic() - t0, 3)

            n = len(records)
            n_geo = sum(1 for r in records if r.decimal_latitude is not None and r.decimal_longitude is not None)
            n_valid = sum(
                1
                for r in records
                if r.decimal_latitude is not None
                and r.decimal_longitude is not None
                and -90.0 <= r.decimal_latitude <= 90.0
                and -180.0 <= r.decimal_longitude <= 180.0
                and not (r.decimal_latitude == 0.0 and r.decimal_longitude == 0.0)
            )
            n_sp = sum(1 for r in records if (r.scientific_name or "").strip())
            n_loc = sum(1 for r in records if (r.verbatim_locality or "").strip())
            n_unique_sp = len({r.scientific_name for r in records if (r.scientific_name or "").strip()})

            # Verify DwC CSV + GeoJSON export round-trip
            csv_path = export_darwin_core_csv(records, tmp / f"{path.stem}_dwc.csv")
            gj_path = export_geojson(records, tmp / f"{path.stem}.geojson")
            gj = json.loads(gj_path.read_text(encoding="utf-8"))
            roundtrip_ok = csv_path.is_file() and csv_path.stat().st_size > 0 and len(gj.get("features", [])) == n_geo

            rows.append(
                {
                    "file": path.name,
                    "format": path.suffix.lower().lstrip("."),
                    "records": n,
                    "georeferenced": n_geo,
                    "valid_wgs84": n_valid,
                    "nonempty_species": n_sp,
                    "nonempty_locality": n_loc,
                    "unique_species": n_unique_sp,
                    "elapsed_s": elapsed,
                    "llm_tokens": 0,
                    "roundtrip_export_ok": roundtrip_ok,
                    "qc_pass": sum(1 for r in records if r.qc_status == "pass"),
                    "qc_warning": sum(1 for r in records if r.qc_status == "warning"),
                    "qc_fail": sum(1 for r in records if r.qc_status == "fail"),
                }
            )
            tot_records += n
            tot_geo += n_geo
            tot_valid_wgs += n_valid
            tot_nonempty_sp += n_sp
            tot_nonempty_loc += n_loc
            tot_elapsed += elapsed

    summary = {
        "benchmark": "tabular_benchmark_v1",
        "source_dir": "examples/sample_raw/tables",
        "total_files": len(rows),
        "total_records": tot_records,
        "total_georeferenced": tot_geo,
        "total_valid_wgs84": tot_valid_wgs,
        "total_nonempty_species": tot_nonempty_sp,
        "total_nonempty_locality": tot_nonempty_loc,
        "total_elapsed_s": round(tot_elapsed, 3),
        "total_llm_tokens": 0,
        "all_roundtrip_ok": all(r["roundtrip_export_ok"] for r in rows),
        "files": rows,
    }
    (OUT_DIR / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    lines = [
        "# Heterogeneous Ecological Survey Tabular Benchmark (`tabular_benchmark_v1`)",
        "",
        f"- **Engine:** `occsift.tabular.extract_tabular_file` (deterministic, **0 LLM tokens**)",
        f"- **Files:** {len(rows)} real Chinese ecological survey tables (`.xls` + `.xlsx`)",
        f"- **Total Records:** **{tot_records:,}** (`{tot_valid_wgs:,}/{tot_records:,}` valid WGS84, `{tot_nonempty_sp:,}/{tot_records:,}` scientific names, `{tot_nonempty_loc:,}/{tot_records:,}` localities)",
        f"- **Total Elapsed:** `{tot_elapsed:.2f} s` | **Round-trip DwC CSV + GeoJSON Export:** `{'PASS' if summary['all_roundtrip_ok'] else 'FAIL'}`",
        "",
        "| File | Format | Records | Georef | Valid WGS84 | Unique Species | Non-empty Loc | QC pass/warn/fail | Time (s) | Tokens | Export OK |",
        "|---|---|---:|---:|---:|---:|---:|---|---:|---:|:---:|",
    ]
    for r in rows:
        lines.append(
            f"| `{r['file']}` | `{r['format']}` | {r['records']} | {r['georeferenced']} | {r['valid_wgs84']} | "
            f"{r['unique_species']} | {r['nonempty_locality']} | {r['qc_pass']}/{r['qc_warning']}/{r['qc_fail']} | "
            f"{r['elapsed_s']:.2f} | 0 | {'yes' if r['roundtrip_export_ok'] else 'no'} |"
        )
    (OUT_DIR / "README.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"TABULAR: files={len(rows)} records={tot_records} valid_wgs84={tot_valid_wgs} tokens=0 elapsed={tot_elapsed:.2f}s roundtrip={summary['all_roundtrip_ok']}")
    return 0 if summary["all_roundtrip_ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
