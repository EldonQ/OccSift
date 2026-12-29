#!/usr/bin/env python3
"""Download matched CC-BY 4.0 Open Access PDFs for OccSift's 100+ paper benchmarks.

Fetches official publisher OA PDFs (Pensoft: PhytoKeys/MycoKeys/ZooKeys/BDJ;
PLOS One; Nature Scientific Reports) for ``oa_corpus_100`` + ``oa_expanded``
and copies the 7 local benchmark PDFs (``multilingual_pdf`` + ``negative_controls``)
into ``data/raw/papers/oa_pdf_corpus/`` with a verified SHA-256 manifest.
"""

from __future__ import annotations

import csv
import hashlib
import shutil
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Any

import fitz  # PyMuPDF for quick PDF validation & page count
import httpx

ROOT = Path(__file__).resolve().parents[1]
DATASETS = ROOT / "benchmarks" / "datasets"
OUT_DIR = ROOT / "data" / "raw" / "papers" / "oa_pdf_corpus"
MANIFEST_OUT = OUT_DIR / "manifest.csv"

PENSOFT_DOMAINS = {
    "phytokeys": "phytokeys",
    "mycokeys": "mycokeys",
    "zookeys": "zookeys",
    "bdj": "bdj",
}


def resolve_pdf_url(doi: str, journal: str = "") -> str | None:
    d = (doi or "").strip()
    if d.startswith("10.3897/"):
        parts = d.split("/")[-1].split(".")
        jkey = parts[0].lower()
        dom = PENSOFT_DOMAINS.get(jkey)
        if dom and len(parts) >= 3:
            art_id = parts[-1].lstrip("eE")
            return f"https://{dom}.pensoft.net/article/{art_id}/download/pdf/"
    if d.startswith("10.1371/journal.pone."):
        return f"https://journals.plos.org/plosone/article/file?id={d}&type=printable"
    if d.startswith("10.1038/"):
        slug = d.split("/", 1)[1]
        return f"https://www.nature.com/articles/{slug}.pdf"
    return None


def inspect_pdf(path: Path) -> tuple[bool, int, int]:
    """Return (valid_pdf, page_count, byte_size)."""
    if not path.is_file():
        return False, 0, 0
    size = path.stat().st_size
    if size < 4096:
        return False, 0, size
    try:
        with fitz.open(path) as doc:
            return len(doc) > 0, len(doc), size
    except Exception:
        return False, 0, size


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def download_one(item: dict[str, Any]) -> dict[str, Any]:
    pid = item["paper_id"]
    dest = OUT_DIR / item["source_suite"] / f"{pid}.pdf"
    dest.parent.mkdir(parents=True, exist_ok=True)

    # Reuse already valid local PDF
    ok, pages, size = inspect_pdf(dest)
    if ok:
        return {**item, "pdf_path": str(dest.relative_to(ROOT)), "status": "cached", "pages": pages, "bytes": size, "sha256": sha256_file(dest)}

    # Local copy for already-present benchmark PDFs
    if item.get("local_src"):
        shutil.copy2(item["local_src"], dest)
        ok, pages, size = inspect_pdf(dest)
        return {**item, "pdf_path": str(dest.relative_to(ROOT)), "status": "copied" if ok else "invalid_local", "pages": pages, "bytes": size, "sha256": sha256_file(dest) if ok else ""}

    url = item.get("pdf_url")
    if not url:
        return {**item, "pdf_path": "", "status": "no_direct_url", "pages": 0, "bytes": 0, "sha256": ""}

    headers = {
        "User-Agent": "OccSift-OA-Benchmark/0.2 (https://github.com/EldonQ/OccSift)",
        "Accept": "application/pdf,*/*;q=0.8",
    }
    last_err = ""
    for attempt in range(3):
        try:
            with httpx.Client(follow_redirects=True, timeout=45.0, headers=headers) as client:
                resp = client.get(url)
                if resp.status_code == 200 and resp.content[:5] == b"%PDF-":
                    tmp = dest.with_suffix(".pdf.tmp")
                    tmp.write_bytes(resp.content)
                    ok, pages, size = inspect_pdf(tmp)
                    if ok:
                        tmp.replace(dest)
                        return {**item, "pdf_path": str(dest.relative_to(ROOT)), "status": "downloaded", "pages": pages, "bytes": size, "sha256": sha256_file(dest)}
                    tmp.unlink(missing_ok=True)
                    last_err = "corrupt_pdf"
                else:
                    last_err = f"http_{resp.status_code}_{resp.headers.get('content-type', '')[:20]}"
        except Exception as exc:
            last_err = str(exc)[:60]
        time.sleep(1.2 * (attempt + 1))

    return {**item, "pdf_path": "", "status": f"failed:{last_err}", "pages": 0, "bytes": 0, "sha256": ""}


def collect_targets() -> list[dict[str, Any]]:
    targets: list[dict[str, Any]] = []

    # 1. oa_corpus_100 (100 CC-BY 4.0 papers, with split assignment)
    split_map: dict[str, tuple[str, str]] = {}
    for sp in ("val_20", "test_20", "blind_a_20", "blind_b_20"):
        gt_dir = DATASETS / "oa_corpus_100" / "splits" / sp / "ground_truth"
        for csv_p in gt_dir.glob("*.csv"):
            split_map[csv_p.stem] = (sp, str(csv_p.relative_to(ROOT)))

    with (DATASETS / "oa_corpus_100" / "manifest.csv").open(encoding="utf-8-sig") as fh:
        for row in csv.DictReader(fh):
            pid = row["paper_id"]
            sp, gt_rel = split_map.get(pid, ("unsplit_20", ""))
            targets.append({
                "paper_id": pid,
                "source_suite": "oa_corpus_100",
                "split": sp,
                "stratum": row["stratum"],
                "journal": row["journal"],
                "pmcid": row["pmcid"],
                "doi": row["doi"],
                "gt_path": gt_rel,
                "xml_path": str((DATASETS / "oa_corpus_100" / row["relative_path"]).relative_to(ROOT)),
                "pdf_url": resolve_pdf_url(row["doi"], row["journal"]),
                "local_src": "",
            })

    # 2. oa_expanded (12 CC-BY 4.0 papers, all with GT)
    with (DATASETS / "oa_expanded" / "manifest.csv").open(encoding="utf-8-sig") as fh:
        for row in csv.DictReader(fh):
            pid = row["paper_id"]
            gt_p = DATASETS / "oa_expanded" / "ground_truth" / f"{pid}.csv"
            targets.append({
                "paper_id": pid,
                "source_suite": "oa_expanded",
                "split": "oa_expanded",
                "stratum": row["group"],
                "journal": row.get("journal") or row["doi"].split("/")[1].split(".")[0],
                "pmcid": row["pmcid"],
                "doi": row["doi"],
                "gt_path": str(gt_p.relative_to(ROOT)) if gt_p.is_file() else "",
                "xml_path": str((DATASETS / "oa_expanded" / row["relative_path"]).relative_to(ROOT)),
                "pdf_url": resolve_pdf_url(row["doi"]),
                "local_src": "",
            })

    # 3. Existing 7 real benchmark PDFs (multilingual_pdf + negative_controls)
    for suite_name, folder in (("multilingual_pdf", DATASETS / "multilingual_pdf"), ("negative_controls", DATASETS / "negative_controls")):
        for pdf_p in sorted((folder / "documents").rglob("*.pdf")):
            pid = pdf_p.stem
            gt_p = folder / "ground_truth" / f"{pid}.csv"
            targets.append({
                "paper_id": pid,
                "source_suite": suite_name,
                "split": suite_name,
                "stratum": pdf_p.parent.name,
                "journal": suite_name,
                "pmcid": "",
                "doi": "",
                "gt_path": str(gt_p.relative_to(ROOT)) if gt_p.is_file() else "",
                "xml_path": "",
                "pdf_url": "",
                "local_src": str(pdf_p),
            })

    return targets


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    targets = collect_targets()
    print(f"Total target papers: {len(targets)}")

    results: list[dict[str, Any]] = []
    with ThreadPoolExecutor(max_workers=6) as pool:
        futs = {pool.submit(download_one, t): t["paper_id"] for t in targets}
        for i, fut in enumerate(as_completed(futs), 1):
            res = fut.result()
            results.append(res)
            if i % 15 == 0 or res["status"].startswith("failed"):
                print(f"  [{i}/{len(targets)}] {res['paper_id']} -> {res['status']} ({res['pages']}p, {res['bytes']//1024}KB)")

    results.sort(key=lambda r: (r["source_suite"], r["split"], r["paper_id"]))
    fieldnames = ["paper_id", "source_suite", "split", "stratum", "journal", "pmcid", "doi", "gt_path", "xml_path", "pdf_path", "status", "pages", "bytes", "sha256", "pdf_url"]
    with MANIFEST_OUT.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=fieldnames)
        writer.writeheader()
        for r in results:
            writer.writerow({k: r.get(k, "") for k in fieldnames})

    ok_rows = [r for r in results if r["status"] in {"downloaded", "cached", "copied"}]
    gt_ok = [r for r in ok_rows if r["gt_path"]]
    print(f"\nSummary: {len(ok_rows)}/{len(targets)} valid PDFs ready ({len(gt_ok)} with ground-truth CSV).")
    print(f"Manifest saved to: {MANIFEST_OUT}")


if __name__ == "__main__":
    main()
