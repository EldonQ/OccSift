"""Tests for MinerU API v4 client, ZIP extraction, table parsing, and SHA-256 caching."""

from __future__ import annotations

import io
import json
import zipfile
from pathlib import Path

import httpx
import pytest

from occsift.config import MinerUConfig
from occsift.parsers.document import parse_document
from occsift.parsers.mineru import MinerUClient


def _make_mock_zip_bytes() -> bytes:
    buf = io.BytesIO()
    content_list = [
        {
            "type": "text",
            "text_level": 1,
            "text": "中国短缝藻属植物二新记录",
            "page_idx": 0,
        },
        {
            "type": "text",
            "text": "采自安徽黄山（30°08'N, 118°09'E）溪流中。",
            "page_idx": 0,
        },
        {
            "type": "table",
            "table_caption": ["表1 采样点信息"],
            "table_body": "<table><tr><th>Species</th><th>Locality</th><th>Lat</th><th>Lon</th></tr>"
            "<tr><td>Eunotia incisa</td><td>Anhui</td><td>30.13</td><td>118.15</td></tr></table>",
            "page_idx": 1,
            "bbox": [10, 20, 300, 400],
        },
    ]
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("demo/auto/demo_content_list.json", json.dumps(content_list, ensure_ascii=False))
        zf.writestr("demo/auto/full.md", "# 中国短缝藻属植物二新记录\n\n采自安徽黄山。")
    return buf.getvalue()


def test_mineru_v4_flow_and_sha256_cache(tmp_path: Path) -> None:
    pdf_path = tmp_path / "scanned.pdf"
    pdf_path.write_bytes(b"%PDF-1.4 dummy scanned bytes")

    zip_bytes = _make_mock_zip_bytes()
    calls: list[tuple[str, str, dict[str, str]]] = []
    poll_count = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal poll_count
        calls.append((request.method, str(request.url), dict(request.headers)))

        if request.method == "POST" and str(request.url).endswith("/file-urls/batch"):
            assert request.headers.get("authorization") == "Bearer test-mineru-token"
            return httpx.Response(
                200,
                json={
                    "code": 0,
                    "data": {
                        "batch_id": "batch-123",
                        "file_urls": ["https://oss.example.com/upload/scanned.pdf?sig=abc"],
                    },
                },
            )

        if request.method == "PUT" and "oss.example.com" in str(request.url):
            # Critical: pre-signed OSS PUT must NOT include Authorization header
            assert "authorization" not in {k.lower() for k in request.headers.keys()}
            assert request.content == b"%PDF-1.4 dummy scanned bytes"
            return httpx.Response(200)

        if request.method == "GET" and str(request.url).endswith("/extract-results/batch/batch-123"):
            poll_count += 1
            state = "pending" if poll_count == 1 else "done"
            item = {
                "file_name": "scanned.pdf",
                "state": state,
                "full_zip_url": "https://cdn.example.com/out.zip" if state == "done" else "",
            }
            return httpx.Response(200, json={"code": 0, "data": {"extract_result": [item]}})

        if request.method == "GET" and "cdn.example.com/out.zip" in str(request.url):
            return httpx.Response(200, content=zip_bytes)

        return httpx.Response(404)

    transport = httpx.MockTransport(handler)
    mock_http = httpx.Client(transport=transport)
    cfg = MinerUConfig(
        enabled=True,
        api_token="test-mineru-token",
        poll_interval_s=0.01,
        cache_dir=str(tmp_path / "mineru_cache"),
    )
    client = MinerUClient(cfg, http_client=mock_http)

    # First run hits API
    doc = parse_document(pdf_path, mineru_client=client)
    assert doc.title == "中国短缝藻属植物二新记录"
    assert len(doc.pages) == 2
    assert "30°08'N, 118°09'E" in doc.pages[0].text
    assert "Eunotia incisa | Anhui | 30.13 | 118.15" in doc.pages[1].text
    table_block = next(block for block in doc.blocks if block.block_type == "table")
    assert table_block.page_start == 2
    assert table_block.bbox == (10.0, 20.0, 300.0, 400.0)
    assert table_block.table_id is not None
    assert len(table_block.rows) == 2
    assert table_block.rows[1].cells[0].text == "Eunotia incisa"
    assert table_block.rows[1].cells[0].cell_id.startswith(table_block.table_id)
    assert len(calls) == 5  # POST + PUT + 2 polls + ZIP download

    # Second run hits SHA-256 disk cache (zero additional HTTP calls)
    doc_cached = parse_document(pdf_path, mineru_client=client)
    assert doc_cached.title == doc.title
    assert len(calls) == 5


def test_mineru_test_connection_auth_failure(tmp_path: Path) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(401, json={"msg": "unauthorized"})

    mock_http = httpx.Client(transport=httpx.MockTransport(handler))
    cfg = MinerUConfig(enabled=True, api_token="bad-token", cache_dir=str(tmp_path))
    ok, msg = MinerUClient(cfg, http_client=mock_http).test_connection()
    assert ok is False
    assert "401" in msg


def test_resume_completed_download_does_not_resubmit(tmp_path):
    source = tmp_path / "page.pdf"
    source.write_bytes(b"%PDF-1.4 fake")
    calls = []

    def handler(request):
        calls.append(request.method)
        if request.method == "POST":
            data = {"batch_id": "resume-1", "file_urls": ["https://upload.example.org/file"]}
        elif request.method == "PUT":
            return httpx.Response(200)
        elif request.url.host == "cdn.example.org":
            if calls.count("GET") == 2:
                raise httpx.ConnectError("TLS failed")
            return httpx.Response(200, content=_make_mock_zip_bytes())
        else:
            assert request.url.path.endswith("/resume-1")
            data = {"extract_result": [{"state": "done", "full_zip_url": "https://cdn.example.org/list.zip"}]}
        return httpx.Response(200, json={"code": 0, "data": data})

    config = MinerUConfig(api_token="mock", cache_dir=str(tmp_path / "cache"))
    with httpx.Client(transport=httpx.MockTransport(handler)) as http:
        client = MinerUClient(config, http_client=http)
        with pytest.raises(httpx.ConnectError):
            client.parse_pdf(source)
        assert client.parse_pdf(source).blocks
    assert calls == ["POST", "PUT", "GET", "GET", "GET", "GET"]
    assert not list(tmp_path.rglob(".completed-batch"))


def test_mineru_emits_progress_events(tmp_path: Path) -> None:
    pdf_path = tmp_path / "scan_events.pdf"
    pdf_path.write_bytes(b"%PDF-1.4 events test")
    zip_bytes = _make_mock_zip_bytes()
    poll_count = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal poll_count
        if request.method == "POST":
            return httpx.Response(
                200,
                json={"code": 0, "data": {"batch_id": "evt-1", "file_urls": ["https://oss.example.com/u"]}},
            )
        if request.method == "PUT":
            return httpx.Response(200)
        if request.url.host == "cdn.example.com":
            return httpx.Response(200, content=zip_bytes)
        poll_count += 1
        state = "pending" if poll_count == 1 else "done"
        return httpx.Response(
            200,
            json={
                "code": 0,
                "data": {"extract_result": [{"file_name": "scan_events.pdf", "state": state, "full_zip_url": "https://cdn.example.com/out.zip"}]},
            },
        )

    cfg = MinerUConfig(enabled=True, api_token="tok", poll_interval_s=0.01, cache_dir=str(tmp_path / "cache"))
    events: list[dict[str, object]] = []
    with httpx.Client(transport=httpx.MockTransport(handler)) as http:
        client = MinerUClient(cfg, http_client=http)
        client.parse_pdf(pdf_path, on_event=events.append)
    stages = [e["stage"] for e in events]
    assert "mineru_upload" in stages
    assert "mineru_poll" in stages
    assert "mineru_download" in stages

    cached_events: list[dict[str, object]] = []
    with httpx.Client(transport=httpx.MockTransport(handler)) as http:
        client = MinerUClient(cfg, http_client=http)
        client.parse_pdf(pdf_path, on_event=cached_events.append)
    assert [e["stage"] for e in cached_events] == ["mineru_cache_hit"]


def test_mineru_bypass_proxy_sets_trust_env(monkeypatch: pytest.MonkeyPatch) -> None:
    captured: list[bool] = []
    real_client = httpx.Client

    def spy_client(*args, **kwargs):
        captured.append(kwargs.get("trust_env", True))
        return real_client(*args, **kwargs)

    monkeypatch.setattr(httpx, "Client", spy_client)
    c_default = MinerUClient(MinerUConfig(bypass_proxy=False))._get_client()
    c_default.close()
    c_direct = MinerUClient(MinerUConfig(bypass_proxy=True))._get_client()
    c_direct.close()
    assert captured == [True, False]


def test_mineru_taxonomic_hierarchy_normalization() -> None:
    from occsift.parsers.document import detect_species_heading, ensure_document_blocks, heading_level
    from occsift.parsers.mineru import _clean_mineru_text
    from occsift.schemas import DocumentBlock, PageContent, ParsedDocument

    # 1. Centered text-only LaTeX array heading unwrap + markdown unescape
    latex_heading = r"$$\begin{array}{c} \text {Ctenorillo ferrarai Campos - Filho, Araujo \& Taiti , 2014} \\ \end{array}$$"
    cleaned = _clean_mineru_text(latex_heading)
    assert cleaned == "Ctenorillo ferrarai Campos-Filho, Araujo & Taiti, 2014"
    assert detect_species_heading(cleaned) == "Ctenorillo ferrarai"
    assert _clean_mineru_text(r"SB\_0049; alt. \~ 1100 m") == "SB_0049; alt. ~ 1100 m"
    # Real math formula remains intact
    assert _clean_mineru_text(r"$$y = \frac{a}{b}$$") == r"$$y = \frac{a}{b}$$"

    # 2. Embedded ZooBank LSID and MycoBank registry tags on species headings
    lsid_line = "Circoniscus mendesi López-Orozco, Campos-Filho & Bichuette sp. nov. urn:lsid:zoobank.org:act:5AEA1F23 Figs 1–4, 8A–B"
    assert detect_species_heading(lsid_line) == "Circoniscus mendesi"
    mb_line = "Papiliomyces catenoglobosus X. Zou, Q.C. Luo & G.X. Fei, sp. nov. MycoBank No: 864736 Fig. 4"
    assert detect_species_heading(mb_line) == "Papiliomyces catenoglobosus"
    assert _clean_mineru_text(r"\- two males (MZMU 2265)") == "- two males (MZMU 2265)"

    # 3. Specimen altitude line must NOT be treated as a numbered heading
    assert heading_level("120 m a.s.l.). ASIZB 242091–242097, • 7 specimens, 72.8–93.7 mm SL") is None

    # 4. Mixed-level species headings replace each other at sibling rank without popping enclosing ## Taxonomy
    doc = ParsedDocument(
        doc_id="mixed_sp",
        source_path="mixed.pdf",
        title="Three new species",
        pages=[PageContent(page_number=1, text="dummy")],
        blocks=[
            DocumentBlock(block_id="b1", page_start=1, page_end=1, block_type="heading", text="# Three new species"),
            DocumentBlock(block_id="b1b", page_start=1, page_end=1, block_type="heading", text="## Taxonomy"),
            DocumentBlock(block_id="b2", page_start=1, page_end=1, block_type="heading", text="## Rhytidophyllum petionii Simon Joly, sp. nov."),
            DocumentBlock(block_id="b3", page_start=1, page_end=1, block_type="heading", text="# Rhytidophyllum rubrum Simon Joly, sp. nov."),
            DocumentBlock(block_id="b4", page_start=1, page_end=1, block_type="heading", text="## Material examined"),
            DocumentBlock(block_id="b5", page_start=1, page_end=1, block_type="text", text="HAITI, 18°16'N, 73°22'W."),
        ],
    )
    ensure_document_blocks(doc)
    assert doc.blocks[-1].context_block_ids == ["b1", "b1b", "b3", "b4"]


def test_mineru_skips_running_headers_and_footers(tmp_path: Path) -> None:
    cl = [
        {"type": "header", "page_idx": 0, "text": "Author et al.: Running title with Synonymus oldname"},
        {"type": "text", "page_idx": 0, "text": "Specimen A at 23.5°N, 92.7°E."},
        {"type": "footer", "page_idx": 0, "text": "ZooKeys 1297: 1-20 (2026)"},
        {"type": "page_number", "page_idx": 0, "text": "1"},
        {"type": "text", "page_idx": 1, "text": "Specimen B at 23.6°N, 92.8°E."},
    ]
    cl_path = tmp_path / "demo_content_list.json"
    cl_path.write_text(json.dumps(cl), encoding="utf-8")
    client = MinerUClient(MinerUConfig(enabled=True))
    doc = client._build_document_from_artifacts(tmp_path / "demo.pdf", "demo", cl_path, None)
    assert [b.text for b in doc.blocks] == [
        "Specimen A at 23.5°N, 92.7°E.",
        "Specimen B at 23.6°N, 92.8°E.",
    ]


def test_mineru_unwraps_inline_latex_degree_coordinates() -> None:
    from occsift.geo.coords import parse_coordinate_pair
    from occsift.parsers.mineru import _clean_mineru_text, _html_table_to_text

    # Inline Chinese/English MinerU LaTeX DMS and decimal degree coordinates
    dms_raw = r"Nei Mongol | $40^{\circ}41'$ N, $109^{\circ}40'$ E | C_AA473840.1"
    dms_clean = _clean_mineru_text(dms_raw)
    assert "40°41' N, 109°40' E" in dms_clean
    parsed = parse_coordinate_pair(dms_clean)
    assert parsed is not None
    assert round(parsed.latitude, 3) == 40.683
    assert round(parsed.longitude, 3) == 109.667

    dd_raw = r"采集点 $(108.44^{\circ}\mathrm{E})$, $(30.64^{\circ}\mathrm{N})$"
    dd_clean = _clean_mineru_text(dd_raw)
    assert "(108.44°E)" in dd_clean and "(30.64°N)" in dd_clean

    # Table HTML cells also normalize inline LaTeX degrees
    tbl_html = r"<table><tr><td>Site A</td><td>$40^{\circ}44^{\prime}12^{\prime\prime}\mathrm{N}$, $109^{\circ}46^{\prime}30^{\prime\prime}\mathrm{E}$</td></tr></table>"
    tbl_text = _html_table_to_text(tbl_html)
    assert '40°44\'12"N, 109°46\'30"E' in tbl_text

    # Real equations with \frac remain untouched
    eq = r"$\theta = \frac{180^{\circ}}{n}$"
    assert _clean_mineru_text(eq) == eq


def test_mineru_expands_html_rowspan_and_colspan_for_table_alignment() -> None:
    from occsift.parsers.mineru import _html_table_to_rows, _html_table_to_text

    table_html = (
        "<table>"
        "<tr><td>区域Region</td><td>种群Population</td><td>经度Longitude</td><td>纬度Latitude</td><td>个体数N</td></tr>"
        "<tr><td rowspan='3'>北部 NEA</td><td>仙人洞 XRD</td><td>122.95</td><td>39.99</td><td>18</td></tr>"
        "<tr><td>昆嵛山 KYS</td><td>121.44</td><td>37.16</td><td>10</td></tr>"
        "<tr><td>云台山 YTS</td><td>119.27</td><td>34.43</td><td>6</td></tr>"
        "</table>"
    )
    rows = _html_table_to_rows(table_html, "t1")
    assert len(rows) == 4
    # Row 2 & Row 3 retain the spanned Region in col 0 so Lon (col 2) & Lat (col 3) never shift left
    assert [c.text for c in rows[2].cells] == ["北部 NEA", "昆嵛山 KYS", "121.44", "37.16", "10"]
    assert [c.text for c in rows[3].cells] == ["北部 NEA", "云台山 YTS", "119.27", "34.43", "6"]
    rendered = _html_table_to_text(table_html)
    assert "北部 NEA | 昆嵛山 KYS | 121.44 | 37.16 | 10" in rendered




