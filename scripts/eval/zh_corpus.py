#!/usr/bin/env python3
"""Batch-run OccSift (Built-in MinerU OCR + PointAgent) across the 100+ Chinese CSCD OA PDF corpus.

Reads data/raw/papers/zh_oa_corpus/manifest.csv, runs OccSift end-to-end with resumable
per-paper checkpoints and SHA-256 MinerU caching, merges all extracted occurrences into
Darwin Core CSV / GeoJSON / review ledger under data/outputs/zh_oa_batch/, and saves a
comprehensive Chinese-literature stress & telemetry report to:
  benchmarks/runs/zh_corpus_eval.json
"""

from __future__ import annotations

import argparse
import csv
import json
import re
import sys
import time
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

from occsift.agents.point_agent import run_point_agent  # noqa: E402
from occsift.config import OccSiftConfig  # noqa: E402
from occsift.llm.clients import create_llm_client  # noqa: E402
from occsift.parsers.document import parse_document  # noqa: E402
from occsift.postprocess.export import export_darwin_core_csv, export_geojson, export_json  # noqa: E402
from occsift.schemas import OccurrenceRecord, ParsedDocument  # noqa: E402

MANIFEST_PATH = ROOT / "data" / "raw" / "papers" / "zh_oa_corpus" / "manifest.csv"
OUT_ROOT = ROOT / "data" / "outputs" / "zh_oa_batch"
SUMMARY_OUT = ROOT / "benchmarks" / "runs" / "zh_corpus_eval.json"

CJK_RE = re.compile(r"[\u4e00-\u9fff]")
LATIN_BINOMIAL_RE = re.compile(r"[A-Z][a-z]+\s+[a-z][a-z-]+")
ZH_COORD_LABEL_RE = re.compile(r"北纬|南纬|东经|西经")
DMS_RE = re.compile(r"[°º]\s*\d{1,2}\s*[′'’]\s*\d")
DDM_RE = re.compile(r"[°º]\s*\d{1,2}(?:\.\d+)?\s*[′'’](?!\s*\d)")


def load_manifest() -> list[dict[str, str]]:
    if not MANIFEST_PATH.is_file():
        raise FileNotFoundError(f"Chinese corpus manifest not found: {MANIFEST_PATH}")
    with MANIFEST_PATH.open("r", encoding="utf-8-sig", newline="") as fh:
        return [
            r for r in csv.DictReader(fh)
            if r.get("status") in {"downloaded", "cached", "ok"} and (ROOT / r["pdf_path"]).is_file()
        ]


def run_one(row: dict[str, str], *, bypass_proxy: bool = False) -> dict[str, Any]:
    pid = row["paper_id"]
    pdir = OUT_ROOT / "per_paper" / pid
    occ_p = pdir / "occurrences.json"
    pts_p = pdir / "points.json"
    meta_p = pdir / "run_meta.json"

    if occ_p.is_file() and pts_p.is_file() and meta_p.is_file():
        meta = json.loads(meta_p.read_text(encoding="utf-8"))
        if meta.get("status") == "ok":
            return meta

    pdir.mkdir(parents=True, exist_ok=True)
    pdf_path = ROOT / row["pdf_path"]
    cfg = OccSiftConfig()
    cfg.mineru.enabled = True
    cfg.mineru.is_ocr = True
    cfg.mineru.language = "ch"
    cfg.mineru.bypass_proxy = bypass_proxy

    parsed_cache_dir = OUT_ROOT / "_parsed_mineru"
    parsed_cache_dir.mkdir(parents=True, exist_ok=True)
    parsed_cache_file = parsed_cache_dir / f"{pid}.json"
    parse_time_file = parsed_cache_dir / f"{pid}.time"

    t0 = time.perf_counter()
    try:
        if parsed_cache_file.is_file():
            doc = ParsedDocument.model_validate_json(parsed_cache_file.read_text(encoding="utf-8"))
            parse_s = float(parse_time_file.read_text(encoding="utf-8").strip()) if parse_time_file.is_file() else 0.0
        else:
            doc = parse_document(pdf_path, mineru_config=cfg.mineru)
            parse_s = time.perf_counter() - t0
            parsed_cache_file.write_text(doc.model_dump_json(), encoding="utf-8")
            parse_time_file.write_text(f"{parse_s:.4f}", encoding="utf-8")

        t1 = time.perf_counter()
        llm = create_llm_client(cfg.llm)
        records, ledger = run_point_agent(doc, llm, max_calls=12, allow_read=True, max_reads=2)
        agent_s = time.perf_counter() - t1

        export_json(records, occ_p)
        pts_p.write_text(json.dumps(ledger, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

        pts = ledger.get("points", [])
        tool_counts = Counter()
        for pt in pts:
            for act in pt.get("actions") or []:
                tool_counts[str(act if isinstance(act, str) else act.get("tool") or "other")] += 1

        meta = {
            "paper_id": pid,
            "journal": row["journal"],
            "journal_slug": row["journal_slug"],
            "doi": row["doi"],
            "title": row["title"],
            "expected_role": row["expected_role"],
            "pages": len(doc.pages),
            "chars": sum(len(p.text.strip()) for p in doc.pages),
            "cjk_chars": sum(len(CJK_RE.findall(p.text)) for p in doc.pages),
            "blocks": len(doc.blocks),
            "tables": sum(1 for b in doc.blocks if b.block_type == "table"),
            "mentions": len(pts),
            "linked": sum(1 for p in pts if p.get("status") == "linked"),
            "excluded": sum(1 for p in pts if p.get("status") == "excluded"),
            "review": sum(1 for p in pts if p.get("status") == "review"),
            "records": len(records),
            "calls": int(ledger.get("calls", 0) or 0),
            "total_tokens": int(ledger.get("total_tokens", 0) or 0),
            "tool_counts": dict(tool_counts),
            "parse_s": round(parse_s, 2),
            "agent_s": round(agent_s, 2),
            "total_s": round(parse_s + agent_s, 2),
            "model": cfg.llm.model,
            "status": "ok",
            "error": None,
        }
    except Exception as exc:
        meta = {
            "paper_id": pid,
            "journal": row["journal"],
            "journal_slug": row["journal_slug"],
            "doi": row["doi"],
            "title": row["title"],
            "expected_role": row["expected_role"],
            "status": "error",
            "error": f"{type(exc).__name__}: {exc}",
            "total_s": round(time.perf_counter() - t0, 2),
        }

    meta_p.write_text(json.dumps(meta, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return meta


def summarize(rows: list[dict[str, str]]) -> dict[str, Any]:
    all_records: list[OccurrenceRecord] = []
    all_reviews: list[dict[str, Any]] = []
    metas: list[dict[str, Any]] = []

    ok = err = 0
    tot_pages = tot_chars = tot_cjk = tot_tables = 0
    tot_mentions = tot_linked = tot_excluded = tot_review = tot_calls = tot_tokens = 0
    tot_parse_s = tot_agent_s = 0.0
    excl_reasons = Counter()
    tool_totals = Counter()
    qc_flags = Counter()
    coord_formats = Counter()
    zh_label_coords = 0
    latin_recs = zh_only_recs = 0
    grounded_recs = 0
    invalid_wgs84 = 0
    unique_latin: set[str] = set()
    unique_zh_only: set[str] = set()

    by_journal: dict[str, dict[str, Any]] = defaultdict(
        lambda: {"papers": 0, "ok": 0, "pages": 0, "mentions": 0, "linked": 0, "excluded": 0, "review": 0, "records": 0, "tokens": 0}
    )
    neg_stats = {"papers": 0, "zero_record_papers": 0, "zero_token_papers": 0, "records": 0, "tokens": 0}

    for r in rows:
        pid = r["paper_id"]
        pdir = OUT_ROOT / "per_paper" / pid
        meta_p = pdir / "run_meta.json"
        if not meta_p.is_file():
            continue
        m = json.loads(meta_p.read_text(encoding="utf-8"))
        metas.append(m)
        j = by_journal[r["journal"]]
        j["papers"] += 1
        if m.get("status") != "ok":
            err += 1
            continue
        ok += 1
        j["ok"] += 1
        j["pages"] += m.get("pages", 0)
        j["mentions"] += m.get("mentions", 0)
        j["linked"] += m.get("linked", 0)
        j["excluded"] += m.get("excluded", 0)
        j["review"] += m.get("review", 0)
        j["records"] += m.get("records", 0)
        j["tokens"] += m.get("total_tokens", 0)

        tot_pages += m.get("pages", 0)
        tot_chars += m.get("chars", 0)
        tot_cjk += m.get("cjk_chars", 0)
        tot_tables += m.get("tables", 0)
        tot_mentions += m.get("mentions", 0)
        tot_linked += m.get("linked", 0)
        tot_excluded += m.get("excluded", 0)
        tot_review += m.get("review", 0)
        tot_calls += m.get("calls", 0)
        tot_tokens += m.get("total_tokens", 0)
        tot_parse_s += m.get("parse_s", 0.0)
        tot_agent_s += m.get("agent_s", 0.0)
        for tk, tv in (m.get("tool_counts") or {}).items():
            tool_totals[tk] += tv

        if r.get("expected_role") == "negative_candidate":
            neg_stats["papers"] += 1
            neg_stats["records"] += m.get("records", 0)
            neg_stats["tokens"] += m.get("total_tokens", 0)
            if m.get("records", 0) == 0:
                neg_stats["zero_record_papers"] += 1
            if m.get("total_tokens", 0) == 0:
                neg_stats["zero_token_papers"] += 1

        pts_p = pdir / "points.json"
        if pts_p.is_file():
            ledger = json.loads(pts_p.read_text(encoding="utf-8"))
            for pt in ledger.get("points", []):
                if pt.get("status") == "excluded":
                    excl_reasons[str(pt.get("reason") or "other")] += 1
                elif pt.get("status") == "review":
                    all_reviews.append({"paper_id": pid, "journal": r["journal"], **pt})

        occ_p = pdir / "occurrences.json"
        if occ_p.is_file():
            recs = [OccurrenceRecord.model_validate(x) for x in json.loads(occ_p.read_text(encoding="utf-8"))]
            all_records.extend(recs)
            for rec in recs:
                if rec.grounding_score >= 0.99 or (bool(rec.evidence_spans) and bool(rec.verbatim_quote)):
                    grounded_recs += 1
                if rec.decimal_latitude is None or rec.decimal_longitude is None or not (-90 <= rec.decimal_latitude <= 90 and -180 <= rec.decimal_longitude <= 180):
                    invalid_wgs84 += 1
                for f in rec.qc_flags:
                    qc_flags[f] += 1
                sci = (rec.scientific_name or "").strip()
                if "chinese_only_taxon" in rec.qc_flags or (CJK_RE.search(sci) and not LATIN_BINOMIAL_RE.search(sci)):
                    zh_only_recs += 1
                    unique_zh_only.add(sci)
                else:
                    latin_recs += 1
                    unique_latin.add(sci)
                raw_c = rec.verbatim_coordinates or ""
                if ZH_COORD_LABEL_RE.search(raw_c):
                    zh_label_coords += 1
                if DMS_RE.search(raw_c):
                    coord_formats["DMS"] += 1
                elif DDM_RE.search(raw_c):
                    coord_formats["DDM"] += 1
                else:
                    coord_formats["DD"] += 1

    # Export merged Darwin Core CSV, GeoJSON, Review Queue, and per-paper CSV
    OUT_ROOT.mkdir(parents=True, exist_ok=True)
    export_darwin_core_csv(all_records, OUT_ROOT / "zh_merged_occurrences_dwc.csv")
    export_geojson(all_records, OUT_ROOT / "zh_merged_occurrences.geojson")
    export_json(all_records, OUT_ROOT / "zh_merged_occurrences.json")
    (OUT_ROOT / "zh_merged_review_queue.json").write_text(
        json.dumps(all_reviews, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    with (OUT_ROOT / "zh_batch_summary.csv").open("w", encoding="utf-8-sig", newline="") as fh:
        cols = ["paper_id", "journal", "doi", "title", "expected_role", "status", "pages", "cjk_chars", "tables", "mentions", "linked", "excluded", "review", "records", "total_tokens", "parse_s", "agent_s", "error"]
        w = csv.DictWriter(fh, fieldnames=cols, extrasaction="ignore")
        w.writeheader()
        w.writerows(metas)

    auto_pct = round((tot_linked + tot_excluded) / tot_mentions * 100.0, 2) if tot_mentions else 100.0
    summary = {
        "corpus_size": len(rows),
        "completed": ok,
        "errors": err,
        "total_pages": tot_pages,
        "total_chars": tot_chars,
        "total_cjk_chars": tot_cjk,
        "total_tables": tot_tables,
        "mentions": tot_mentions,
        "linked": tot_linked,
        "excluded": tot_excluded,
        "review": tot_review,
        "auto_resolved_pct": auto_pct,
        "excluded_reasons": dict(excl_reasons),
        "records_total": len(all_records),
        "invalid_wgs84": invalid_wgs84,
        "grounding_rate": round(grounded_recs / len(all_records), 4) if all_records else 1.0,
        "papers_with_records": sum(1 for m in metas if m.get("records", 0) > 0),
        "taxon_breakdown": {
            "latin_or_bilingual_records": latin_recs,
            "chinese_only_records": zh_only_recs,
            "unique_latin_taxa": len(unique_latin),
            "unique_chinese_only_taxa": len(unique_zh_only),
            "sample_chinese_only_taxa": sorted(unique_zh_only)[:20],
            "sample_latin_taxa": sorted(unique_latin)[:20],
        },
        "coordinate_formats": dict(coord_formats),
        "chinese_labeled_coordinates": zh_label_coords,
        "qc_flags": dict(qc_flags),
        "calls": tot_calls,
        "total_tokens": tot_tokens,
        "tool_counts": dict(tool_totals),
        "parse_s_cumulative": round(tot_parse_s, 2),
        "agent_s_cumulative": round(tot_agent_s, 2),
        "negative_candidates": neg_stats,
        "by_journal": dict(by_journal),
    }
    SUMMARY_OUT.parent.mkdir(parents=True, exist_ok=True)
    SUMMARY_OUT.write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return summary


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--bypass-proxy", action="store_true")
    parser.add_argument("--summarize-only", action="store_true")
    args = parser.parse_args()

    rows = load_manifest()
    if not args.summarize_only:
        print(f"Running OccSift (Built-in MinerU ch+OCR + PointAgent) on {len(rows)} Chinese CSCD PDFs (workers={args.workers})...", flush=True)
        t_start = time.perf_counter()
        ok_cnt = err_cnt = 0
        with ThreadPoolExecutor(max_workers=args.workers) as pool:
            futs = {pool.submit(run_one, r, bypass_proxy=args.bypass_proxy): r["paper_id"] for r in rows}
            for i, fut in enumerate(as_completed(futs), 1):
                m = fut.result()
                if m.get("status") == "ok":
                    ok_cnt += 1
                else:
                    err_cnt += 1
                if i % 5 == 0 or i == len(rows) or m.get("status") != "ok":
                    print(
                        f"  [{i}/{len(rows)}] {m['journal']:6s} {m['paper_id'][:32]} -> {m['status']} "
                        f"m={m.get('mentions', 0)} rec={m.get('records', 0)} rev={m.get('review', 0)} "
                        f"tok={m.get('total_tokens', 0)} ({m.get('parse_s', 0)}s+{m.get('agent_s', 0)}s)"
                        + (f" ERR={m.get('error')}" if m.get("error") else ""),
                        flush=True,
                    )
        print(f"Finished {len(rows)} Chinese PDFs in {time.perf_counter() - t_start:.1f}s (ok={ok_cnt}, err={err_cnt})", flush=True)

    summarize(rows)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
