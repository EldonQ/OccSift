"""Download a verified CC-BY open-access cross-kingdom literature corpus from Europe PMC."""

from __future__ import annotations

import csv
import hashlib
import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

from occsift.ingest import parse_document
from occsift.point_agent import run_point_agent

SEARCH_URL = "https://www.ebi.ac.uk/europepmc/webservices/rest/search"
FULLTEXT_URL = "https://www.ebi.ac.uk/europepmc/webservices/rest/{pmcid}/fullTextXML"

GROUPS = [
    {
        "group": "plants",
        "query": 'OPEN_ACCESS:y AND LICENSE:"cc by" AND JOURNAL:"PhytoKeys" AND ("Specimens examined" OR "Additional specimens" OR "Material examined")',
        "target": 3,
        "expect_coords": True,
    },
    {
        "group": "fungi",
        "query": 'OPEN_ACCESS:y AND LICENSE:"cc by" AND JOURNAL:"MycoKeys" AND ("Specimens examined" OR "Material examined" OR "Holotype")',
        "target": 3,
        "expect_coords": True,
    },
    {
        "group": "ecological_checklists",
        "query": 'OPEN_ACCESS:y AND LICENSE:"cc by" AND JOURNAL:"Biodiversity Data Journal"',
        "target": 3,
        "expect_coords": True,
    },
    {
        "group": "vertebrates_marine",
        "query": 'OPEN_ACCESS:y AND LICENSE:"cc by" AND JOURNAL:"ZooKeys" AND fish',
        "target": 3,
        "expect_coords": True,
    },
    {
        "group": "negative_controls",
        "query": 'OPEN_ACCESS:y AND LICENSE:"cc by" AND JOURNAL:"PLoS One" AND "mathematical model"',
        "target": 3,
        "expect_coords": False,
    },
]


def _load_existing_dois() -> set[str]:
    dois: set[str] = set()
    for csv_path in ROOT.glob("benchmarks/*/manifest.csv"):
        try:
            with csv_path.open("r", encoding="utf-8-sig", newline="") as fh:
                for row in csv.DictReader(fh):
                    doi = (row.get("doi") or "").strip().lower()
                    if doi:
                        dois.add(doi)
        except Exception:
            continue
    return dois


def _slugify(text: str, max_len: int = 40) -> str:
    cleaned = re.sub(r"[^a-zA-Z0-9]+", "_", text.lower()).strip("_")
    return cleaned[:max_len] or "paper"


def _extract_xml_license(xml_bytes: bytes) -> str:
    try:
        root = ET.fromstring(xml_bytes)
    except ET.ParseError:
        return ""
    for elem in root.iter():
        tag = elem.tag.split("}")[-1].lower()
        if tag == "license":
            for k, v in elem.attrib.items():
                if "href" in k.lower() and "creativecommons.org/licenses/" in v.lower():
                    return v.strip()
            txt = " ".join(elem.itertext()).strip()
            if "cc" in txt.lower() or "creative commons" in txt.lower():
                return re.sub(r"\s+", " ", txt)[:120]
    return ""


def _is_cc_by(lic_text: str) -> bool:
    low = lic_text.lower()
    if "creativecommons.org/licenses/by" in low:
        return True
    if "creative commons attribution" in low:
        return True
    return "cc by" in low or "cc-by" in low


def main() -> None:
    out_root = ROOT / "benchmarks" / "oa_expanded_v1"
    docs_root = out_root / "documents"
    docs_root.mkdir(parents=True, exist_ok=True)
    seen_dois = _load_existing_dois()
    rows: list[dict[str, object]] = []

    with httpx.Client(timeout=15.0, follow_redirects=True, headers={"User-Agent": "occsift-corpus/0.2"}) as client:
        for spec in GROUPS:
            group = str(spec["group"])
            target = int(spec["target"])
            expect_coords = bool(spec["expect_coords"])
            group_dir = docs_root / group
            group_dir.mkdir(parents=True, exist_ok=True)

            # Reuse any valid XML files already downloaded in this group
            collected = 0
            for existing in sorted(group_dir.glob("*.xml")):
                if collected >= target:
                    break
                xml_bytes = existing.read_bytes()
                lic = _extract_xml_license(xml_bytes)
                if not _is_cc_by(lic):
                    continue
                try:
                    doc = parse_document(existing)
                    _, report = run_point_agent(doc, None)
                    n_points = len(report["points"])
                    n_tables = int(report["document_audit"]["tables"])
                except Exception:
                    continue
                pmcid_m = re.search(r"(pmc\d+)", existing.stem, re.I)
                pmcid = pmcid_m.group(1).upper() if pmcid_m else existing.stem
                yr_m = re.search(r"_(\d{4})$", existing.stem)
                pub_year = yr_m.group(1) if yr_m else ""
                sha = hashlib.sha256(xml_bytes).hexdigest()
                # Extract DOI from XML header if available
                doi = ""
                m_doi = re.search(rb'<article-id pub-id-type="doi">([^<]+)</article-id>', xml_bytes)
                if m_doi:
                    doi = m_doi.group(1).decode("utf-8", errors="ignore").strip()
                    seen_dois.add(doi.lower())
                collected += 1
                rows.append(
                    {
                        "paper_id": existing.stem,
                        "group": group,
                        "pmcid": pmcid,
                        "doi": doi,
                        "journal": "",
                        "pub_year": pub_year,
                        "license": lic,
                        "title": doc.title[:180],
                        "relative_path": str(existing.relative_to(out_root)).replace("\\", "/"),
                        "bytes": len(xml_bytes),
                        "sha256": sha,
                        "scanned_points": n_points,
                        "tables": n_tables,
                        "expect_coords": expect_coords,
                    }
                )
                print(f"  [REUSED] {existing.stem} | pts={n_points} | tables={n_tables} | {doi}")

            if collected >= target:
                print(f"  -> Collected {collected}/{target} for {group} (reused)")
                continue

            print(f"\n[Group: {group}] Searching Europe PMC...")
            try:
                resp = client.get(
                    SEARCH_URL,
                    params={
                        "query": spec["query"],
                        "format": "json",
                        "pageSize": 12,
                        "sort": "P_PDATE_D desc",
                    },
                )
                resp.raise_for_status()
                candidates = resp.json().get("resultList", {}).get("result", [])
            except Exception as exc:
                print(f"  [WARN] Search failed for {group}: {exc}")
                continue

            for cand in candidates:
                if collected >= target:
                    break
                pmcid = (cand.get("pmcid") or "").strip()
                doi = (cand.get("doi") or "").strip()
                title = re.sub(r"<[^>]+>", "", cand.get("title") or "").strip()
                journal = (cand.get("journalTitle") or "").strip()
                pub_year = (cand.get("pubYear") or "").strip()
                if not pmcid or not doi or doi.lower() in seen_dois:
                    continue

                print(f"    checking {pmcid} ({doi})...", flush=True)
                try:
                    xml_resp = client.get(FULLTEXT_URL.format(pmcid=pmcid))
                    if xml_resp.status_code != 200 or not (5000 <= len(xml_resp.content) <= 1_500_000):
                        print(f"      skip status={xml_resp.status_code} bytes={len(xml_resp.content)}", flush=True)
                        continue
                    xml_bytes = xml_resp.content
                except Exception as exc:
                    print(f"      skip err={type(exc).__name__}", flush=True)
                    continue

                lic = _extract_xml_license(xml_bytes)
                if not _is_cc_by(lic):
                    continue

                slug = f"{group}_{pmcid.lower()}_{pub_year or 'nd'}"
                dest = group_dir / f"{slug}.xml"
                dest.write_bytes(xml_bytes)

                try:
                    doc = parse_document(dest)
                    _, report = run_point_agent(doc, None)
                    n_points = len(report["points"])
                    n_tables = int(report["document_audit"]["tables"])
                except Exception as exc:
                    dest.unlink(missing_ok=True)
                    print(f"  [SKIP] Parse failed for {pmcid}: {exc}")
                    continue

                if expect_coords and n_points < 2:
                    dest.unlink(missing_ok=True)
                    continue
                if expect_coords and n_points > 120:
                    dest.unlink(missing_ok=True)
                    continue
                if not expect_coords and n_points > 0:
                    dest.unlink(missing_ok=True)
                    continue

                sha = hashlib.sha256(xml_bytes).hexdigest()
                seen_dois.add(doi.lower())
                collected += 1
                rows.append(
                    {
                        "paper_id": slug,
                        "group": group,
                        "pmcid": pmcid,
                        "doi": doi,
                        "journal": journal,
                        "pub_year": pub_year,
                        "license": lic,
                        "title": title[:180],
                        "relative_path": str(dest.relative_to(out_root)).replace("\\", "/"),
                        "bytes": len(xml_bytes),
                        "sha256": sha,
                        "scanned_points": n_points,
                        "tables": n_tables,
                        "expect_coords": expect_coords,
                    }
                )
                print(f"  [OK] {slug} | {journal} ({pub_year}) | pts={n_points} | tables={n_tables} | {doi}")

            print(f"  -> Collected {collected}/{target} for {group}")

    manifest_path = out_root / "manifest.csv"
    fieldnames = [
        "paper_id", "group", "pmcid", "doi", "journal", "pub_year", "license",
        "title", "relative_path", "bytes", "sha256", "scanned_points", "tables", "expect_coords",
    ]
    with manifest_path.open("w", encoding="utf-8-sig", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)

    lines = [
        "# Expanded Open-Access Cross-Kingdom Corpus (`oa_expanded_v1`)",
        "",
        "Downloaded from Europe PMC full-text JATS XML (`OPEN_ACCESS:y`, verified CC-BY license inside XML).",
        "All entries are scanned locally (`--scan-only`, 0 LLM tokens) to record baseline table and explicit coordinate counts.",
        "Human review is still required before treating any item as a final ground-truth benchmark paper.",
        "",
        "| paper_id | group | journal | year | pts | tables | DOI |",
        "| :--- | :--- | :--- | :---: | :---: | :---: | :--- |",
    ]
    for r in rows:
        lines.append(
            f"| {r['paper_id']} | {r['group']} | {r['journal']} | {r['pub_year']} | "
            f"{r['scanned_points']} | {r['tables']} | {r['doi']} |"
        )
    (out_root / "README.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"\n[DONE] Saved {len(rows)} verified CC-BY OA papers to {out_root}")


if __name__ == "__main__":
    main()
