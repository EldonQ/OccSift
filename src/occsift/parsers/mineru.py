"""MinerU API v4 cloud PDF OCR, layout, and table extraction client with SHA-256 caching."""

from __future__ import annotations

import hashlib
import html
import io
import json
import re
import time
import zipfile
from collections import defaultdict
from collections.abc import Callable
from pathlib import Path
from typing import Optional

import httpx

from occsift.config import MinerUConfig
from occsift.schemas import DocumentBlock, PageContent, ParsedDocument, TableCell, TableRow
from occsift.parsers.table_ids import cell_id, column_id, row_id


_INLINE_LATEX_DEG_RE = re.compile(r"\$([^$\n]{1,90}\\circ[^$\n]{0,60})\$")


def _normalize_inline_latex_degrees(text: str) -> str:
    """Convert inline MinerU LaTeX degree/DMS spans (e.g. $40^{\\circ}41'$ N) into Unicode °/'/\"."""
    if "\\circ" not in text:
        return text

    def _repl(match: re.Match[str]) -> str:
        inner = match.group(1)
        if re.search(r"\\(?:frac|sum|int|sqrt|alpha|beta|gamma|sigma|times|neq)\b|=", inner):
            return match.group(0)
        s = re.sub(r"\^\s*\{\s*\\circ\s*\}|\\circ\b", "°", inner)
        s = re.sub(r"\^\s*\{\s*\\prime\s*\\prime\s*\}|\\prime\s*\\prime\b", '"', s)
        s = re.sub(r"\^\s*\{\s*\\prime\s*\}|\\prime\b", "'", s)
        s = re.sub(r"\\(?:mathrm|text|operatorname)\s*\{([^{}]+)\}", r"\1", s)
        s = re.sub(r"\\(?:leqslant|leq)\b", "≤", s)
        s = re.sub(r"\\(?:geqslant|geq)\b", "≥", s)
        s = re.sub(r"\\(?:sim|approx)\b", "~", s)
        s = re.sub(r"\s*°\s*", "°", s)
        s = re.sub(r"\s*'\s*", "'", s)
        s = re.sub(r'\s*"\s*', '"', s)
        s = re.sub(r"\s*-\s*", "-", s)
        return s.strip()

    return _INLINE_LATEX_DEG_RE.sub(_repl, text)


def _clean_mineru_text(text: str) -> str:
    """Normalize MinerU VLM markdown escapes, inline LaTeX degrees, and text-only LaTeX array headings."""
    cleaned = text.strip()
    if cleaned.startswith("$$") and cleaned.endswith("$$") and "\\text" in cleaned:
        inner = cleaned[2:-2]
        if not re.search(r"\\(?:frac|sum|int|sqrt|alpha|beta|gamma|sigma|times|leq|geq|neq)\b|=", inner):
            text_parts = [m.strip() for m in re.findall(r"\\text\s*\{([^{}]+)\}", inner) if m.strip()]
            if text_parts:
                cleaned = "\n".join(text_parts)
                cleaned = re.sub(r"\s*-\s*", "-", cleaned)
                cleaned = re.sub(r"\s+,", ",", cleaned)
    cleaned = _normalize_inline_latex_degrees(cleaned)
    cleaned = re.sub(r"\\([_&~%-])", r"\1", cleaned)
    return cleaned.strip()


_SKIP_MINERU_BLOCK_TYPES = frozenset(
    {"header", "footer", "page_number", "page_footnote", "aside_text", "discarded"}
)


def _html_table_expand_grid(table_html: str) -> list[list[str]]:
    """Expand HTML table rows into a 2D text grid with full rowspan/colspan alignment."""
    spans: dict[tuple[int, int], str] = {}
    grid: list[list[str]] = []
    for tr_match in re.finditer(r"<tr[^>]*>(.*?)</tr>", table_html, re.DOTALL | re.IGNORECASE):
        width = max((col for rem, col in spans if rem > 0), default=-1) + 1
        row: list[str | None] = [None] * max(width, 20)
        for (rem, col), val in spans.items():
            if rem > 0:
                row[col] = val
        col = 0
        next_spans = {(rem - 1, c): val for (rem, c), val in spans.items() if rem > 1}
        has_cell = False
        for cell_match in re.finditer(
            r"<t([dh])([^>]*)>(.*?)</t\1>", tr_match.group(1), re.DOTALL | re.IGNORECASE
        ):
            has_cell = True
            while col < len(row) and row[col] is not None:
                col += 1
            attrs = cell_match.group(2)
            rowspan_match = re.search(r"rowspan\s*=\s*['\"]?(\d+)", attrs, re.IGNORECASE)
            colspan_match = re.search(r"colspan\s*=\s*['\"]?(\d+)", attrs, re.IGNORECASE)
            rowspan = max(1, min(int(rowspan_match.group(1)), 200)) if rowspan_match else 1
            colspan = max(1, min(int(colspan_match.group(1)), 50)) if colspan_match else 1
            text = _normalize_inline_latex_degrees(
                re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", cell_match.group(3)))).strip()
            )
            if col + colspan > len(row):
                row.extend([None] * (col + colspan - len(row)))
            for offset in range(colspan):
                row[col + offset] = text
                if rowspan > 1:
                    next_spans[(rowspan - 1, col + offset)] = text
            col += colspan
        if not has_cell:
            continue
        while row and row[-1] is None:
            row.pop()
        expanded = [cell if cell is not None else "" for cell in row]
        if any(expanded):
            grid.append(expanded)
        spans = {key: val for key, val in next_spans.items() if key[0] > 0}
    return grid


def _html_table_to_text(table_html: str) -> str:
    """Convert HTML table markup from MinerU content_list into readable pipe-delimited rows."""
    grid = _html_table_expand_grid(table_html)
    if grid:
        return "\n".join(" | ".join(row) for row in grid)
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", table_html))).strip()


def _html_table_to_rows(table_html: str, table_id: str) -> list[TableRow]:
    rows: list[TableRow] = []
    for row_index, expanded in enumerate(_html_table_expand_grid(table_html), start=1):
        rid = row_id(table_id, row_index)
        cells = [
            TableCell(
                cell_id=cell_id(table_id, row_index, column_index),
                row_id=rid,
                column_id=column_id(table_id, column_index),
                text=text,
            )
            for column_index, text in enumerate(expanded, start=1)
        ]
        if cells:
            rows.append(TableRow(row_id=rid, cells=cells))
    return rows


class MinerUClient:
    """Client for MinerU API v4 batch local-PDF parsing with local disk caching."""

    def __init__(
        self,
        config: MinerUConfig,
        http_client: Optional[httpx.Client] = None,
    ) -> None:
        self.config = config
        self._external_client = http_client

    def _get_client(self) -> httpx.Client:
        if self._external_client is not None:
            return self._external_client
        return httpx.Client(timeout=self.config.timeout_s, trust_env=not self.config.bypass_proxy)

    def _auth_headers(self, token: str) -> dict[str, str]:
        return {
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
        }

    def _cache_subdir(self, pdf_bytes: bytes) -> Path:
        digest = hashlib.sha256(pdf_bytes).hexdigest()[:16]
        key = f"{digest}_{self.config.model_version}_{int(self.config.is_ocr)}"
        return Path(self.config.cache_dir) / key

    def _find_cached_artifacts(self, cache_dir: Path) -> tuple[Optional[Path], Optional[Path]]:
        if not cache_dir.is_dir():
            return None, None
        content_lists = sorted(cache_dir.rglob("*content_list.json"))
        full_mds = sorted(cache_dir.rglob("full.md"))
        if not full_mds:
            full_mds = sorted(cache_dir.rglob("*.md"))
        return (content_lists[0] if content_lists else None), (full_mds[0] if full_mds else None)

    def _build_document_from_artifacts(
        self,
        pdf_path: Path,
        doc_id: str,
        content_list_path: Optional[Path],
        md_path: Optional[Path],
    ) -> ParsedDocument:
        pages: list[PageContent] = []
        blocks: list[DocumentBlock] = []
        title = pdf_path.stem

        if content_list_path is not None and content_list_path.is_file():
            items = json.loads(content_list_path.read_text(encoding="utf-8"))
            by_page: dict[int, list[str]] = defaultdict(list)
            table_counter = 0
            for item in items:
                if not isinstance(item, dict):
                    continue
                page_idx = int(item.get("page_idx", 0)) + 1
                item_type = item.get("type", "text")
                if item_type in _SKIP_MINERU_BLOCK_TYPES:
                    continue
                text = _clean_mineru_text(item.get("text") or "")
                bbox_value = item.get("bbox")
                bbox = tuple(float(value) for value in bbox_value) if isinstance(bbox_value, list) and len(bbox_value) == 4 else None
                block_id = f"{doc_id}_p{page_idx}_b{len(by_page[page_idx]) + 1}"

                if item_type == "table":
                    table_html = (item.get("table_body") or "").strip()
                    table_text = _html_table_to_text(table_html) if table_html else text
                    caption = " ".join(item.get("table_caption") or []).strip()
                    block_text = "\n".join(part for part in (caption, table_text) if part)
                    if block_text:
                        table_counter += 1
                        table_id = f"{doc_id}_t{table_counter}"
                        rows = _html_table_to_rows(table_html, table_id) if table_html else []
                        by_page[page_idx].append(block_text)
                        blocks.append(
                            DocumentBlock(
                                block_id=block_id,
                                page_start=page_idx,
                                page_end=page_idx,
                                block_type="table",
                                text=block_text,
                                bbox=bbox,
                                table_id=table_id,
                                rows=rows,
                            )
                        )
                elif text:
                    text_level = item.get("text_level")
                    block_type = "heading" if text_level is not None else "text"
                    if text_level is not None:
                        prefix = "#" * min(4, max(1, int(text_level)))
                        rendered = f"{prefix} {text}"
                        by_page[page_idx].append(rendered)
                        if title == pdf_path.stem and len(text) >= 4:
                            title = text[:200]
                    else:
                        rendered = text
                        by_page[page_idx].append(text)
                    blocks.append(
                        DocumentBlock(
                            block_id=block_id,
                            page_start=page_idx,
                            page_end=page_idx,
                            block_type=block_type,
                            text=rendered,
                            bbox=bbox,
                        )
                    )

            for pno in sorted(by_page.keys()):
                pages.append(PageContent(page_number=pno, text="\n\n".join(by_page[pno])))

        if not pages and md_path is not None and md_path.is_file():
            md_text = md_path.read_text(encoding="utf-8")
            for line in md_text.splitlines():
                cleaned = line.strip().lstrip("#").strip()
                if len(cleaned) >= 4:
                    title = cleaned[:200]
                    break
            pages = [PageContent(page_number=1, text=md_text)]
            blocks = [
                DocumentBlock(
                    block_id=f"{doc_id}_p1_b1",
                    page_start=1,
                    page_end=1,
                    text=md_text,
                )
            ]

        if not pages:
            raise RuntimeError(f"MinerU output contained no extractable text for {pdf_path.name}")

        return ParsedDocument(
            doc_id=doc_id,
            source_path=str(pdf_path),
            title=title,
            pages=pages,
            blocks=blocks,
        )

    def parse_pdf(
        self,
        pdf_path: str | Path,
        doc_id: Optional[str] = None,
        on_event: Optional[Callable[[dict[str, object]], None]] = None,
    ) -> ParsedDocument:
        """Parse a local PDF via MinerU API v4 (with SHA-256 disk cache)."""
        def _emit(event: dict[str, object]) -> None:
            if on_event is not None:
                on_event(event)

        path = Path(pdf_path)
        if not path.is_file():
            raise FileNotFoundError(f"PDF not found: {path}")

        pdf_bytes = path.read_bytes()
        resolved_doc_id = doc_id or f"{path.stem}_{hashlib.sha1(str(path.resolve()).encode('utf-8')).hexdigest()[:8]}"
        cache_dir = self._cache_subdir(pdf_bytes)

        cached_cl, cached_md = self._find_cached_artifacts(cache_dir)
        if cached_cl is not None or cached_md is not None:
            _emit({"stage": "mineru_cache_hit", "file": path.name})
            return self._build_document_from_artifacts(path, resolved_doc_id, cached_cl, cached_md)

        token = self.config.resolve_api_token()
        if not token:
            raise ValueError(
                "MinerU API token is required when mineru.enabled=True "
                "(set `mineru.api_token` or `MINERU_API_KEY` in .env)."
            )

        api_base = self.config.api_base.rstrip("/")
        data_id = hashlib.sha1(pdf_bytes).hexdigest()[:12]
        headers = self._auth_headers(token)

        close_after = self._external_client is None
        client = self._get_client()
        try:
            # A completed result can be polled again after a failed CDN download.
            # Keep only its batch ID locally, never the signed URL or auth header.
            resume = cache_dir / ".completed-batch"
            batch_id = ""
            if resume.is_file() and time.time() - resume.stat().st_mtime < 6 * 3600:
                saved = resume.read_text(encoding="utf-8").strip()
                if re.fullmatch(r"[\w-]+", saved):
                    batch_id = saved
            if not batch_id:
                _emit({"stage": "mineru_upload", "file": path.name, "model_version": self.config.model_version})
                # Step 1: Request pre-signed batch upload URL
                batch_req = {
                    "enable_formula": self.config.enable_formula,
                    "enable_table": self.config.enable_table,
                    "model_version": self.config.model_version,
                    "language": self.config.language,
                    "files": [
                        {
                            "name": path.name,
                            "is_ocr": self.config.is_ocr,
                            "data_id": data_id,
                        }
                    ],
                }
                resp = client.post(f"{api_base}/file-urls/batch", headers=headers, json=batch_req)
                resp.raise_for_status()
                resp_json = resp.json()
                if resp_json.get("code") != 0:
                    raise RuntimeError(f"MinerU batch request failed: {resp_json.get('msg') or resp_json}")

                data_block = resp_json.get("data") or {}
                batch_id = data_block.get("batch_id")
                file_urls = data_block.get("file_urls") or []
                if not batch_id or not file_urls:
                    raise RuntimeError(f"MinerU returned incomplete batch payload: {resp_json}")

                # Step 2: Upload raw PDF bytes to OSS pre-signed URL WITHOUT Authorization header
                put_resp = client.put(file_urls[0], content=pdf_bytes)
                put_resp.raise_for_status()

            # Step 3: Poll batch results until done or failed
            deadline = time.monotonic() + self.config.timeout_s
            full_zip_url: Optional[str] = None
            poll_attempt = 0
            last_state: Optional[str] = None
            while time.monotonic() <= deadline:
                poll_attempt += 1
                poll_resp = client.get(
                    f"{api_base}/extract-results/batch/{batch_id}",
                    headers=headers,
                )
                if poll_resp.status_code in (404, 410):
                    resume.unlink(missing_ok=True)
                poll_resp.raise_for_status()
                poll_json = poll_resp.json()
                if poll_json.get("code") != 0:
                    raise RuntimeError(f"MinerU polling error: {poll_json.get('msg') or poll_json}")

                items = (poll_json.get("data") or {}).get("extract_result") or []
                target = next(
                    (
                        it
                        for it in items
                        if it.get("data_id") == data_id or it.get("file_name") == path.name
                    ),
                    items[0] if items else None,
                )
                if target:
                    state = target.get("state")
                    if state != last_state or poll_attempt % 3 == 0:
                        _emit(
                            {
                                "stage": "mineru_poll",
                                "file": path.name,
                                "batch_id": batch_id,
                                "state": state or "pending",
                                "attempt": poll_attempt,
                            }
                        )
                        last_state = state
                    if state == "done":
                        full_zip_url = target.get("full_zip_url")
                        break
                    if state == "failed":
                        raise RuntimeError(
                            f"MinerU parsing failed for {path.name}: {target.get('err_msg', 'unknown error')}"
                        )

                time.sleep(self.config.poll_interval_s)

            if not full_zip_url:
                raise TimeoutError(f"MinerU timed out after {self.config.timeout_s}s for {path.name}")

            # Step 4: Download and extract result ZIP into SHA-256 cache directory
            _emit({"stage": "mineru_download", "file": path.name})
            cache_dir.mkdir(parents=True, exist_ok=True)
            resume.write_text(str(batch_id), encoding="utf-8")
            zip_resp = client.get(full_zip_url)
            zip_resp.raise_for_status()
            with zipfile.ZipFile(io.BytesIO(zip_resp.content)) as zf:
                zf.extractall(cache_dir)
            resume.unlink(missing_ok=True)
        finally:
            if close_after:
                client.close()

        cached_cl, cached_md = self._find_cached_artifacts(cache_dir)
        return self._build_document_from_artifacts(path, resolved_doc_id, cached_cl, cached_md)

    def test_connection(self) -> tuple[bool, str]:
        """Verify that MinerU token is configured and API base responds without auth failure."""
        token = self.config.resolve_api_token()
        if not token:
            return False, "MinerU token missing (set `MINERU_API_KEY` in .env or environment)."

        api_base = self.config.api_base.rstrip("/")
        close_after = self._external_client is None
        client = self._get_client()
        try:
            resp = client.get(
                f"{api_base}/extract-results/batch/occsift-ping-check",
                headers=self._auth_headers(token),
                timeout=min(self.config.timeout_s, 15.0),
            )
            if resp.status_code in (401, 403):
                return False, f"MinerU authentication failed (HTTP {resp.status_code})."
            if resp.status_code < 500:
                return True, (
                    f"MinerU API reachable at {api_base} "
                    f"(model_version={self.config.model_version}, token=configured)"
                )
            return False, f"MinerU server error HTTP {resp.status_code}: {resp.text[:200]}"
        except Exception as exc:
            return False, f"MinerU connection failed: {exc}"
        finally:
            if close_after:
                client.close()
