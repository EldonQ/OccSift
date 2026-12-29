#!/usr/bin/env python3
"""Batch-extract species occurrence records from local PDFs/DOCX/TXT/XML/tables in data/raw/papers/.

Uses OccSift's built-in MinerU layout/OCR parser + PointAgent LLM engine, with SHA-256
caching, resumable per-file checkpoints, and merged Darwin Core CSV / GeoJSON / review
ledger exports under data/outputs/batch_papers/.

Usage:
    python scripts/batch_extract_papers.py
    python scripts/batch_extract_papers.py --input-dir data/raw/papers/zh_batch --workers 3
    python scripts/batch_extract_papers.py --bypass-proxy --workers 2
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from occsift.agents.point_agent import run_point_agent  # noqa: E402
from occsift.config import OccSiftConfig  # noqa: E402
from occsift.llm.clients import create_llm_client  # noqa: E402
from occsift.parsers.document import parse_document  # noqa: E402
from occsift.postprocess.export import export_darwin_core_csv, export_geojson, export_json  # noqa: E402
from occsift.schemas import OccurrenceRecord  # noqa: E402

SUPPORTED_EXTS = {".pdf", ".docx", ".txt", ".md", ".xml", ".jats"}


def discover_files(input_dir: Path) -> list[Path]:
    files: list[Path] = []
    for p in sorted(input_dir.rglob("*")):
        if not p.is_file():
            continue
        if "oa_pdf_corpus" in p.parts:
            continue
        if p.suffix.lower() in SUPPORTED_EXTS:
            files.append(p)
    return files


def process_one(
    file_path: Path,
    out_dir: Path,
    *,
    bypass_proxy: bool,
    force: bool,
) -> dict[str, Any]:
    stem = file_path.stem
    item_dir = out_dir / "per_file" / stem
    occ_p = item_dir / "occurrences.json"
    pts_p = item_dir / "points.json"
    meta_p = item_dir / "run_meta.json"

    if not force and occ_p.is_file() and meta_p.is_file():
        meta = json.loads(meta_p.read_text(encoding="utf-8"))
        if meta.get("status") == "ok":
            return meta

    item_dir.mkdir(parents=True, exist_ok=True)
    cfg = OccSiftConfig()
    cfg.mineru.enabled = True
    cfg.mineru.is_ocr = True
    cfg.mineru.bypass_proxy = bypass_proxy

    t0 = time.perf_counter()
    try:
        doc = parse_document(file_path, mineru_config=cfg.mineru if file_path.suffix.lower() == ".pdf" else None)
        parse_s = time.perf_counter() - t0
        t1 = time.perf_counter()
        llm = create_llm_client(cfg.llm)
        records, ledger = run_point_agent(doc, llm, max_calls=12, allow_read=True, max_reads=2)
        agent_s = time.perf_counter() - t1

        export_json(records, occ_p)
        pts_p.write_text(json.dumps(ledger, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        pts = ledger.get("points", [])
        meta = {
            "file": file_path.name,
            "path": str(file_path),
            "pages": len(doc.pages),
            "chars": sum(len(p.text.strip()) for p in doc.pages),
            "tables": sum(1 for b in doc.blocks if b.block_type == "table"),
            "mentions": len(pts),
            "linked": sum(1 for p in pts if p.get("status") == "linked"),
            "excluded": sum(1 for p in pts if p.get("status") == "excluded"),
            "review": sum(1 for p in pts if p.get("status") == "review"),
            "records": len(records),
            "tokens": int(ledger.get("total_tokens", 0) or 0),
            "parse_s": round(parse_s, 2),
            "agent_s": round(agent_s, 2),
            "model": cfg.llm.model,
            "status": "ok",
            "error": None,
        }
    except Exception as exc:
        meta = {
            "file": file_path.name,
            "path": str(file_path),
            "status": "error",
            "error": f"{type(exc).__name__}: {exc}",
            "parse_s": round(time.perf_counter() - t0, 2),
            "agent_s": 0.0,
            "records": 0,
            "review": 0,
            "tokens": 0,
        }

    meta_p.write_text(json.dumps(meta, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return meta


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input-dir", type=Path, default=ROOT / "data" / "raw" / "papers")
    parser.add_argument("--out-dir", type=Path, default=ROOT / "data" / "outputs" / "batch_papers")
    parser.add_argument("--workers", type=int, default=3)
    parser.add_argument("--bypass-proxy", action="store_true")
    parser.add_argument("--force", action="store_true", help="Re-run files even if cached output exists.")
    args = parser.parse_args()

    files = discover_files(args.input_dir)
    if not files:
        print(f"No user documents found in {args.input_dir} (excluding oa_pdf_corpus/).")
        print("Drop your Chinese/scanned PDFs into data/raw/papers/ and re-run this script.")
        return 0

    args.out_dir.mkdir(parents=True, exist_ok=True)
    print(f"Running OccSift (Built-in MinerU OCR + PointAgent) on {len(files)} file(s) (workers={args.workers})...", flush=True)
    results: list[dict[str, Any]] = []
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        futs = {
            pool.submit(process_one, f, args.out_dir, bypass_proxy=args.bypass_proxy, force=args.force): f
            for f in files
        }
        for i, fut in enumerate(as_completed(futs), 1):
            meta = fut.result()
            results.append(meta)
            print(
                f"  [{i}/{len(files)}] {meta['file']} -> {meta['status']} "
                f"rec={meta.get('records', 0)} rev={meta.get('review', 0)} "
                f"tok={meta.get('tokens', 0)} ({meta.get('parse_s', 0)}s+{meta.get('agent_s', 0)}s)"
                + (f" ERR={meta.get('error')}" if meta.get("error") else ""),
                flush=True,
            )

    # Merge all extracted occurrences and review items across the batch
    all_records: list[OccurrenceRecord] = []
    all_reviews: list[dict[str, Any]] = []
    for meta in sorted(results, key=lambda x: x["file"]):
        if meta.get("status") != "ok":
            continue
        stem = Path(meta["path"]).stem
        item_dir = args.out_dir / "per_file" / stem
        occ_p = item_dir / "occurrences.json"
        pts_p = item_dir / "points.json"
        if occ_p.is_file():
            all_records.extend(OccurrenceRecord.model_validate(x) for x in json.loads(occ_p.read_text(encoding="utf-8")))
        if pts_p.is_file():
            ledger = json.loads(pts_p.read_text(encoding="utf-8"))
            for pt in ledger.get("points", []):
                if pt.get("status") == "review":
                    all_reviews.append({"file": meta["file"], **pt})

    export_darwin_core_csv(all_records, args.out_dir / "merged_occurrences_dwc.csv")
    export_geojson(all_records, args.out_dir / "merged_occurrences.geojson")
    export_json(all_records, args.out_dir / "merged_occurrences.json")
    (args.out_dir / "merged_review_queue.json").write_text(
        json.dumps(all_reviews, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    with (args.out_dir / "batch_summary.csv").open("w", encoding="utf-8-sig", newline="") as fh:
        cols = ["file", "status", "pages", "chars", "tables", "mentions", "linked", "excluded", "review", "records", "tokens", "parse_s", "agent_s", "error"]
        w = csv.DictWriter(fh, fieldnames=cols, extrasaction="ignore")
        w.writeheader()
        w.writerows(sorted(results, key=lambda x: x["file"]))

    ok_cnt = sum(1 for r in results if r["status"] == "ok")
    print(f"\nDone! {ok_cnt}/{len(results)} files succeeded | {len(all_records)} occurrence records | {len(all_reviews)} review items")
    print(f"Merged outputs written to: {args.out_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
