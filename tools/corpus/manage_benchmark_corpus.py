from __future__ import annotations

import argparse
import csv
import hashlib
import json
import shutil
import time
from datetime import datetime, timezone
from pathlib import Path

import httpx
import pymupdf


FIELDS = [
    "paper_id",
    "title",
    "doi",
    "year",
    "language",
    "taxon_group",
    "source",
    "source_url",
    "pdf_url",
    "license",
    "retrieved_at",
    "sha256",
    "pages",
    "split",
    "has_coordinates",
    "notes",
]


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for block in iter(lambda: fh.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def read_manifest(corpus: Path) -> list[dict[str, str]]:
    path = corpus / "manifest.csv"
    if not path.exists():
        return []
    with path.open("r", encoding="utf-8-sig", newline="") as fh:
        return list(csv.DictReader(fh))


def write_manifest(corpus: Path, rows: list[dict[str, str]]) -> None:
    with (corpus / "manifest.csv").open("w", encoding="utf-8-sig", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=FIELDS)
        writer.writeheader()
        writer.writerows(rows)


def _download_pdf(url: str) -> tuple[bytes, int, str]:
    last_error: Exception | None = None
    for attempt in range(5):
        try:
            with httpx.Client(follow_redirects=True, timeout=90.0) as client:
                response = client.get(url, headers={"User-Agent": "occsift-benchmark/0.1"})
                response.raise_for_status()
                return response.content, response.status_code, response.headers.get("content-type", "")
        except httpx.HTTPError as exc:
            last_error = exc
            if attempt == 4:
                raise
            time.sleep(2 ** attempt)
    raise RuntimeError(f"PDF download failed: {last_error}")


def add_paper(args: argparse.Namespace) -> None:
    corpus = args.corpus
    if (corpus / "freeze.json").exists():
        raise SystemExit("Choose a new corpus for additions to a frozen dataset.")
    (corpus / "provenance").mkdir(parents=True, exist_ok=True)
    rows = read_manifest(corpus)
    if any(row["paper_id"] == args.paper_id for row in rows):
        raise SystemExit(f"paper_id already exists: {args.paper_id}")
    if args.doi and any(row["doi"].lower() == args.doi.lower() for row in rows):
        raise SystemExit(f"DOI already exists: {args.doi}")

    target = corpus / "documents" / args.language / args.taxon_group / f"{args.paper_id}.pdf"
    target.parent.mkdir(parents=True, exist_ok=True)
    retrieved_at = datetime.now(timezone.utc).isoformat()
    http_status = ""
    content_type = ""

    if args.pdf_path:
        if not args.pdf_path.is_file():
            raise SystemExit(f"PDF not found: {args.pdf_path}")
        shutil.copy2(args.pdf_path, target)
    elif args.pdf_url:
        content, http_status, content_type = _download_pdf(args.pdf_url)
        if not content.startswith(b"%PDF"):
            raise SystemExit(f"URL did not return a PDF: {args.pdf_url} ({content_type})")
        target.write_bytes(content)
    else:
        target = None

    pages = ""
    digest = ""
    if target is not None:
        try:
            with pymupdf.open(target) as doc:
                pages = str(len(doc))
        except Exception:
            target.unlink(missing_ok=True)
            raise
        digest = sha256(target)

    row = {field: "" for field in FIELDS}
    row.update(
        paper_id=args.paper_id,
        title=args.title,
        doi=args.doi,
        year=str(args.year),
        language=args.language,
        taxon_group=args.taxon_group,
        source=args.source,
        source_url=args.source_url,
        pdf_url=args.pdf_url,
        license=args.license,
        retrieved_at=retrieved_at,
        sha256=digest,
        pages=pages,
        split=args.split,
        has_coordinates=args.has_coordinates,
        notes=args.notes,
    )
    rows.append(row)
    write_manifest(corpus, rows)

    provenance = {
        "paper_id": args.paper_id,
        "title": args.title,
        "doi": args.doi or None,
        "source": args.source,
        "source_url": args.source_url,
        "pdf_url": args.pdf_url or None,
        "license": args.license,
        "retrieved_at": retrieved_at,
        "http_status": http_status or None,
        "content_type": content_type or None,
        "sha256": digest or None,
        "pages": int(pages) if pages else None,
        "local_path": str(target.relative_to(corpus)) if target is not None else None,
    }
    (corpus / "provenance" / f"{args.paper_id}.json").write_text(
        json.dumps(provenance, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(f"added {args.paper_id}: {target or 'metadata only'}")


def validate_corpus(corpus: Path) -> None:
    rows = read_manifest(corpus)
    if not rows:
        raise SystemExit(f"No manifest rows in {corpus}")
    freeze = corpus / "freeze.json"
    frozen = {}
    if freeze.is_file():
        frozen = {p["paper_id"]: p for p in json.loads(freeze.read_text(encoding="utf-8"))["papers"]}
        if set(frozen) != {row["paper_id"] for row in rows}:
            raise SystemExit("Frozen paper IDs differ from the manifest")
    errors: list[str] = []
    seen_ids: set[str] = set()
    seen_dois: set[str] = set()
    for row in rows:
        paper_id = row["paper_id"]
        if paper_id in seen_ids:
            errors.append(f"duplicate paper_id: {paper_id}")
        seen_ids.add(paper_id)
        doi = row["doi"].lower()
        if doi:
            if doi in seen_dois:
                errors.append(f"duplicate DOI: {doi}")
            seen_dois.add(doi)
        pdf = corpus / "documents" / row["language"] / row["taxon_group"] / f"{paper_id}.pdf"
        if row["sha256"]:
            if not pdf.is_file():
                errors.append(f"missing PDF: {pdf}")
            elif sha256(pdf) != row["sha256"]:
                errors.append(f"checksum mismatch: {pdf}")
            elif row["pages"]:
                with pymupdf.open(pdf) as doc:
                    if len(doc) != int(row["pages"]):
                        errors.append(f"page count mismatch: {pdf}")
        truth = corpus / "ground_truth" / f"{paper_id}.csv"
        if paper_id in frozen:
            item = frozen[paper_id]
            if item["pdf_sha256"] != row["sha256"]:
                errors.append(f"PDF hash differs from freeze: {paper_id}")
            if not truth.is_file() or sha256(truth) != item["ground_truth_sha256"]:
                errors.append(f"ground truth differs from freeze: {paper_id}")
        elif not (corpus / "provenance" / f"{paper_id}.json").is_file():
            errors.append(f"missing provenance: {paper_id}")
        if truth.is_file():
            with truth.open("r", encoding="utf-8-sig", newline="") as fh:
                truth_rows = list(csv.DictReader(fh))
            for index, item in enumerate(truth_rows, start=2):
                if item.get("paper_id") not in (None, "", paper_id):
                    errors.append(f"ground-truth paper_id mismatch: {truth}:{index}")
                if not (item.get("scientificName") or "").strip():
                    errors.append(f"missing scientificName: {truth}:{index}")
                for lat_key, lon_key in (("decimalLatitude", "decimalLongitude"), ("decimal_latitude", "decimal_longitude")):
                    lat = (item.get(lat_key) or "").strip()
                    lon = (item.get(lon_key) or "").strip()
                    if lat and not -90 <= float(lat) <= 90:
                        errors.append(f"invalid latitude: {truth}:{index}")
                    if lon and not -180 <= float(lon) <= 180:
                        errors.append(f"invalid longitude: {truth}:{index}")
    if errors:
        raise SystemExit("\n".join(errors))
    annotated = sum((corpus / "ground_truth" / f"{row['paper_id']}.csv").is_file() for row in rows)
    print(f"validated {len(rows)} papers; {annotated} with ground truth")


def write_coverage(corpus: Path) -> None:
    fields = [
        "paper_id", "language", "taxon_group", "year", "pages", "license", "split",
        "ground_truth_records", "records_with_coordinates", "records_with_pages", "annotation_status",
    ]
    output = []
    for row in read_manifest(corpus):
        truth = corpus / "ground_truth" / f"{row['paper_id']}.csv"
        if not truth.is_file():
            continue
        with truth.open("r", encoding="utf-8-sig", newline="") as fh:
            records = list(csv.DictReader(fh))
        output.append(
            {
                "paper_id": row["paper_id"],
                "language": row["language"],
                "taxon_group": row["taxon_group"],
                "year": row["year"],
                "pages": row["pages"],
                "license": row["license"],
                "split": row["split"],
                "ground_truth_records": len(records),
                "records_with_coordinates": sum(bool(item.get("decimalLatitude") and item.get("decimalLongitude")) for item in records),
                "records_with_pages": sum(bool(item.get("page")) for item in records),
                "annotation_status": ";".join(sorted({item.get("annotation_status", "") for item in records if item.get("annotation_status")})),
            }
        )
    with (corpus / "coverage.csv").open("w", encoding="utf-8-sig", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=fields)
        writer.writeheader()
        writer.writerows(output)
    print(f"wrote coverage.csv: {len(output)} papers, {sum(row['ground_truth_records'] for row in output)} records")


def main() -> None:
    parser = argparse.ArgumentParser(description="Manage the versioned occsift benchmark corpus.")
    parser.add_argument("--corpus", type=Path, required=True)
    subparsers = parser.add_subparsers(dest="command", required=True)
    add = subparsers.add_parser("add")
    add.add_argument("--paper-id", required=True)
    add.add_argument("--title", required=True)
    add.add_argument("--doi", default="")
    add.add_argument("--year", type=int, required=True)
    add.add_argument("--language", choices=["zh", "en", "es"], required=True)
    add.add_argument("--taxon-group", required=True)
    add.add_argument("--source", required=True)
    add.add_argument("--source-url", required=True)
    add.add_argument("--pdf-url", default="")
    add.add_argument("--pdf-path", type=Path)
    add.add_argument("--license", required=True)
    add.add_argument("--split", choices=["dev", "test"], default="dev")
    add.add_argument("--has-coordinates", choices=["yes", "no", "partial"], default="partial")
    add.add_argument("--notes", default="")
    add.set_defaults(func=add_paper)
    subparsers.add_parser("validate").set_defaults(func=lambda args: validate_corpus(args.corpus))
    subparsers.add_parser("coverage").set_defaults(func=lambda args: write_coverage(args.corpus))
    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
