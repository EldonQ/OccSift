#!/usr/bin/env python3
"""Download and PyMuPDF-verify a 100+ paper Open-Access Chinese Biodiversity & Taxonomy PDF Corpus.

Harvests direct, legitimate HTTP 200 Open-Access PDFs from 5 top Chinese CSCD journals:
  1. 生物多样性 (Biodiversity Science, www.biodiversity-science.net)
  2. 植物科学学报 (Plant Science Journal, plantscience.cn)
  3. 菌物学报 (Mycosystema, manu40.magtech.com.cn/Jwxb)
  4. 水生生物学报 (Acta Hydrobiologica Sinica, ssswxb.ihb.ac.cn)
  5. 植物生态学报 (Chinese Journal of Plant Ecology, www.plant-ecology.com)

Saves verified PDFs into data/raw/papers/zh_oa_corpus/<journal_slug>/ and writes
a complete provenance manifest to data/raw/papers/zh_oa_corpus/manifest.csv.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import html
import re
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Any

import fitz
import httpx

ROOT = Path(__file__).resolve().parents[1]
OUT_ROOT = ROOT / "data" / "raw" / "papers" / "zh_oa_corpus"
MANIFEST_PATH = OUT_ROOT / "manifest.csv"

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/128.0 Safari/537.36",
    "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
}

POS_KW = re.compile(
    r"新种|新记录|新分布|新归化|新发现|分布|区系|编目|名录|调查|多样性|保护区|国家公园|群落|标本|"
    r"鱼类|鸟类|兽类|两栖|爬行|昆虫|真菌|大型真菌|苔藓|蕨类|兰科|浮游|底栖|流域|自然保护|"
    r"样地|样方|湿地|湖泊|河流|岛|山|盆地|高原|属|科|种质|资源|监测|红外相机|物种组成"
)
NEG_KW = re.compile(r"综述|进展|基因|转录组|克隆|表达|机制|分子|代谢|生理|基因组|细胞|酶|育种|算法|模型构建|政策|法治|评估框架")
CJK_RE = re.compile(r"[\u4e00-\u9fff]")


def clean_title(raw: str) -> str:
    txt = html.unescape(re.sub(r"<[^>]+>", " ", raw or ""))
    return re.sub(r"\s+", " ", txt).strip()


def safe_slug(doi: str) -> str:
    return re.sub(r"[^A-Za-z0-9._-]+", "_", doi).strip("_")[:64]


def harvest_magtech(
    client: httpx.Client,
    *,
    journal_zh: str,
    slug: str,
    base_url: str,
    doi_prefix: str,
    archive_url: str,
    max_issues: int,
    target_n: int,
) -> list[dict[str, Any]]:
    candidates: dict[str, dict[str, Any]] = {}
    issue_urls: list[str] = []
    try:
        r = client.get(archive_url)
        if r.status_code == 200 and r.text:
            vols = list(dict.fromkeys(re.findall(r'/volumn/volumn_\d+\.shtml', r.text)))
            issue_urls = [f"{base_url}/CN{v}" for v in vols[:max_issues]]
    except Exception:
        pass
    if not issue_urls:
        issue_urls = [f"{base_url}/CN/{doi_prefix.split('/')[0]}/home.shtml"]

    # Always include home page and yearly issue paths for Mycosystema
    if slug == "mycosystema":
        issue_urls = (
            [f"{base_url}/CN/1672-6472/home.shtml"]
            + [f"{base_url}/CN/Y2026/V45/I{m}/0" for m in range(12, 0, -1)]
            + [f"{base_url}/CN/Y2025/V44/I{m}/0" for m in range(12, 0, -1)]
        )

    doi_pat = re.compile(re.escape(doi_prefix) + r"[A-Za-z0-9._-]+")
    for iu in issue_urls:
        if len(candidates) >= target_n * 3:
            break
        try:
            r = client.get(iu)
            if r.status_code != 200 or len(r.text) < 2000:
                continue
            # Extract (doi, nearby Chinese title)
            for m in re.finditer(r'<a[^>]+href=["\'][^"\']*(' + re.escape(doi_prefix) + r'[A-Za-z0-9._-]+)[^"\']*["\'][^>]*>(.*?)</a>', r.text, re.S | re.I):
                doi = m.group(1).strip().rstrip(".,;")
                title = clean_title(m.group(2))
                if len(CJK_RE.findall(title)) < 4:
                    continue
                if doi not in candidates or len(title) > len(candidates[doi]["title"]):
                    candidates[doi] = {
                        "journal": journal_zh,
                        "journal_slug": slug,
                        "doi": doi,
                        "title": title,
                        "pdf_url": f"{base_url}/CN/PDF/{doi}",
                    }
            # Fallback bare DOI scan if anchors used separate spans
            if len(candidates) < 5:
                for doi in dict.fromkeys(doi_pat.findall(r.text)):
                    if doi not in candidates:
                        candidates[doi] = {
                            "journal": journal_zh,
                            "journal_slug": slug,
                            "doi": doi,
                            "title": doi,
                            "pdf_url": f"{base_url}/CN/PDF/{doi}",
                        }
            time.sleep(0.25)
        except Exception:
            continue
    return list(candidates.values())


def harvest_rhhz(
    client: httpx.Client,
    *,
    journal_zh: str,
    slug: str,
    base_url: str,
    doi_prefix: str,
    issues: list[tuple[int, int]],
    target_n: int,
) -> list[dict[str, Any]]:
    candidates: dict[str, dict[str, Any]] = {}
    for year, issue in issues:
        if len(candidates) >= target_n * 3:
            break
        url = f"{base_url}/cn/article/{year}/{issue}"
        try:
            r = client.get(url)
            if r.status_code != 200:
                continue
            for m in re.finditer(
                r'<a[^>]+href=["\'][^"\']*/article/doi/(' + re.escape(doi_prefix) + r'[A-Za-z0-9._-]+)["\'][^>]*>(.*?)</a>',
                r.text,
                re.S | re.I,
            ):
                doi = m.group(1).strip()
                title = clean_title(m.group(2))
                if len(CJK_RE.findall(title)) < 4:
                    continue
                if doi not in candidates or len(title) > len(candidates[doi]["title"]):
                    candidates[doi] = {
                        "journal": journal_zh,
                        "journal_slug": slug,
                        "doi": doi,
                        "title": title,
                        "year": year,
                        "pdf_url": f"{base_url}/cn/article/pdf/preview/{doi}.pdf",
                    }
            time.sleep(0.25)
        except Exception:
            continue
    return list(candidates.values())


def score_and_select(items: list[dict[str, Any]], n_pos: int, n_neg: int) -> list[dict[str, Any]]:
    pos_pool: list[tuple[int, dict[str, Any]]] = []
    neg_pool: list[dict[str, Any]] = []
    other_pool: list[dict[str, Any]] = []
    for it in items:
        t = it["title"]
        pos_hits = len(POS_KW.findall(t))
        neg_hits = len(NEG_KW.findall(t))
        if pos_hits > 0 and neg_hits == 0:
            it["expected_role"] = "occurrence_candidate"
            pos_pool.append((pos_hits, it))
        elif neg_hits > 0 and pos_hits == 0:
            it["expected_role"] = "negative_candidate"
            neg_pool.append(it)
        elif pos_hits > 0:
            it["expected_role"] = "occurrence_candidate"
            pos_pool.append((pos_hits, it))
        else:
            it["expected_role"] = "general_candidate"
            other_pool.append(it)

    pos_pool.sort(key=lambda x: x[0], reverse=True)
    selected = [it for _, it in pos_pool[:n_pos]]
    if len(selected) < n_pos:
        selected.extend(other_pool[: (n_pos - len(selected))])
    selected.extend(neg_pool[:n_neg])
    return selected


def download_and_verify(item: dict[str, Any]) -> dict[str, Any]:
    slug = item["journal_slug"]
    pid = f"{slug}_{safe_slug(item['doi'])}"
    out_dir = OUT_ROOT / slug
    out_dir.mkdir(parents=True, exist_ok=True)
    pdf_path = out_dir / f"{pid}.pdf"

    def _verify_existing(path: Path) -> dict[str, Any] | None:
        if not path.is_file() or path.stat().st_size < 15000:
            return None
        raw = path.read_bytes()
        if raw[:5] != b"%PDF-":
            return None
        doc = fitz.open(stream=raw, filetype="pdf")
        try:
            pages = len(doc)
            sample_text = "".join(doc[i].get_text("text") for i in range(min(pages, 4)))
            cjk_chars = len(CJK_RE.findall(sample_text))
        finally:
            doc.close()
        if pages < 2:
            return None
        return {
            "paper_id": pid,
            "journal": item["journal"],
            "journal_slug": slug,
            "doi": item["doi"],
            "title": item["title"],
            "expected_role": item.get("expected_role", "occurrence_candidate"),
            "pdf_url": item["pdf_url"],
            "pdf_path": str(pdf_path.relative_to(ROOT)).replace("\\", "/"),
            "pages": pages,
            "cjk_sample_chars": cjk_chars,
            "bytes": len(raw),
            "sha256": hashlib.sha256(raw).hexdigest(),
            "status": "ok",
        }

    existing = _verify_existing(pdf_path)
    if existing:
        existing["status"] = "cached"
        return existing

    try:
        with httpx.Client(timeout=35.0, trust_env=False, follow_redirects=True, headers=HEADERS) as client:
            r = client.get(item["pdf_url"])
            if r.status_code != 200 or r.content[:5] != b"%PDF-" or len(r.content) < 15000:
                return {
                    "paper_id": pid,
                    "journal": item["journal"],
                    "journal_slug": slug,
                    "doi": item["doi"],
                    "title": item["title"],
                    "expected_role": item.get("expected_role", ""),
                    "pdf_url": item["pdf_url"],
                    "pdf_path": "",
                    "pages": 0,
                    "cjk_sample_chars": 0,
                    "bytes": len(r.content),
                    "sha256": "",
                    "status": f"failed_http_{r.status_code}",
                }
            pdf_path.write_bytes(r.content)
        verified = _verify_existing(pdf_path)
        if verified:
            verified["status"] = "downloaded"
            return verified
        pdf_path.unlink(missing_ok=True)
        return {
            "paper_id": pid,
            "journal": item["journal"],
            "journal_slug": slug,
            "doi": item["doi"],
            "title": item["title"],
            "expected_role": item.get("expected_role", ""),
            "pdf_url": item["pdf_url"],
            "pdf_path": "",
            "pages": 0,
            "cjk_sample_chars": 0,
            "bytes": 0,
            "sha256": "",
            "status": "failed_verify",
        }
    except Exception as exc:
        return {
            "paper_id": pid,
            "journal": item["journal"],
            "journal_slug": slug,
            "doi": item["doi"],
            "title": item["title"],
            "expected_role": item.get("expected_role", ""),
            "pdf_url": item["pdf_url"],
            "pdf_path": "",
            "pages": 0,
            "cjk_sample_chars": 0,
            "bytes": 0,
            "sha256": "",
            "status": f"error_{type(exc).__name__}",
        }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workers", type=int, default=4)
    args = parser.parse_args()

    OUT_ROOT.mkdir(parents=True, exist_ok=True)
    selected: list[dict[str, Any]] = []

    with httpx.Client(timeout=20.0, trust_env=False, follow_redirects=True, headers=HEADERS) as client:
        # 1. 生物多样性 (Biodiversity Science) — target 48 (42 pos + 6 neg)
        print("Harvesting 生物多样性 (Biodiversity Science)...", flush=True)
        bd = harvest_magtech(
            client,
            journal_zh="生物多样性",
            slug="biodiversity_science",
            base_url="https://www.biodiversity-science.net",
            doi_prefix="10.17520/biods.",
            archive_url="https://www.biodiversity-science.net/CN/article/showOldVolumnSimple.do",
            max_issues=24,
            target_n=55,
        )
        sel_bd = score_and_select(bd, n_pos=56, n_neg=8)
        print(f"  found {len(bd)} candidates -> selected {len(sel_bd)}", flush=True)
        selected.extend(sel_bd)

        # 2. 菌物学报 (Mycosystema) — target 34 (30 pos + 4 neg)
        print("Harvesting 菌物学报 (Mycosystema)...", flush=True)
        myc = harvest_magtech(
            client,
            journal_zh="菌物学报",
            slug="mycosystema",
            base_url="https://manu40.magtech.com.cn/Jwxb",
            doi_prefix="10.13346/j.mycosystema.",
            archive_url="https://manu40.magtech.com.cn/Jwxb/CN/1672-6472/home.shtml",
            max_issues=20,
            target_n=40,
        )
        sel_myc = score_and_select(myc, n_pos=30, n_neg=4)
        print(f"  found {len(myc)} candidates -> selected {len(sel_myc)}", flush=True)
        selected.extend(sel_myc)

        # 3. 植物生态学报 (Chinese Journal of Plant Ecology) — target 26 (22 pos + 4 neg)
        print("Harvesting 植物生态学报 (Chinese Journal of Plant Ecology)...", flush=True)
        cjpe = harvest_magtech(
            client,
            journal_zh="植物生态学报",
            slug="chinese_journal_of_plant_ecology",
            base_url="https://www.plant-ecology.com",
            doi_prefix="10.17521/cjpe.",
            archive_url="https://www.plant-ecology.com/CN/article/showOldVolumnSimple.do",
            max_issues=20,
            target_n=35,
        )
        sel_cjpe = score_and_select(cjpe, n_pos=28, n_neg=6)
        print(f"  found {len(cjpe)} candidates -> selected {len(sel_cjpe)}", flush=True)
        selected.extend(sel_cjpe)

    print(f"\nDownloading & verifying {len(selected)} Chinese OA PDFs (workers={args.workers})...", flush=True)
    rows: list[dict[str, Any]] = []
    ok_cnt = 0
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        futs = {pool.submit(download_and_verify, it): it for it in selected}
        for i, fut in enumerate(as_completed(futs), 1):
            res = fut.result()
            rows.append(res)
            if res["status"] in ("downloaded", "cached"):
                ok_cnt += 1
            if i % 10 == 0 or i == len(selected) or res["status"] not in ("downloaded", "cached"):
                print(
                    f"  [{i}/{len(selected)}] {res['journal']:6s} | {res['status']:12s} | "
                    f"{res['pages']:2d}p | {res['bytes']/1e6:.2f}MB | {res['title'][:36]}",
                    flush=True,
                )

    rows.sort(key=lambda r: (r["journal_slug"], r["paper_id"]))
    cols = [
        "paper_id", "journal", "journal_slug", "doi", "title", "expected_role",
        "pdf_url", "pdf_path", "pages", "cjk_sample_chars", "bytes", "sha256", "status",
    ]
    with MANIFEST_PATH.open("w", encoding="utf-8-sig", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=cols)
        w.writeheader()
        w.writerows(rows)

    ok_rows = [r for r in rows if r["status"] in ("downloaded", "cached")]
    tot_pages = sum(r["pages"] for r in ok_rows)
    tot_mb = sum(r["bytes"] for r in ok_rows) / 1e6
    print(f"\nVerified Chinese OA PDF corpus: {len(ok_rows)}/{len(rows)} PDFs | {tot_pages} pages | {tot_mb:.1f} MB")
    print(f"Manifest saved to: {MANIFEST_PATH}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
