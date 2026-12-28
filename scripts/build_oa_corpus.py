"""Build and verify a 100-paper stratified CC-BY 4.0 full-text XML corpus
from Europe PMC under benchmarks/datasets/oa_corpus_100/.

Zero LLM tokens are spent (uses deterministic parse_document + run_point_agent(doc, None)).

Usage:
    python scripts/build_oa_corpus.py           # build / resume to 100 papers
    python scripts/build_oa_corpus.py --verify  # strictly re-verify all 100 papers
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
import sys
import time
import xml.etree.ElementTree as ET
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

import httpx

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from occsift.parsers.document import parse_document  # noqa: E402
from occsift.agents.point_agent import run_point_agent  # noqa: E402

OUT_ROOT = ROOT / "benchmarks" / "datasets" / "oa_corpus_100"
DOCS_ROOT = OUT_ROOT / "documents"
MANIFEST_PATH = OUT_ROOT / "manifest.csv"
STATS_PATH = OUT_ROOT / "corpus_stats.json"
README_PATH = OUT_ROOT / "README.md"

SEARCH_URL = "https://www.ebi.ac.uk/europepmc/webservices/rest/search"
FULLTEXT_URL = "https://www.ebi.ac.uk/europepmc/webservices/rest/{pmcid}/fullTextXML"

MIN_BYTES = 5_000
MAX_BYTES = 2_500_000
MIN_POS_POINTS = 2
MAX_POS_POINTS = 100
DEFAULT_JOURNAL_CAP = 12
MAX_CURSOR_PAGES = 3

STRATA: list[dict[str, Any]] = [
    {
        "stratum": "01_plants",
        "target": 20,
        "expect_coords": True,
        "queries": [
            'OPEN_ACCESS:y AND LICENSE:"cc by" AND JOURNAL:"PhytoKeys" AND ("Specimens examined" OR "Additional specimens" OR "Material examined")',
            'OPEN_ACCESS:y AND LICENSE:"cc by" AND JOURNAL:"Biodiversity Data Journal" AND (plant OR flora OR herbarium OR botanical)',
            'OPEN_ACCESS:y AND LICENSE:"cc by" AND JOURNAL:"PeerJ" AND ("herbarium" OR "new species") AND ("holotype" OR "specimens examined")',
            'OPEN_ACCESS:y AND LICENSE:"cc by" AND JOURNAL:"PLoS One" AND "new species" AND ("herbarium" OR "botanical" OR "flora") AND "holotype"',
        ],
    },
    {
        "stratum": "02_fungi_lichens",
        "target": 20,
        "expect_coords": True,
        "queries": [
            'OPEN_ACCESS:y AND LICENSE:"cc by" AND JOURNAL:"MycoKeys" AND ("Specimens examined" OR "Material examined" OR "Holotype")',
            'OPEN_ACCESS:y AND LICENSE:"cc by" AND JOURNAL:"Journal of Fungi" AND ("holotype" OR "Material examined" OR "Specimens examined")',
            'OPEN_ACCESS:y AND LICENSE:"cc by" AND JOURNAL:"IMA Fungus" AND ("holotype" OR "Material examined" OR "Specimens examined")',
            'OPEN_ACCESS:y AND LICENSE:"cc by" AND JOURNAL:"Persoonia" AND ("Typus" OR "Holotype" OR "Specimens examined")',
            'OPEN_ACCESS:y AND LICENSE:"cc by" AND JOURNAL:"PeerJ" AND (fungi OR lichen OR fungal) AND "holotype"',
            'OPEN_ACCESS:y AND LICENSE:"cc by" AND JOURNAL:"PLoS One" AND (fungi OR lichen OR mushroom) AND "holotype"',
        ],
    },
    {
        "stratum": "03_invertebrates",
        "target": 20,
        "expect_coords": True,
        "queries": [
            'OPEN_ACCESS:y AND LICENSE:"cc by" AND JOURNAL:"ZooKeys" AND ("Material examined" OR "Type material") AND (insect OR beetle OR spider OR ant OR bee OR crab OR snail OR mite)',
            'OPEN_ACCESS:y AND LICENSE:"cc by" AND JOURNAL:"Biodiversity Data Journal" AND ("Material examined" OR "Occurrence") AND (Insecta OR Arachnida OR Arthropoda OR Mollusca)',
            'OPEN_ACCESS:y AND LICENSE:"cc by" AND JOURNAL:"PeerJ" AND ("holotype" OR "Material examined") AND (insect OR spider OR crustacean OR beetle OR mollusc)',
            'OPEN_ACCESS:y AND LICENSE:"cc by" AND JOURNAL:"PLoS One" AND "holotype" AND (Insecta OR Arachnida OR Crustacea)',
        ],
    },
    {
        "stratum": "04_vertebrates",
        "target": 15,
        "expect_coords": True,
        "queries": [
            'OPEN_ACCESS:y AND LICENSE:"cc by" AND JOURNAL:"ZooKeys" AND ("Holotype" OR "Type material") AND (fish OR frog OR lizard OR snake OR gecko OR toad OR mammal OR salamander OR bat)',
            'OPEN_ACCESS:y AND LICENSE:"cc by" AND JOURNAL:"Herpetozoa" AND ("Holotype" OR "Material examined")',
            'OPEN_ACCESS:y AND LICENSE:"cc by" AND JOURNAL:"Vertebrate Zoology" AND ("Holotype" OR "Material examined")',
            'OPEN_ACCESS:y AND LICENSE:"cc by" AND JOURNAL:"Zoosystematics and Evolution" AND ("Holotype" OR "Material examined") AND (fish OR frog OR lizard OR snake OR mammal OR bird)',
            'OPEN_ACCESS:y AND LICENSE:"cc by" AND JOURNAL:"PeerJ" AND "holotype" AND (fish OR frog OR lizard OR snake OR gecko OR bat OR rodent)',
            'OPEN_ACCESS:y AND LICENSE:"cc by" AND JOURNAL:"PLoS One" AND "holotype" AND (fish OR frog OR lizard OR snake OR amphibian OR reptile)',
        ],
    },
    {
        "stratum": "05_marine_ecological_surveys",
        "target": 10,
        "expect_coords": True,
        "queries": [
            'OPEN_ACCESS:y AND LICENSE:"cc by" AND JOURNAL:"Biodiversity Data Journal" AND (marine OR checklist OR survey OR freshwater OR benthic)',
            'OPEN_ACCESS:y AND LICENSE:"cc by" AND JOURNAL:"PeerJ" AND ("sampling sites" OR "study area" OR "checklist") AND (marine OR coral OR fish OR benthic OR reef OR estuary)',
            'OPEN_ACCESS:y AND LICENSE:"cc by" AND JOURNAL:"PLoS One" AND ("sampling sites" OR "sampling stations") AND (marine OR freshwater OR benthic OR plankton OR fish) AND ("latitude" OR "longitude")',
            'OPEN_ACCESS:y AND LICENSE:"cc by" AND JOURNAL:"ZooKeys" AND (marine OR deep-sea OR reef OR coastal) AND ("station" OR "trawl" OR "depth")',
        ],
    },
    {
        "stratum": "06_negative_controls",
        "target": 15,
        "expect_coords": False,
        "queries": [
            'OPEN_ACCESS:y AND LICENSE:"cc by" AND JOURNAL:"PLoS One" AND ("mathematical model" OR "numerical simulation" OR "sliding mode control")',
            'OPEN_ACCESS:y AND LICENSE:"cc by" AND JOURNAL:"Scientific Reports" AND ("quantum" OR "neural network" OR "finite element" OR "differential equation")',
            'OPEN_ACCESS:y AND LICENSE:"cc by" AND JOURNAL:"PeerJ" AND ("simulation study" OR "benchmarking" OR "algorithm") NOT ("latitude" OR "longitude" OR "holotype")',
        ],
    },
]

FIELDNAMES = [
    "paper_id",
    "stratum",
    "pmcid",
    "doi",
    "journal",
    "pub_year",
    "license",
    "title",
    "relative_path",
    "bytes",
    "sha256",
    "blocks",
    "headings",
    "tables",
    "scanned_points",
    "expect_coords",
]


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _clean_text(s: str) -> str:
    return re.sub(r"\s+", " ", s).strip()


def _load_excluded_ids() -> tuple[set[str], set[str]]:
    dois: set[str] = set()
    pmcids: set[str] = set()
    for csv_path in (
        ROOT / "benchmarks" / "datasets" / "multilingual_pdf" / "manifest.csv",
        ROOT / "benchmarks" / "datasets" / "oa_expanded" / "manifest.csv",
    ):
        if not csv_path.is_file():
            continue
        with csv_path.open("r", encoding="utf-8-sig", newline="") as fh:
            for row in csv.DictReader(fh):
                doi = (row.get("doi") or "").strip().lower()
                pmcid = (row.get("pmcid") or "").strip().upper()
                if doi:
                    dois.add(doi)
                if pmcid:
                    pmcids.add(pmcid)
    return dois, pmcids


def _extract_xml_metadata(xml_bytes: bytes) -> dict[str, str]:
    meta = {"license": "", "journal": "", "title": "", "doi": "", "pub_year": ""}
    try:
        root = ET.fromstring(xml_bytes)
    except ET.ParseError:
        return meta

    for elem in root.iter():
        tag = elem.tag.split("}")[-1].lower()
        if not meta["license"] and tag == "license":
            for k, v in elem.attrib.items():
                if "href" in k.lower() and "creativecommons.org/licenses/" in v.lower():
                    meta["license"] = v.strip()
                    break
            if not meta["license"]:
                txt = _clean_text(" ".join(elem.itertext()))
                if "cc" in txt.lower() or "creative commons" in txt.lower():
                    meta["license"] = txt[:140]
        elif not meta["journal"] and tag == "journal-title":
            txt = _clean_text("".join(elem.itertext()))
            if txt:
                meta["journal"] = txt[:100]
        elif not meta["title"] and tag == "article-title":
            txt = _clean_text("".join(elem.itertext()))
            if txt:
                meta["title"] = txt[:220]
        elif not meta["doi"] and tag == "article-id" and elem.get("pub-id-type", "").lower() == "doi":
            txt = _clean_text("".join(elem.itertext()))
            if txt:
                meta["doi"] = txt
        elif not meta["pub_year"] and tag == "pub-date":
            for child in list(elem):
                if child.tag.split("}")[-1].lower() == "year":
                    yr = _clean_text("".join(child.itertext()))
                    if re.fullmatch(r"\d{4}", yr):
                        meta["pub_year"] = yr
                        break
    return meta


def _is_cc_by(lic_text: str) -> bool:
    low = lic_text.lower()
    if "creativecommons.org/licenses/by/" in low:
        return True
    if "creativecommons.org/licenses/by" in low and not any(x in low for x in ("by-nc", "by-nd", "by-sa")):
        return True
    if "creative commons attribution" in low and not any(x in low for x in ("noncommercial", "non-commercial", "noderivatives", "no-derivatives")):
        return True
    return "cc by" in low and "nc" not in low and "nd" not in low


def _scan_xml(path: Path) -> tuple[int, int, int, int, str]:
    doc = parse_document(path)
    _, report = run_point_agent(doc, None)
    blocks = len(doc.blocks)
    headings = sum(1 for b in doc.blocks if b.block_type == "heading")
    tables = int(report["document_audit"]["tables"])
    points = len(report["points"])
    return blocks, headings, tables, points, doc.title[:220]


def _get_with_retry(client: httpx.Client, url: str, params: dict[str, Any] | None = None) -> httpx.Response | None:
    for attempt in range(2):
        try:
            resp = client.get(url, params=params)
            if resp.status_code == 200:
                return resp
            if resp.status_code in (429, 500, 502, 503, 504) and attempt == 0:
                time.sleep(1.5)
                continue
            return resp
        except httpx.HTTPError:
            if attempt == 0:
                time.sleep(1.0)
                continue
            return None
    return None


def _write_outputs(rows: list[dict[str, Any]], excl_dois: set[str], excl_pmcids: set[str]) -> dict[str, Any]:
    with MANIFEST_PATH.open("w", encoding="utf-8-sig", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=FIELDNAMES)
        writer.writeheader()
        writer.writerows(rows)

    by_stratum: dict[str, dict[str, Any]] = {}
    journal_counts = Counter()
    year_counts = Counter()
    for r in rows:
        st = r["stratum"]
        entry = by_stratum.setdefault(
            st,
            {"papers": 0, "scanned_points": 0, "tables": 0, "blocks": 0, "bytes": 0, "journals": Counter()},
        )
        entry["papers"] += 1
        entry["scanned_points"] += int(r["scanned_points"])
        entry["tables"] += int(r["tables"])
        entry["blocks"] += int(r["blocks"])
        entry["bytes"] += int(r["bytes"])
        jname = r["journal"] or "(unknown)"
        entry["journals"][jname] += 1
        journal_counts[jname] += 1
        year_counts[r["pub_year"] or "nd"] += 1

    serial_strata = {}
    for st, e in sorted(by_stratum.items()):
        serial_strata[st] = {
            "papers": e["papers"],
            "scanned_points": e["scanned_points"],
            "tables": e["tables"],
            "blocks": e["blocks"],
            "size_mb": round(e["bytes"] / (1024 * 1024), 2),
            "unique_journals": len(e["journals"]),
            "journals": dict(e["journals"].most_common()),
        }

    overlap_doi = sum(1 for r in rows if (r["doi"] or "").lower() in excl_dois)
    overlap_pmc = sum(1 for r in rows if (r["pmcid"] or "").upper() in excl_pmcids)
    stats = {
        "corpus": "oa_corpus_100",
        "license_requirement": "CC BY (verified inside JATS XML <license>)",
        "total_papers": len(rows),
        "positive_papers": sum(1 for r in rows if str(r["expect_coords"]).lower() == "true"),
        "negative_control_papers": sum(1 for r in rows if str(r["expect_coords"]).lower() == "false"),
        "total_scanned_points": sum(int(r["scanned_points"]) for r in rows),
        "total_tables": sum(int(r["tables"]) for r in rows),
        "total_size_mb": round(sum(int(r["bytes"]) for r in rows) / (1024 * 1024), 2),
        "unique_journals": len(journal_counts),
        "overlap_with_clean_final_or_oa_expanded": {"doi": overlap_doi, "pmcid": overlap_pmc},
        "by_stratum": serial_strata,
        "by_journal": dict(journal_counts.most_common()),
        "by_year": dict(sorted(year_counts.items())),
    }
    STATS_PATH.write_text(json.dumps(stats, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    lines = [
        "# Stratified Open-Access Cross-Kingdom Corpus (`oa_corpus_100`)",
        "",
        "100 held-out, deduplicated **CC-BY** full-text JATS XML papers downloaded from Europe PMC.",
        "Every file is verified for XML-level CC-BY license, SHA-256 integrity, zero overlap with `multilingual_pdf` / `oa_expanded`,",
        "and deterministic local coordinate scanning (`--scan-only`, 0 LLM tokens).",
        "",
        "## Corpus Summary",
        "",
        f"- **Total papers:** {stats['total_papers']} ({stats['positive_papers']} occurrence-bearing + {stats['negative_control_papers']} negative controls)",
        f"- **Unique journals:** {stats['unique_journals']}",
        f"- **Total scanned coordinate mentions:** {stats['total_scanned_points']}",
        f"- **Total tables:** {stats['total_tables']}",
        f"- **Total XML size:** {stats['total_size_mb']:.2f} MB",
        f"- **Overlap with existing benchmarks:** DOI={overlap_doi}, PMCID={overlap_pmc}",
        "",
        "| Stratum | Papers | Unique Journals | Scanned Points | Tables | Size (MB) |",
        "|---|---:|---:|---:|---:|---:|",
    ]
    for st, s in serial_strata.items():
        lines.append(
            f"| `{st}` | {s['papers']} | {s['unique_journals']} | {s['scanned_points']} | {s['tables']} | {s['size_mb']:.2f} |"
        )
    lines += [
        "",
        "## Journals",
        "",
        "| Journal | Papers |",
        "|---|---:|",
    ]
    for j, cnt in journal_counts.most_common():
        lines.append(f"| {j} | {cnt} |")

    lines += [
        "",
        "## Verification",
        "",
        "```powershell",
        '& ".\\.tools\\arete\\venv\\Scripts\\python.exe" tools\\corpus\\build_oa_corpus_100.py --verify',
        "```",
        "",
        "## Full Paper Index",
        "",
        "| # | paper_id | stratum | journal | year | pts | tables | DOI |",
        "|---:|---|---|---|---:|---:|---:|---|",
    ]
    for idx, r in enumerate(rows, 1):
        lines.append(
            f"| {idx} | `{r['paper_id']}` | `{r['stratum']}` | {r['journal']} | {r['pub_year']} | "
            f"{r['scanned_points']} | {r['tables']} | {r['doi']} |"
        )
    README_PATH.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return stats


def build_corpus() -> int:
    DOCS_ROOT.mkdir(parents=True, exist_ok=True)
    excl_dois, excl_pmcids = _load_excluded_ids()
    seen_dois = set(excl_dois)
    seen_pmcids = set(excl_pmcids)
    print(f"Loaded exclusion list: {len(excl_dois)} DOIs, {len(excl_pmcids)} PMCIDs from existing benchmarks")

    rows: list[dict[str, Any]] = []
    with httpx.Client(timeout=20.0, follow_redirects=True, headers={"User-Agent": "occsift-corpus100/0.2"}) as client:
        for spec in STRATA:
            stratum = str(spec["stratum"])
            target = int(spec["target"])
            expect_coords = bool(spec["expect_coords"])
            queries = list(spec["queries"])
            sdir = DOCS_ROOT / stratum
            sdir.mkdir(parents=True, exist_ok=True)

            collected = 0
            stratum_journals: Counter[str] = Counter()

            # 1. Resume: validate & reuse existing XMLs in stratum folder
            for existing in sorted(sdir.glob("*.xml")):
                if collected >= target:
                    existing.unlink(missing_ok=True)
                    continue
                xml_bytes = existing.read_bytes()
                if not (MIN_BYTES <= len(xml_bytes) <= MAX_BYTES):
                    existing.unlink(missing_ok=True)
                    continue
                meta = _extract_xml_metadata(xml_bytes)
                if not _is_cc_by(meta["license"]):
                    existing.unlink(missing_ok=True)
                    continue
                pmcid_m = re.search(r"(pmc\d+)", existing.stem, re.I)
                pmcid = pmcid_m.group(1).upper() if pmcid_m else ""
                doi = meta["doi"]
                if not pmcid or not doi or doi.lower() in seen_dois or pmcid in seen_pmcids:
                    existing.unlink(missing_ok=True)
                    continue
                try:
                    blocks, headings, tables, points, doc_title = _scan_xml(existing)
                except Exception:
                    existing.unlink(missing_ok=True)
                    continue
                if expect_coords and not (MIN_POS_POINTS <= points <= MAX_POS_POINTS):
                    existing.unlink(missing_ok=True)
                    continue
                if not expect_coords and (points != 0 or tables < 1):
                    existing.unlink(missing_ok=True)
                    continue
                seen_dois.add(doi.lower())
                seen_pmcids.add(pmcid)
                jname = meta["journal"] or "(unknown)"
                stratum_journals[jname] += 1
                collected += 1
                rows.append(
                    {
                        "paper_id": existing.stem,
                        "stratum": stratum,
                        "pmcid": pmcid,
                        "doi": doi,
                        "journal": jname,
                        "pub_year": meta["pub_year"],
                        "license": meta["license"],
                        "title": meta["title"] or doc_title,
                        "relative_path": str(existing.relative_to(OUT_ROOT)).replace("\\", "/"),
                        "bytes": len(xml_bytes),
                        "sha256": _sha256(xml_bytes),
                        "blocks": blocks,
                        "headings": headings,
                        "tables": tables,
                        "scanned_points": points,
                        "expect_coords": expect_coords,
                    }
                )
            if collected:
                print(f"[{stratum}] Reused {collected}/{target} existing valid XMLs", flush=True)

            # 2. Search & download with journal diversity cap (relax cap only on final fallback pass)
            passes = [DEFAULT_JOURNAL_CAP, target] if expect_coords else [8, target]
            for pass_idx, j_cap in enumerate(passes):
                if collected >= target:
                    break
                if pass_idx > 0:
                    print(f"[{stratum}] Relaxing journal cap to {j_cap} (have {collected}/{target})", flush=True)
                for query in queries:
                    if collected >= target:
                        break
                    cursor = "*"
                    for page_idx in range(MAX_CURSOR_PAGES):
                        if collected >= target:
                            break
                        resp = _get_with_retry(
                            client,
                            SEARCH_URL,
                            params={
                                "query": query,
                                "format": "json",
                                "pageSize": 50,
                                "cursorMark": cursor,
                                "sort": "P_PDATE_D desc",
                            },
                        )
                        if resp is None or resp.status_code != 200:
                            print(f"  [WARN] Search failed ({stratum}, p{page_idx + 1}): {query[:65]}...", flush=True)
                            break
                        payload = resp.json()
                        results = payload.get("resultList", {}).get("result", [])
                        next_cursor = payload.get("nextCursorMark")
                        if not results:
                            break

                        for cand in results:
                            if collected >= target:
                                break
                            pmcid = (cand.get("pmcid") or "").strip().upper()
                            doi = (cand.get("doi") or "").strip()
                            cand_journal = (cand.get("journalTitle") or "").strip()
                            if not pmcid or not doi:
                                continue
                            if doi.lower() in seen_dois or pmcid in seen_pmcids:
                                continue
                            if cand_journal and stratum_journals[cand_journal] >= j_cap:
                                continue

                            xml_resp = _get_with_retry(client, FULLTEXT_URL.format(pmcid=pmcid))
                            if xml_resp is None or xml_resp.status_code != 200:
                                continue
                            xml_bytes = xml_resp.content
                            if not (MIN_BYTES <= len(xml_bytes) <= MAX_BYTES):
                                continue

                            meta = _extract_xml_metadata(xml_bytes)
                            if not _is_cc_by(meta["license"]):
                                continue
                            jname = meta["journal"] or cand_journal or "(unknown)"
                            if stratum_journals[jname] >= j_cap:
                                continue
                            xml_doi = meta["doi"] or doi
                            if xml_doi.lower() in seen_dois:
                                continue

                            pub_year = meta["pub_year"] or (cand.get("pubYear") or "").strip() or "nd"
                            slug = f"{stratum}_{pmcid.lower()}_{pub_year}"
                            dest = sdir / f"{slug}.xml"
                            dest.write_bytes(xml_bytes)

                            try:
                                blocks, headings, tables, points, doc_title = _scan_xml(dest)
                            except Exception:
                                dest.unlink(missing_ok=True)
                                continue

                            if expect_coords and not (MIN_POS_POINTS <= points <= MAX_POS_POINTS):
                                dest.unlink(missing_ok=True)
                                continue
                            if not expect_coords and (points != 0 or tables < 1):
                                dest.unlink(missing_ok=True)
                                continue

                            seen_dois.add(xml_doi.lower())
                            seen_dois.add(doi.lower())
                            seen_pmcids.add(pmcid)
                            stratum_journals[jname] += 1
                            collected += 1
                            rows.append(
                                {
                                    "paper_id": slug,
                                    "stratum": stratum,
                                    "pmcid": pmcid,
                                    "doi": xml_doi,
                                    "journal": jname,
                                    "pub_year": pub_year,
                                    "license": meta["license"],
                                    "title": meta["title"] or re.sub(r"<[^>]+>", "", cand.get("title") or "").strip()[:220] or doc_title,
                                    "relative_path": str(dest.relative_to(OUT_ROOT)).replace("\\", "/"),
                                    "bytes": len(xml_bytes),
                                    "sha256": _sha256(xml_bytes),
                                    "blocks": blocks,
                                    "headings": headings,
                                    "tables": tables,
                                    "scanned_points": points,
                                    "expect_coords": expect_coords,
                                }
                            )
                            print(
                                f"  [OK {collected:2d}/{target}] {slug} | {jname[:28]} ({pub_year}) | pts={points} tbl={tables}",
                                flush=True,
                            )
                            time.sleep(0.08)

                        if not next_cursor or next_cursor == cursor:
                            break
                        cursor = next_cursor

            print(f"[{stratum}] FINAL: {collected}/{target} | journals={dict(stratum_journals.most_common())}", flush=True)

    stats = _write_outputs(rows, excl_dois, excl_pmcids)
    print(
        f"\n[DONE] Saved {stats['total_papers']}/100 papers "
        f"({stats['unique_journals']} journals, {stats['total_scanned_points']} pts, "
        f"{stats['total_tables']} tables, {stats['total_size_mb']:.2f} MB) -> {OUT_ROOT}"
    )
    return 0 if stats["total_papers"] == 100 else 1


def verify_corpus() -> int:
    errors: list[str] = []
    if not MANIFEST_PATH.is_file():
        print(f"FAIL: missing {MANIFEST_PATH}")
        return 1

    excl_dois, excl_pmcids = _load_excluded_ids()
    with MANIFEST_PATH.open("r", encoding="utf-8-sig", newline="") as fh:
        rows = list(csv.DictReader(fh))

    expected_quotas = {s["stratum"]: s["target"] for s in STRATA}
    actual_quotas: Counter[str] = Counter()
    seen_dois: set[str] = set()
    seen_pmcids: set[str] = set()

    for idx, row in enumerate(rows, 1):
        pid = row["paper_id"]
        st = row["stratum"]
        actual_quotas[st] += 1
        doi = (row["doi"] or "").strip().lower()
        pmcid = (row["pmcid"] or "").strip().upper()
        expect_coords = str(row["expect_coords"]).lower() == "true"

        if not doi or doi in seen_dois:
            errors.append(f"[{pid}] Duplicate or empty DOI: {doi}")
        if not pmcid or pmcid in seen_pmcids:
            errors.append(f"[{pid}] Duplicate or empty PMCID: {pmcid}")
        if doi in excl_dois:
            errors.append(f"[{pid}] DOI overlaps existing benchmark: {doi}")
        if pmcid in excl_pmcids:
            errors.append(f"[{pid}] PMCID overlaps existing benchmark: {pmcid}")
        seen_dois.add(doi)
        seen_pmcids.add(pmcid)

        fpath = OUT_ROOT / row["relative_path"]
        if not fpath.is_file():
            errors.append(f"[{pid}] Missing file: {fpath}")
            continue
        data = fpath.read_bytes()
        sha = _sha256(data)
        if sha != row["sha256"]:
            errors.append(f"[{pid}] SHA-256 mismatch")
        meta = _extract_xml_metadata(data)
        if not _is_cc_by(meta["license"]):
            errors.append(f"[{pid}] Non-CC-BY XML license: {meta['license']!r}")
        try:
            _, _, tables, points, _ = _scan_xml(fpath)
        except Exception as exc:
            errors.append(f"[{pid}] Parse failed: {exc}")
            continue
        if expect_coords and not (MIN_POS_POINTS <= points <= MAX_POS_POINTS):
            errors.append(f"[{pid}] Positive paper points out of range: {points}")
        if not expect_coords and points != 0:
            errors.append(f"[{pid}] Negative control has non-zero points: {points}")
        manifest_points = int(row["scanned_points"])
        if points < manifest_points:
            errors.append(f"[{pid}] Scanned points regression: disk={points} < manifest={manifest_points}")
        elif expect_coords and points > manifest_points:
            print(f"  [INFO] scanner recall gain: {pid} disk={points} > manifest={manifest_points}", flush=True)
        if idx % 25 == 0:
            print(f"  verified {idx}/{len(rows)}...", flush=True)

    if len(rows) != 100:
        errors.append(f"Expected 100 total rows, got {len(rows)}")
    for st, q in expected_quotas.items():
        if actual_quotas[st] != q:
            errors.append(f"Stratum {st}: expected {q}, got {actual_quotas[st]}")

    if errors:
        print(f"FAIL ({len(errors)} error(s)):")
        for e in errors[:30]:
            print(f"  ERROR: {e}")
        return 1

    print(
        f"PASS: 100/100 verified | quotas={dict(actual_quotas)} | "
        f"unique_dois={len(seen_dois)} | unique_pmcids={len(seen_pmcids)} | overlap=0"
    )
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Build/verify 100-paper CC-BY OA corpus.")
    parser.add_argument("--verify", action="store_true", help="Strictly verify existing manifest & XML files.")
    args = parser.parse_args()
    return verify_corpus() if args.verify else build_corpus()


if __name__ == "__main__":
    raise SystemExit(main())
