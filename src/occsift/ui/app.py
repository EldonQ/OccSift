"""Optional Streamlit Human-in-the-Loop (HITL) workbench for OccSift."""

from __future__ import annotations

import base64
import hashlib
import json
import tempfile
import time
from datetime import datetime
from pathlib import Path

import pandas as pd
import streamlit as st

from occsift import __version__
from occsift.agents.point_agent import run_point_agent
from occsift.config import LLMConfig, MinerUConfig, OccSiftConfig, PROVIDER_PRESETS
from occsift.evaluation.metrics import evaluate_extractions, format_evaluation_markdown
from occsift.llm.clients import create_llm_client
from occsift.parsers.document import parse_document, parse_raw_text
from occsift.parsers.mineru import MinerUClient
from occsift.parsers.tabular import TABULAR_SUFFIXES, extract_tabular_file
from occsift.postprocess.export import (
    DWC_COLUMNS,
    record_to_dwc_row,
    records_to_geojson_dict,
)
from occsift.postprocess.taxonomy import GBIFTaxonomyResolver
from occsift.schemas import OccurrenceRecord
from occsift.ui.workspace import edited_records, load_batch, review_frame, review_ledgers, spatial_outputs

SCANNED_CHARS_PER_PAGE_THRESHOLD = 80

ASSETS = Path(__file__).parent


def tr(en: str, zh: str) -> str:
    return zh if st.session_state.get("language") == "中文" else en


def _init_state() -> None:
    defaults: dict[str, object] = {
        "records": [],
        "batch": 0,
        "agent_reports": [],
        "ledger_rows": [],
        "run_logs": [],
        "file_summaries": [],
    }
    for key, value in defaults.items():
        if key not in st.session_state:
            st.session_state[key] = value


def load_point_ledger(payload: dict) -> list[dict]:
    """Flatten a PointAgent points.json payload into curator review rows."""
    doc_id = str(payload.get("doc_id") or "point_agent_doc")
    source_file = str((payload.get("settings") or {}).get("source") or doc_id)
    rows: list[dict] = []
    for pt in payload.get("points", []):
        if not isinstance(pt, dict):
            continue
        rej = pt.get("rejected_candidate") if isinstance(pt.get("rejected_candidate"), dict) else {}
        rej_sp = rej.get("species") or []
        rej_sp_str = "; ".join(str(x) for x in rej_sp) if isinstance(rej_sp, list) else str(rej_sp)
        rows.append(
            {
                "approve": False,
                "point_id": pt.get("id"),
                "status": str(pt.get("status") or ""),
                "reason": str(pt.get("reason") or ""),
                "raw": str(pt.get("raw") or ""),
                "lat": pt.get("lat"),
                "lon": pt.get("lon"),
                "curated_scientific_name": rej_sp[0] if (isinstance(rej_sp, list) and rej_sp) else "",
                "curated_locality": str(rej.get("locality") or ""),
                "rejected_species": rej_sp_str,
                "rejected_locality": str(rej.get("locality") or ""),
                "rejected_detail": str(rej.get("detail") or ""),
                "quote": str(pt.get("quote") or ""),
                "block": str(pt.get("block") or ""),
                "page": pt.get("page"),
                "doc_id": doc_id,
                "source_file": source_file,
            }
        )
    return rows


def build_approved_review_records(
    doc_id: str,
    source_file: str,
    edited_rows: list[dict],
) -> list[OccurrenceRecord]:
    """Convert human-approved review queue rows into verified OccurrenceRecords."""
    records: list[OccurrenceRecord] = []
    for row in edited_rows:
        if not row.get("approve") or row.get("status") == "linked":
            continue
        sci = row.get("curated_scientific_name")
        sci = str(sci).strip() if pd.notna(sci) else ""
        if not sci:
            continue
        lat = row.get("lat")
        lon = row.get("lon")
        lat_val = float(lat) if lat is not None and pd.notna(lat) else None
        lon_val = float(lon) if lon is not None and pd.notna(lon) else None
        if lat_val is None or lon_val is None or not (-90 <= lat_val <= 90 and -180 <= lon_val <= 180):
            continue
        loc = row.get("curated_locality")
        loc = (str(loc).strip() or None) if pd.notna(loc) else None
        pid = row.get("point_id")
        page = row.get("page")
        page_int = max(1, int(page)) if page is not None and pd.notna(page) else 1
        row_doc_id = str(row.get("doc_id") or doc_id)
        row_source = str(row.get("source_file") or source_file)
        records.append(
            OccurrenceRecord(
                record_id=f"{row_doc_id}_hitl_p{pid}",
                doc_id=row_doc_id,
                source_file=row_source,
                block_id=str(row.get("block") or "") or None,
                page_start=page_int,
                page_end=page_int,
                scientific_name=sci,
                verbatim_locality=loc,
                verbatim_coordinates=str(row.get("raw") or "") or None,
                decimal_latitude=lat_val,
                decimal_longitude=lon_val,
                geodetic_datum="",
                coordinate_source="explicit_parsed",
                verbatim_quote=str(row.get("quote") or "") or None,
                occurrence_role_basis="Human curator approved from PointAgent review queue.",
                grounding_score=1.0 if row.get("quote") else 0.0,
                qc_status="pass",
                qc_flags=["human_curated_from_review"],
                approved=True,
            )
        )
    return records



def _build_sidebar_config() -> tuple[OccSiftConfig, int]:
    with st.sidebar:
        st.markdown(
            '<div class="wordmark"><span class="logo">✣</span> OccSift'
            f'<small>v{__version__}</small></div>', unsafe_allow_html=True,
        )
        locale = getattr(st.context, "locale", "") or ""
        st.segmented_control("Language", ["中文", "English"], key="language", selection_mode="single",
                             default="中文" if locale.lower().startswith("zh") else "English",
                             required=True, label_visibility="collapsed", width="stretch")
        st.markdown("#### " + tr("Extraction model", "提取模型"))
        providers = [k for k, v in PROVIDER_PRESETS.items() if v.protocol != "mock"]
        provider = st.selectbox(tr("Provider Preset", "模型服务"), providers, key="cfg_provider")
        preset = PROVIDER_PRESETS[provider]
        if st.session_state.get("_prev_provider") != provider:
            st.session_state.update(
                cfg_model=LLMConfig(provider=provider).resolve_model(),
                cfg_base_url=preset.base_url or "",
                cfg_reasoning_effort="low" if provider == "air-outer" else "",
                _prev_provider=provider,
            )
        model = st.text_input(tr("Model", "模型名称"), key="cfg_model")
        cfg = OccSiftConfig()
        cfg.llm.provider = provider
        cfg.llm.model = model.strip() or None
        env_key = cfg.llm.resolve_api_key()
        needs_key = preset.requires_api_key and not env_key
        with st.expander(tr("Connection", "连接设置"), expanded=needs_key):
            url = st.text_input(tr("Base URL", "服务地址"), key="cfg_base_url",
                                disabled=provider not in {"custom", "ollama", "vllm", "lmstudio"})
            cfg.llm.base_url = url.strip() or None
            token = st.text_input("API Key", type="password", key=f"api_{provider}")
            cfg.llm.api_key = token.strip() or None
            if preset.env_key and not token:
                st.caption(tr("Key loaded from environment", "已从环境读取密钥") if env_key else preset.env_key)
            if st.button(tr("Test connection", "测试连接"), width="stretch"):
                try:
                    ok, msg = create_llm_client(cfg.llm).test_connection()
                    (st.success if ok else st.error)(msg)
                except Exception as exc:
                    st.error(str(exc))
        with st.expander(tr("Agent parameters", "Agent 参数")):
            max_calls = st.number_input(tr("Calls per document", "每篇调用上限"), 1, 50, 8)
            cfg.llm.temperature = st.slider(tr("Temperature", "温度"), 0.0, 1.0, 0.0, 0.05)
            cfg.llm.reasoning_effort = st.selectbox(
                tr("Reasoning Effort", "推理强度"), ["", "low", "medium", "high", "xhigh", "max"],
                key="cfg_reasoning_effort", format_func=lambda x: x or tr("Default", "默认"),
            ) or None

        st.divider()
        st.markdown("#### " + tr("Processing", "解析与校验"))
        cfg.mineru.enabled = st.checkbox(tr("MinerU cloud OCR", "MinerU 云端 OCR"), key="mineru",
                                        help=tr("Uploads PDFs to MinerU on cache misses.", "缓存未命中时，会将 PDF 上传至 MinerU。"))
        if cfg.mineru.enabled:
            cfg.mineru.bypass_proxy = st.checkbox(tr("Bypass proxy for MinerU", "MinerU 直连"))
            cfg.mineru.model_version = st.selectbox(tr("OCR model", "OCR 模型"), ["vlm", "pipeline"])
            cfg.mineru.api_token = st.text_input("MinerU Token", type="password").strip() or None
            if not cfg.mineru.api_token and MinerUConfig().resolve_api_token():
                st.caption(tr("Key loaded from environment", "已从环境读取密钥"))
            if st.button(tr("Test MinerU", "测试 MinerU"), width="stretch"):
                ok, msg = MinerUClient(cfg.mineru).test_connection()
                (st.success if ok else st.error)(msg)
        cfg.taxonomy.enabled = st.checkbox(tr("Match names via GBIF", "GBIF 学名匹配"),
                                          help=tr("Send names to GBIF for matching.", "向 GBIF 发送学名以查询分类信息。"))
        st.caption(tr("PDFs use local text extraction by default. Enable OCR for scans.",
                      "默认在本机解析 PDF。扫描件可选用云端 OCR。"))
    return cfg, int(max_calls)


def _set_batch(records, reports, summaries=None, logs=None):
    rows = [p for report in review_ledgers(records, reports) for p in load_point_ledger(report)]
    st.session_state.update(
        records=records, agent_reports=reports, ledger_rows=rows,
        file_summaries=summaries or [], run_logs=logs or [],
        batch=st.session_state.get("batch", 0) + 1,
    )
    st.session_state.pop("atlas", None)


def _format_event(event: dict[str, object]) -> str:
    stage = str(event.get("stage") or "event")
    if stage == "scan":
        samples = ", ".join(str(x) for x in (event.get("sample_coords") or []))
        extra = f" | sample: {samples}" if samples else ""
        return f"Scan complete: {event.get('mentions', 0)} printed coordinate pair(s){extra}"
    if stage == "llm_start":
        return (
            f"LLM call {event.get('call')}/{event.get('max_calls')} started "
            f"(batch={event.get('batch_size')}, points={event.get('point_ids')})"
        )
    if stage == "llm_done":
        return (
            f"LLM call {event.get('call')} finished in {event.get('elapsed_s')}s "
            f"(tokens={event.get('tokens', 0)})"
        )
    if stage == "llm_repair":
        return f"JSON repair retry (call {event.get('call')}) after {event.get('error')}"
    if stage == "batch_split":
        return f"Splitting batch into smaller calls (points={event.get('points')})"
    if stage == "parse_error":
        return f"ERROR parse failure on call {event.get('call')} ({event.get('error')}, points={event.get('points')})"
    if stage == "tool_read":
        return f"Read tool executed: point {event.get('point_id')} -> {event.get('action')}"
    if stage == "mineru_cache_hit":
        return f"MinerU cache hit for {event.get('file')}"
    if stage == "mineru_upload":
        return f"MinerU uploading {event.get('file')} (model={event.get('model_version')})..."
    if stage == "mineru_poll":
        return (
            f"MinerU parsing {event.get('file')}: state={event.get('state')} "
            f"(poll #{event.get('attempt')}, batch={event.get('batch_id')})"
        )
    if stage == "mineru_download":
        return f"MinerU downloading OCR result archive for {event.get('file')}..."
    if stage == "error":
        return f"ERROR (call {event.get('call')}): {event.get('error')}"
    if stage == "complete":
        if "calls" in event:
            err = f", error={event.get('error')}" if event.get("error") else ""
            return (
                f"Done: records={event.get('records')} | linked={event.get('linked')} "
                f"| excluded={event.get('excluded')} | review={event.get('review')} "
                f"| calls={event.get('calls')} | tokens={event.get('tokens')}{err}"
            )
        return f"Done: records={event.get('records')}"
    return f"{stage}: {event}"


def _run_extraction_ui(
    cfg: OccSiftConfig,
    max_calls: int,
    uploaded_files: list,
    pasted_text: str,
    local_only: bool = False,
) -> None:
    engine_label = "Local scan" if local_only else "PointAgent"
    logs: list[str] = []
    summaries: list[dict[str, object]] = []
    extracted: list[OccurrenceRecord] = []
    agent_reports: list[dict] = []
    stream_buf: list[str] = []
    stream_state = {"last_flush": 0.0, "tokens": 0}
    has_errors = False

    total_items = len(uploaded_files or []) + (1 if pasted_text.strip() else 0)
    status_ui = st.status(tr("Processing inputs…", "正在处理输入资料…"), expanded=True)
    with status_ui:
        progress_bar = st.progress(0.0, text="Initializing...")
        st.markdown(tr("**Run log**", "**运行日志**"))
        log_box = st.empty()
        if not local_only and (pasted_text.strip() or any(Path(f.name).suffix.lower() not in TABULAR_SUFFIXES for f in uploaded_files)):
            st.markdown(tr("**Model output**", "**模型输出**"))
        stream_box = st.empty()

        def log(msg: str) -> None:
            ts = datetime.now().strftime("%H:%M:%S")
            logs.append(f"[{ts}] {msg}")
            tail = "\n".join(logs[-120:])
            log_box.code(tail, language="text")

        def reset_stream() -> None:
            stream_buf.clear()
            stream_state["tokens"] = 0
            stream_state["last_flush"] = 0.0
            stream_box.empty()

        def handle_token(piece: str) -> None:
            stream_buf.append(piece)
            stream_state["tokens"] += 1
            now = time.monotonic()
            if stream_state["tokens"] % 8 == 0 or (now - stream_state["last_flush"]) >= 0.15:
                stream_state["last_flush"] = now
                stream_box.code("".join(stream_buf)[-2500:], language="json")

        def flush_stream() -> None:
            if stream_buf:
                stream_box.code("".join(stream_buf)[-2500:], language="json")

        def handle_event(event: dict[str, object]) -> None:
            if event.get("stage") in ("llm_start", "llm_repair"):
                reset_stream()
                stream_box.caption(f"Waiting for response from {cfg.llm.resolve_model()}...")
            elif event.get("stage") == "llm_done":
                flush_stream()
            log(_format_event(event))

        def _is_mineru_tls_error(exc: Exception) -> bool:
            msg = f"{type(exc).__name__}: {exc}".lower()
            return "connecterror" in msg or "ssl" in msg or "eof occurred" in msg

        resolver = GBIFTaxonomyResolver(cfg.taxonomy) if cfg.taxonomy.enabled and not local_only else None
        item_idx = 0

        def _process_literature_doc(
            display_name: str,
            doc,
            used_ocr: bool,
            file_path: Path | None = None,
        ) -> dict[str, object]:
            nonlocal has_errors
            pages = len(doc.pages)
            total_chars = sum(len(p.text.strip()) for p in doc.pages)
            chars_per_page = total_chars / max(1, pages)
            n_tables = sum(1 for b in doc.blocks if b.block_type == "table")
            log(f"Parsed {pages} page(s), {total_chars:,} chars ({chars_per_page:.0f} chars/page), {n_tables} table(s)")

            if (
                file_path is not None
                and file_path.suffix.lower() == ".pdf"
                and not used_ocr
                and chars_per_page < SCANNED_CHARS_PER_PAGE_THRESHOLD
            ):
                log(
                    f"WARNING: Low extractable text ({chars_per_page:.0f} chars/page). "
                    "Enable 'Use MinerU PDF Parser' (with MINERU_API_KEY in .env) to parse scanned PDFs."
                )

            row: dict[str, object] = {
                "file": display_name,
                "pages": pages,
                "chars": total_chars,
                "chars_per_page": round(chars_per_page, 1),
                "ocr_used": used_ocr,
                "coords_found": 0,
                "engine_used": engine_label,
                "records": 0,
                "review": 0,
                "tokens": 0,
                "status": "ok",
                "error": "",
            }

            if total_chars == 0:
                row["status"] = "no_text"
                row["error"] = "No extractable text (likely scanned PDF; OCR required)"
                log(f"SKIP {display_name}: {row['error']}")
                return row

            pa_cfg = cfg.model_copy(deep=True)
            pa_cfg.llm.max_tokens = min(pa_cfg.llm.max_tokens, 2048)
            pa_cfg.llm.max_retries = max(pa_cfg.llm.max_retries, 1)
            pa_client = None if local_only else create_llm_client(pa_cfg.llm, on_token=handle_token)
            recs, rep = run_point_agent(
                doc,
                pa_client,
                max_calls=max_calls,
                allow_read=True,
                max_reads=2,
                taxonomy_resolver=resolver,
                on_event=handle_event,
            )
            rep.setdefault("settings", {})["source"] = display_name
            for rec in recs:
                rec.source_file = display_name
            agent_reports.append(rep)
            n_pts = len(rep.get("points", []))
            n_rev = sum(1 for p in rep.get("points", []) if p.get("status") == "review")
            row["coords_found"] = n_pts
            row["review"] = n_rev
            row["tokens"] = int(rep.get("total_tokens", 0) or 0)
            if rep.get("error"):
                has_errors = True
                row["status"] = "error"
                row["error"] = str(rep["error"])
            elif rep.get("batch_errors"):
                has_errors = True
                row["status"] = "partial"
                row["error"] = f"{len(rep['batch_errors'])} batch parse error(s)"
            elif n_pts == 0:
                row["status"] = "no_coords"
                row["error"] = "0 printed coordinate pairs found (PointAgent requires printed coordinates; 0 LLM tokens spent)"

            extracted.extend(recs)
            row["records"] = len(recs)
            return row

        with tempfile.TemporaryDirectory() as tmpdir:
            for uf in uploaded_files or []:
                item_idx += 1
                size_kb = len(uf.getvalue()) / 1024.0
                progress_bar.progress(
                    (item_idx - 1) / max(1, total_items),
                    text=f"[{item_idx}/{total_items}] Processing {uf.name}...",
                )
                log(f"=== [{item_idx}/{total_items}] {uf.name} ({size_kb:.1f} KB) ===")
                folder = Path(tmpdir) / str(item_idx)
                folder.mkdir()
                tmp_path = folder / ("input" + Path(uf.name).suffix.lower())
                try:
                    tmp_path.write_bytes(uf.getvalue())
                    if tmp_path.suffix.lower() in TABULAR_SUFFIXES:
                        recs = extract_tabular_file(tmp_path, config=cfg)
                        for rec in recs:
                            rec.source_file = uf.name
                        n_geo = sum(
                            1 for r in recs if r.decimal_latitude is not None and r.decimal_longitude is not None
                        )
                        if resolver is not None and recs:
                            resolver.enrich_records(recs)
                        extracted.extend(recs)
                        log(f"Table: {len(recs)} record(s), {n_geo} georeferenced")
                        summaries.append(
                            {
                                "file": uf.name,
                                "pages": 1,
                                "chars": 0,
                                "chars_per_page": 0.0,
                                "ocr_used": False,
                                "coords_found": n_geo,
                                "engine_used": "Tabular",
                                "records": len(recs),
                                "review": 0,
                                "tokens": 0,
                                "status": "ok",
                                "error": "",
                            }
                        )
                    else:
                        use_mineru_direct = not local_only and cfg.mineru.enabled and tmp_path.suffix.lower() == ".pdf"
                        if use_mineru_direct:
                            log(
                                f"Parsing PDF via MinerU cloud OCR (model={cfg.mineru.model_version}, lang={cfg.mineru.language})..."
                            )
                        try:
                            doc = parse_document(
                                tmp_path,
                                mineru_config=cfg.mineru if use_mineru_direct else None,
                                on_event=handle_event,
                            )
                        except Exception as parse_exc:
                            if use_mineru_direct and _is_mineru_tls_error(parse_exc):
                                log(
                                    "HINT: MinerU CDN (cdn-mineru.openxlab.org.cn) TLS handshake failed through the current proxy. "
                                    "Try enabling 'MinerU Direct Connection (Bypass System Proxy)' in the sidebar."
                                )
                            raise
                        summaries.append(
                            _process_literature_doc(uf.name, doc, used_ocr=use_mineru_direct, file_path=tmp_path)
                        )
                except Exception as exc:
                    has_errors = True
                    log(f"ERROR processing {uf.name}: {type(exc).__name__}: {exc}")
                    summaries.append(
                        {
                            "file": uf.name,
                            "pages": 0,
                            "chars": 0,
                            "chars_per_page": 0.0,
                            "ocr_used": False,
                            "coords_found": 0,
                            "engine_used": engine_label,
                            "records": 0,
                            "review": 0,
                            "tokens": 0,
                            "status": "error",
                            "error": f"{type(exc).__name__}: {exc}",
                        }
                    )
                progress_bar.progress(
                    item_idx / max(1, total_items),
                    text=f"[{item_idx}/{total_items}] Finished {uf.name}",
                )

            if pasted_text.strip():
                item_idx += 1
                progress_bar.progress(
                    (item_idx - 1) / max(1, total_items),
                    text=f"[{item_idx}/{total_items}] Processing pasted text...",
                )
                log(f"=== [{item_idx}/{total_items}] Pasted text ({len(pasted_text)} chars) ===")
                try:
                    doc = parse_raw_text(pasted_text)
                    summaries.append(_process_literature_doc("pasted_text", doc, used_ocr=False, file_path=None))
                except Exception as exc:
                    has_errors = True
                    log(f"ERROR processing pasted text: {type(exc).__name__}: {exc}")
                    summaries.append(
                        {
                            "file": "pasted_text",
                            "pages": 1,
                            "chars": len(pasted_text),
                            "chars_per_page": float(len(pasted_text)),
                            "ocr_used": False,
                            "coords_found": 0,
                            "engine_used": engine_label,
                            "records": 0,
                            "review": 0,
                            "tokens": 0,
                            "status": "error",
                            "error": f"{type(exc).__name__}: {exc}",
                        }
                    )
                progress_bar.progress(1.0, text="Completed.")

        final_state = "error" if (has_errors and not extracted) else "complete"
        final_label = tr("Inspect errors", "有错误，请查看日志") if has_errors else tr("Run finished", "处理完成")
        status_ui.update(label=final_label, state=final_state, expanded=has_errors)

    if summaries and all(s["status"] == "error" for s in summaries) and not extracted and not agent_reports:
        st.error(tr("No input succeeded. Existing results were preserved.", "本批次处理失败，已保留原有结果。"))
        return
    _set_batch(extracted, agent_reports, summaries, logs)


def _banner():
    st.html(ASSETS / "workbench.css")
    land = base64.b64encode((ASSETS / "land.svg").read_bytes()).decode("ascii")
    title = tr("Species occurrence workbench", "物种分布数据工作台")
    subtitle = tr("Extract coordinates, review the source and map species records.",
                  "从文献与调查表提取分布点位，回查原文，在地图上核对记录。")
    st.markdown(f"""
<div class="masthead">
<div class="hero-text"><div class="kicker">OCCSIFT &nbsp; / &nbsp; FIELD ATLAS</div>
<h1>{title}</h1><p>{subtitle}</p></div>
<div class="atlas-art" aria-hidden="true">
<img alt="" src="data:image/svg+xml;base64,{land}">
<span class="pin pin1"></span><span class="pin pin2"></span><span class="pin pin3"></span>
</div></div>""", unsafe_allow_html=True)


def _extract(cfg, max_calls):
    with st.container(border=True, key="sources"):
        left, right = st.columns([1.05, 1], gap="medium")
        with left:
            st.markdown("#### " + tr("Upload sources", "上传资料"))
            uploads = st.file_uploader(
                tr("Papers and tables", "文献与调查表"), label_visibility="collapsed",
                type=["pdf", "docx", "txt", "md", "xml", "jats", "xlsx", "xls", "csv"],
                accept_multiple_files=True, key="source_files",
            )
        with right:
            st.markdown("#### " + tr("Paste text", "粘贴原文"))
            pasted = st.text_area(
                tr("Literature text", "文献文本"), key="pasted", label_visibility="collapsed", height=172,
                placeholder=tr("Paste a passage with species names, localities and coordinates…",
                               "粘贴包含物种名称、采样地和经纬度的文献片段…"),
            )
        st.caption(tr("You can combine files and text. Tables with recognized columns are read locally.",
                      "可同时提交文件和文本。调查表按已识别的列名在本地解析。"))
        with st.container(horizontal=True, vertical_alignment="center"):
            run = st.button(tr("Run Extraction", "开始提取"), type="primary", icon=":material/play_arrow:")
            scan = st.button(tr("Scan locally", "本地扫描"), icon=":material/document_search:",
                             help=tr("Find printed coordinates without LLM, OCR or GBIF calls. Tables still produce records.",
                                     "离线定位文献中的坐标，不调用模型、云端 OCR 或 GBIF。调查表仍可直接生成记录。"))
        if not run and not scan:
            st.caption(tr("Extraction sends excerpts to the selected model. A new run replaces this session’s results.",
                          "提取时会将文献片段发给所选模型。新批次会替换当前结果，请先导出需要保留的数据。"))
    if run or scan:
        if not uploads and not pasted.strip():
            st.warning(tr("Choose files or paste some text.", "请上传文件或粘贴文献文本。"))
        else:
            _run_extraction_ui(cfg, max_calls, uploads, pasted, local_only=scan)

    summaries = st.session_state.file_summaries
    if summaries:
        reports = st.session_state.agent_reports
        points = st.session_state.ledger_rows
        pending = sum(r["status"] == "pending" for r in points)
        cols = st.columns(4)
        for col, title, number in zip(cols, [
            tr("Inputs", "输入文档"), tr("Records", "已提取记录"), tr("Candidates", "坐标候选"), "Tokens",
        ], [len(summaries), len(st.session_state.records), len(points), sum(r.get("total_tokens", 0) for r in reports)]):
            col.metric(title, number)
        if pending:
            st.info(tr(f"{pending} coordinate mentions found. Open Review to inspect them or run extraction to link taxa.",
                       f"扫描到 {pending} 个坐标候选。可在点位复核中查看，或运行提取以关联物种。"))
        elif st.session_state.records:
            st.success(tr("Ready for review and mapping.", "提取完成，可进入点位复核与空间核查。"))
        elif any(r["status"] == "review" for r in points):
            st.info(tr("Review the unresolved candidates before exporting.", "有待复核的坐标，请进入点位复核。"))
        for item in summaries:
            if item.get("error"):
                st.warning(f"{item['file']} · {item['error']}")
            elif not item["records"] and item.get("engine_used") == "Tabular":
                st.warning(tr("No rows extracted. Check the species column in ", "未提取到记录，请检查物种列名 · ") + item["file"])
        with st.expander(tr("Diagnostics by file", "逐文件诊断")):
            st.dataframe(pd.DataFrame(summaries), width="stretch", hide_index=True)
            st.code("\n".join(st.session_state.run_logs), language="text")


def _import():
    with st.expander(tr("Open saved results", "导入历史结果"), expanded=not st.session_state.file_summaries and not st.session_state.batch):
        files = st.file_uploader(
            tr("Choose records and their ledgers together. Import replaces this batch.",
               "可同时选择记录和对应的复核文件。导入会替换本批次。"),
            type=["json"], accept_multiple_files=True, key="history",
        )
        st.caption("occurrences.json  ·  points.json  ·  points_ledger.json  ·  scan.json")
        if st.button(tr("Import batch", "导入批次"), disabled=not files):
            try:
                _set_batch(*load_batch(files))
            except (ValueError, TypeError, KeyError, AttributeError) as exc:
                st.error(tr("Could not import this batch. ", "批次导入失败。") + str(exc)[:350])
            else:
                st.rerun()


def _record_editor(records, batch):
    st.markdown("#### " + tr("Occurrence records", "分布记录"))
    st.caption(tr("Tick only records you have verified. QC describes the initial screening. Source quotes are read-only.",
                  "人工核实后再勾选确认。质检列保留初筛信息，原文摘录只读。"))
    columns = {
        "approved": tr("Approved", "已确认"),
        "scientific_name": st.column_config.TextColumn(tr("Scientific name", "学名"), required=True),
        "vernacular_name": tr("Common name", "俗名"),
        "decimal_latitude": st.column_config.NumberColumn(tr("Latitude", "纬度"), min_value=-90., max_value=90., format="%.6f"),
        "decimal_longitude": st.column_config.NumberColumn(tr("Longitude", "经度"), min_value=-180., max_value=180., format="%.6f"),
        "verbatim_locality": tr("Locality", "地点"),
        "verbatim_quote": tr("Source text", "原文证据"),
        "qc_status": tr("Initial QC", "初筛"),
        "qc_flags": tr("Flags", "标记"),
    }
    frame = st.data_editor(
        review_frame(records), key=f"editor_{batch}", column_config=columns, width="stretch",
        hide_index=True, disabled=["record_id", "verbatim_quote", "qc_status", "qc_flags"],
    )
    try:
        result = edited_records(records, frame)
    except ValueError as exc:
        st.error(tr("Check the edited value before continuing. ", "请先检查编辑内容。") + str(exc))
        st.stop()
    with st.expander(tr("Inspect source evidence", "查看记录证据")):
        index = st.selectbox(tr("Record", "选择记录"), range(len(result)),
                             format_func=lambda i: f"{i+1} · {result[i].scientific_name} · {result[i].verbatim_locality or '—'}",
                             key=f"evidence_{batch}")
        r = result[index]
        st.text(f"{r.source_file}  ·  p. {r.page_start}  ·  {r.verbatim_coordinates or '—'}")
        st.text(r.verbatim_quote or "—")
        if r.evidence_spans:
            st.dataframe([s.model_dump() for s in r.evidence_spans], hide_index=True, width="stretch")
        st.json(r.model_dump(mode="json"), expanded=False)
    return result


def _queue(records, batch):
    ledger = st.session_state.ledger_rows
    if not ledger:
        return
    st.markdown("#### " + tr("Coordinate ledger", "坐标复核队列"))
    options = list(dict.fromkeys(r["status"] for r in ledger))
    active = [k for k in ("review", "pending") if k in options] or options
    selected = st.multiselect(tr("Status", "候选状态"), options, default=active, key=f"statuses_{batch}")
    rows = [r for r in ledger if not selected or r["status"] in selected]
    if not rows:
        return
    names = ["approve", "curated_scientific_name", "curated_locality", "status", "reason", "raw",
             "source_file", "page", "point_id", "quote", "rejected_detail", "block"]
    linked = [r for r in rows if r["status"] == "linked"]
    if linked:
        with st.expander(tr(f"Linked coordinates ({len(linked)})", f"已关联坐标（{len(linked)}）"), expanded=len(linked) == len(rows)):
            st.dataframe(pd.DataFrame(linked)[names[3:]], width="stretch", hide_index=True)
    rows = [r for r in rows if r["status"] != "linked"]
    if not rows:
        return
    st.caption(tr("Supply a name, tick a candidate and add it before changing the filter.",
                  "填写学名并勾选候选，请在切换筛选条件前合并已确认的候选。"))
    frame = st.data_editor(
        pd.DataFrame(rows)[names], width="stretch", hide_index=True,
        key=f"ledger_{batch}_{'_'.join(selected)}", disabled=names[3:],
        column_config={"approve": tr("Approve", "确认"), "curated_scientific_name": tr("Scientific name", "学名"),
                       "curated_locality": tr("Locality", "地点"), "quote": tr("Source text", "原文")},
    )
    if st.button(tr("Add approved candidates", "合并已确认候选"), icon=":material/done_all:"):
        combined = [row | edits for row, edits in zip(rows, frame.to_dict("records"), strict=True)]
        additions = build_approved_review_records("doc", "ledger", combined)
        ids = {r.record_id for r in records}
        new = [r for r in additions if r.record_id not in ids]
        if new:
            _set_batch(records + new, st.session_state.agent_reports, st.session_state.file_summaries, st.session_state.run_logs)
            st.session_state["added_count"] = len(new)
            st.rerun()
        else:
            st.warning(tr("Select a new candidate with a name and valid coordinates.", "请勾选坐标有效的候选并填写学名。"))


def _review():
    _import()
    records = st.session_state.records
    ledger = st.session_state.ledger_rows
    if not records and not ledger:
        st.info(tr("Start an extraction or import saved JSON results.", "请先提取或导入已有的 JSON 结果。"))
        return []
    if count := st.session_state.pop("added_count", 0):
        st.success(tr(f"Added {count} records.", f"已加入 {count} 条确认记录。"))
    totals = [len(records), sum(r["status"] == "review" for r in ledger),
              sum(r["status"] == "excluded" for r in ledger), sum(r.get("calls", 0) for r in st.session_state.agent_reports)]
    for col, label, n in zip(st.columns(4), [tr("Records", "分布记录"), tr("To review", "待复核"),
                                             tr("Excluded", "已排除"), tr("Model calls", "模型调用")], totals):
        col.metric(label, n)
    batch = st.session_state.batch
    result = _record_editor(records, batch) if records else []
    _queue(result, batch)
    return result


def _spatial(records):
    st.markdown("#### " + tr("Spatial checks", "空间可信度核查"))
    reports = st.session_state.agent_reports
    if not records and not any(r["status"] == "review" for r in st.session_state.ledger_rows):
        st.info(tr("Extract or import records first. Unlinked scan results are available in Review.",
                   "请先提取或导入记录。仅扫描的坐标可在点位复核中查看。"))
        return
    st.caption(tr("Compare localities, land and sea clues, and distances between records in each paper. The map interface is in Chinese.",
                  "检查区划、海陆环境和同篇记录的间距。这里只提示复核，保留原始坐标和提取决定。"))
    try:
        from occsift.geo.reference import _LAYERS
    except ImportError:
        st.info(tr("Install spatial support and restart OccSift.", "安装空间模块后重新启动工作台。"))
        st.code('python -m pip install "occsift[spatial]"' if not Path("pyproject.toml").exists() else 'python -m pip install -e ".[spatial]"')
        return
    relief = st.checkbox(tr("Relief and city labels", "地形晕渲与城市标注"), key="relief")
    missing = any(not (Path(".cache/spatial") / (path.split("/")[-1] + ".zip")).is_file()
                  for k, (path, _) in _LAYERS.items() if relief or k in {"land", "admin"})
    if missing:
        st.caption(tr("Downloads missing public map layers only (18 MB, plus 105 MB with relief).",
                      "仅下载缺失的公共底图。基础数据约 18 MB，地形与标注另需 105 MB。"))
    key = (st.session_state.batch, relief, hashlib.sha256(json.dumps([r.model_dump(mode="json") for r in records]).encode()).digest())
    if st.session_state.get("atlas", {}).get("key") != key:
        st.session_state.pop("atlas", None)
    label = tr("Download layers and check", "下载图层并核查") if missing else tr("Check on map", "运行空间核查")
    if st.button(label, type="primary", icon=":material/map:"):
        try:
            with st.spinner(tr("Building local map…", "正在生成本地地图…")):
                summary, files = spatial_outputs(records, reports, relief, download=missing)
                st.session_state.atlas = {"key": key, "files": files, "summary": summary}
        except Exception as exc:
            st.error(tr("Spatial checks failed. ", "空间核查未完成。") + str(exc)[:300])
    if "atlas" in st.session_state:
        files = st.session_state.atlas["files"]
        with st.container(horizontal=True):
            for name, mime in [("map.html", "text/html"), ("spatial.csv", "text/csv"),
                               ("spatial.geojson", "application/geo+json"), ("summary.json", "application/json")]:
                st.download_button(name, files[name], file_name=name, mime=mime, on_click="ignore")
        # Only render our own template with JSON-escaped data. Never render imported HTML.
        content = files["map.html"].decode("utf-8")
        st.iframe(content, height=940)


def _export(records):
    reports = st.session_state.agent_reports
    if reports:
        payload = reports[0] if len(reports) == 1 else {"reports": reports}
        st.download_button(tr("Original coordinate ledger", "下载原始坐标决策记录"),
                           json.dumps(payload, ensure_ascii=False, indent=2).encode("utf-8"),
                           file_name="points_ledger.json", mime="application/json", icon=":material/download:", on_click="ignore")
    if not records:
        st.info(tr("No species records to export yet.", "本批次还没有可导出的物种记录。"))
        return
    st.markdown("#### " + tr("Export records", "导出分布记录"))
    confirmed = st.checkbox(tr("Only include manually approved records", "仅导出人工确认记录"), key=f"approved_{st.session_state.batch}")
    selected = [r for r in records if not confirmed or r.approved is True]
    geo = records_to_geojson_dict(selected)
    mapped = len(geo["features"])
    st.caption(tr(f"{len(selected)} records · {mapped} with valid coordinates for GeoJSON",
                  f"共 {len(selected)} 条记录，其中 {mapped} 条坐标有效，可导出至 GeoJSON。"))
    if not selected:
        return
    csv = pd.DataFrame([record_to_dwc_row(r) for r in selected], columns=DWC_COLUMNS)
    downloads = [
        ("Darwin Core CSV", csv.to_csv(index=False).encode("utf-8-sig"), "occurrences_dwc.csv", "text/csv"),
        ("GeoJSON", json.dumps(geo, ensure_ascii=False).encode(), "occurrences.geojson", "application/geo+json"),
        ("OccSift JSON", json.dumps([r.model_dump(mode="json") for r in selected], ensure_ascii=False).encode(),
         "occurrences.json", "application/json"),
    ]
    for col, (label, data, filename, mime) in zip(st.columns(3), downloads):
        col.download_button(label, data=data, file_name=filename, mime=mime, width="stretch",
                            disabled=not mapped and filename.endswith(".geojson"), on_click="ignore", icon=":material/download:")
    st.divider()
    st.markdown("#### " + tr("Compare with reference data", "对照参考数据"))
    threshold = st.number_input(tr("Match tolerance (km)", "匹配容差（公里）"), min_value=0.0, value=1.0)
    gt = st.file_uploader(tr("Reference CSV", "参考数据 CSV"), type=["csv"], key=f"truth_{st.session_state.batch}")
    if gt is not None:
        try:
            with tempfile.TemporaryDirectory() as tmp:
                path = Path(tmp) / "reference.csv"
                path.write_bytes(gt.getvalue())
                report = evaluate_extractions(selected, path, distance_threshold_km=threshold, deduplicate_predictions=True)
                st.markdown(format_evaluation_markdown(report))
        except (ValueError, KeyError, OSError, TypeError) as exc:
            st.error(tr("Check the reference CSV. ", "请检查参考表。") + str(exc)[:300])


def main() -> None:
    st.set_page_config(page_title="OccSift · Field Atlas", page_icon=":material/public:", layout="wide")
    _init_state()
    cfg, max_calls = _build_sidebar_config()
    _banner()
    tabs = st.tabs([tr("Extract", "数据提取"), tr("Review", "点位复核"),
                    tr("Spatial checks", "空间核查"), tr("Export & evaluate", "导出与评估")])
    with tabs[0]:
        _extract(cfg, max_calls)
    with tabs[1]:
        records = _review()
    with tabs[2]:
        _spatial(records)
    with tabs[3]:
        _export(records)


if __name__ == "__main__":
    main()
