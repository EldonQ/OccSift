"""Optional Streamlit Human-in-the-Loop (HITL) workbench for OccSift."""

from __future__ import annotations

import json
import tempfile
import time
from datetime import datetime
from pathlib import Path

import pandas as pd
import streamlit as st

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

SCANNED_CHARS_PER_PAGE_THRESHOLD = 80

st.set_page_config(
    page_title="OccSift — Species Occurrence Workbench",
    layout="wide",
)


def _init_state() -> None:
    defaults: dict[str, object] = {
        "records": [],
        "text_input": "",
        "agent_reports": [],
        "ledger_rows": [],
        "ledger_meta": {},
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
        if not row.get("approve"):
            continue
        sci = str(row.get("curated_scientific_name") or "").strip()
        if not sci:
            continue
        lat = row.get("lat")
        lon = row.get("lon")
        lat_val = float(lat) if lat is not None and pd.notna(lat) else None
        lon_val = float(lon) if lon is not None and pd.notna(lon) else None
        loc = str(row.get("curated_locality") or "").strip() or None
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


def _build_sidebar_config() -> tuple[OccSiftConfig, int, bool]:
    st.sidebar.header("Agent & LLM Settings")
    st.sidebar.caption("Engine: PointAgent (Coordinate-Anchored LLM Agent)")
    max_calls = int(st.sidebar.number_input("Agent Max Calls / Document", min_value=1, max_value=50, value=8))

    providers = [k for k, v in PROVIDER_PRESETS.items() if v.protocol != "mock"]
    default_idx = providers.index("air-outer") if "air-outer" in providers else 0
    provider = st.sidebar.selectbox("Provider Preset", providers, index=default_idx, key="cfg_provider")
    preset = PROVIDER_PRESETS[provider]
    env_key_present = bool(LLMConfig(provider=provider).resolve_api_key())
    effort_options = ["", "low", "medium", "high", "xhigh", "max"]

    if st.session_state.get("_prev_provider") != provider:
        st.session_state["cfg_model"] = LLMConfig(provider=provider).resolve_model()
        st.session_state["cfg_base_url"] = preset.base_url or ""
        st.session_state["cfg_reasoning_effort"] = "low" if provider == "air-outer" else ""
        st.session_state["_prev_provider"] = provider

    model = st.sidebar.text_input("Model", key="cfg_model")
    base_url = st.sidebar.text_input("Base URL", key="cfg_base_url")
    api_key = st.sidebar.text_input(
        f"API Key ({preset.env_key or 'optional'})",
        value="",
        type="password",
    )
    if api_key.strip():
        st.sidebar.caption("Using API key entered above.")
    elif env_key_present and preset.requires_api_key:
        st.sidebar.caption(f"Loaded `{preset.env_key}` from `.env` (leave blank to use it).")
    elif preset.requires_api_key:
        st.sidebar.warning(f"No `{preset.env_key}` found in `.env`. Enter a key above to run extraction.")
    temperature = st.sidebar.slider("Temperature", 0.0, 1.0, 0.0, 0.05)
    reasoning_effort = st.sidebar.selectbox(
        "Reasoning Effort",
        effort_options,
        key="cfg_reasoning_effort",
    )

    st.sidebar.divider()
    mineru_env_present = bool(MinerUConfig().resolve_api_token())
    auto_mineru_ocr = st.sidebar.checkbox(
        "Auto-use MinerU OCR for scanned PDFs (< 80 chars/page)",
        value=mineru_env_present,
        help="Automatically switch to MinerU cloud OCR when a PDF has very little embedded text (e.g., scanned CNKI PDFs).",
    )
    mineru_enabled = st.sidebar.checkbox("Always use MinerU PDF OCR API", value=False)
    mineru_bypass_proxy = st.sidebar.checkbox(
        "MinerU Direct Connection (Bypass System Proxy)",
        value=False,
        key="cfg_mineru_bypass_proxy",
        help="Skip system HTTP(S) proxy when contacting MinerU API and CDN (useful for SSL EOF errors).",
    )
    mineru_model = st.sidebar.selectbox("MinerU Model Version", ["vlm", "pipeline"], index=0)
    mineru_token = st.sidebar.text_input(
        "MinerU Token (MINERU_API_KEY)",
        value="",
        type="password",
    )
    if mineru_env_present and not mineru_token.strip():
        st.sidebar.caption("Loaded `MINERU_API_KEY` from `.env`.")

    st.sidebar.divider()
    resolve_taxonomy = st.sidebar.checkbox("Resolve Taxonomy (GBIF Backbone)", value=False)

    cfg = OccSiftConfig()
    cfg.llm.provider = provider
    cfg.llm.model = model.strip() or None
    cfg.llm.base_url = base_url.strip() or None
    cfg.llm.api_key = api_key.strip() or None
    cfg.llm.temperature = float(temperature)
    cfg.llm.reasoning_effort = reasoning_effort or None
    cfg.mineru.enabled = mineru_enabled
    cfg.mineru.bypass_proxy = mineru_bypass_proxy
    cfg.mineru.model_version = mineru_model  # type: ignore[assignment]
    cfg.mineru.api_token = mineru_token.strip() or None
    cfg.taxonomy.enabled = resolve_taxonomy

    if st.sidebar.button("Test LLM Connection"):
        try:
            client = create_llm_client(cfg.llm)
            ok, msg = client.test_connection()
            if ok:
                st.sidebar.success(msg)
            else:
                st.sidebar.error(msg)
        except Exception as exc:
            st.sidebar.error(f"Error: {exc}")

    if (mineru_enabled or auto_mineru_ocr) and st.sidebar.button("Test MinerU Connection"):
        m_ok, m_msg = MinerUClient(cfg.mineru).test_connection()
        if m_ok:
            st.sidebar.success(m_msg)
        else:
            st.sidebar.error(m_msg)

    return cfg, max_calls, auto_mineru_ocr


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
    if stage == "chunk_plan":
        return f"Chunk plan: {event.get('total_chunks')} chunk(s) (strategy={event.get('strategy')})"
    if stage == "chunk_start":
        sec = str(event.get("section") or "").strip()
        sec_label = f" [{sec[:40]}]" if sec else ""
        return f"Chunk {event.get('chunk_index')}/{event.get('total_chunks')} started ({event.get('chars')} chars){sec_label}"
    if stage == "chunk_done":
        return (
            f"Chunk {event.get('chunk_index')}/{event.get('total_chunks')} finished in "
            f"{event.get('elapsed_s')}s (raw_records={event.get('raw_records')})"
        )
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
    auto_mineru_ocr: bool,
    uploaded_files: list,
    pasted_text: str,
) -> None:
    engine_label = "PointAgent (Coordinate-Anchored)"
    logs: list[str] = []
    summaries: list[dict[str, object]] = []
    extracted: list[OccurrenceRecord] = []
    agent_reports: list[dict] = []
    stream_buf: list[str] = []
    stream_state = {"last_flush": 0.0, "tokens": 0}
    has_errors = False

    total_items = len(uploaded_files or []) + (1 if pasted_text.strip() else 0)
    status_ui = st.status("Running online extraction pipeline...", expanded=True)
    with status_ui:
        progress_bar = st.progress(0.0, text="Initializing...")
        st.markdown("**Live Execution Log**")
        log_box = st.empty()
        st.markdown("**Live LLM Stream**")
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
            if event.get("stage") in ("llm_start", "llm_repair", "chunk_start"):
                reset_stream()
                stream_box.caption(f"Waiting for response from {cfg.llm.resolve_model()}...")
            elif event.get("stage") in ("llm_done", "chunk_done"):
                flush_stream()
            log(_format_event(event))

        def _is_mineru_tls_error(exc: Exception) -> bool:
            msg = f"{type(exc).__name__}: {exc}".lower()
            return "connecterror" in msg or "ssl" in msg or "eof occurred" in msg

        resolver = GBIFTaxonomyResolver(cfg.taxonomy) if cfg.taxonomy.enabled else None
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
                    f"WARNING: Low extractable text ({chars_per_page:.0f} chars/page) — likely a scanned/image PDF!"
                )
                ocr_token = MinerUConfig(api_token=cfg.mineru.api_token).resolve_api_token()
                if auto_mineru_ocr and ocr_token:
                    log(
                        f"Switching to MinerU cloud OCR (model={cfg.mineru.model_version}, lang={cfg.mineru.language})..."
                    )
                    try:
                        ocr_cfg = cfg.mineru.model_copy(update={"enabled": True, "api_token": ocr_token})
                        doc = parse_document(file_path, mineru_config=ocr_cfg, on_event=handle_event)
                        used_ocr = True
                        pages = len(doc.pages)
                        total_chars = sum(len(p.text.strip()) for p in doc.pages)
                        chars_per_page = total_chars / max(1, pages)
                        n_tables = sum(1 for b in doc.blocks if b.block_type == "table")
                        log(
                            f"MinerU OCR complete: {pages} page(s), {total_chars:,} chars ({chars_per_page:.0f} chars/page), {n_tables} table(s)"
                        )
                    except Exception as ocr_exc:
                        has_errors = True
                        log(f"ERROR MinerU OCR failed: {type(ocr_exc).__name__}: {ocr_exc}")
                        if _is_mineru_tls_error(ocr_exc):
                            log(
                                "HINT: MinerU CDN (cdn-mineru.openxlab.org.cn) TLS handshake failed through the current proxy. "
                                "Try enabling 'MinerU Direct Connection (Bypass System Proxy)' in the sidebar."
                            )
                else:
                    log(
                        "TIP: Enable 'Auto-use MinerU OCR' (with MINERU_API_KEY in .env) to extract text from scanned PDFs."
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
            pa_client = create_llm_client(pa_cfg.llm, on_token=handle_token)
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
                tmp_path = Path(tmpdir) / uf.name
                if tmp_path.exists():
                    tmp_path = Path(tmpdir) / f"{item_idx}_{uf.name}"
                tmp_path.write_bytes(uf.getvalue())
                try:
                    if tmp_path.suffix.lower() in TABULAR_SUFFIXES:
                        tab_client = None
                        try:
                            tab_client = create_llm_client(cfg.llm, on_token=handle_token)
                        except ValueError as tab_exc:
                            log(f"NOTE: LLM unavailable for tabular column inference ({tab_exc}); using deterministic headers.")
                        recs = extract_tabular_file(
                            tmp_path,
                            config=cfg,
                            llm_client=tab_client,
                            geocoder=None,
                        )
                        n_geo = sum(
                            1 for r in recs if r.decimal_latitude is not None and r.decimal_longitude is not None
                        )
                        if resolver is not None and recs:
                            resolver.enrich_records(recs)
                        extracted.extend(recs)
                        tab_tokens = int(
                            (getattr(tab_client, "last_usage", None) or {}).get("total_tokens", 0) or 0
                        )
                        log(f"Tabular extract complete: {len(recs)} record(s), {n_geo} georeferenced ({tab_tokens} LLM tokens)")
                        summaries.append(
                            {
                                "file": uf.name,
                                "pages": 1,
                                "chars": 0,
                                "chars_per_page": 0.0,
                                "ocr_used": False,
                                "coords_found": n_geo,
                                "engine_used": "Tabular (hybrid)" if tab_client is not None else "Tabular (deterministic)",
                                "records": len(recs),
                                "review": 0,
                                "tokens": tab_tokens,
                                "status": "ok",
                                "error": "",
                            }
                        )
                    else:
                        use_mineru_direct = cfg.mineru.enabled and tmp_path.suffix.lower() == ".pdf"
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
        final_label = (
            f"Finished with errors — {len(extracted)} record(s) extracted"
            if has_errors
            else f"Completed — {len(extracted)} record(s) extracted"
        )
        status_ui.update(label=final_label, state=final_state, expanded=(len(extracted) == 0 or has_errors))

    st.session_state["records"] = extracted
    st.session_state["agent_reports"] = agent_reports
    st.session_state["run_logs"] = logs
    st.session_state["file_summaries"] = summaries
    ledger_rows: list[dict] = []
    for rep in agent_reports:
        ledger_rows.extend(load_point_ledger(rep))
    st.session_state["ledger_rows"] = ledger_rows
    if agent_reports:
        first_rep = agent_reports[0]
        st.session_state["ledger_meta"] = {
            "doc_id": str(first_rep.get("doc_id") or "point_agent_doc"),
            "source_file": str((first_rep.get("settings") or {}).get("source") or "point_agent_doc"),
        }
    else:
        st.session_state["ledger_meta"] = {}


def main() -> None:
    _init_state()
    st.title("OccSift — Literature Occurrence Extraction & HITL Review")
    st.caption(
        "Taxon-agnostic species occurrence extraction, verbatim grounding verification, "
        "non-destructive QC, and Darwin Core / GeoJSON export."
    )

    cfg, max_calls, auto_mineru_ocr = _build_sidebar_config()
    tab_extract, tab_review, tab_export = st.tabs(
        ["1. Extract", "2. Review & Map (HITL)", "3. Export & Benchmark"]
    )

    with tab_extract:
        uploaded_files = st.file_uploader(
            "Upload Literature or Survey Tables (PDF / DOCX / TXT / MD / XML / JATS / XLSX / XLS / CSV)",
            type=["pdf", "docx", "txt", "md", "xml", "jats", "xlsx", "xls", "csv"],
            accept_multiple_files=True,
        )
        pasted_text = st.text_area(
            "Or Paste Literature Text",
            value=st.session_state["text_input"],
            height=220,
        )
        st.session_state["text_input"] = pasted_text

        just_ran = False
        if st.button("Run Extraction", type="primary"):
            if not uploaded_files and not st.session_state["text_input"].strip():
                st.warning("Upload at least one document/spreadsheet or paste literature text first.")
            else:
                just_ran = True
                _run_extraction_ui(
                    cfg=cfg,
                    max_calls=max_calls,
                    auto_mineru_ocr=auto_mineru_ocr,
                    uploaded_files=list(uploaded_files or []),
                    pasted_text=st.session_state["text_input"],
                )

        summaries: list[dict[str, object]] = st.session_state.get("file_summaries", [])
        logs: list[str] = st.session_state.get("run_logs", [])
        records_now: list[OccurrenceRecord] = st.session_state.get("records", [])

        if summaries:
            n_err = sum(1 for s in summaries if s.get("status") == "error")
            n_no_text = sum(1 for s in summaries if s.get("status") == "no_text")
            n_no_coords = sum(1 for s in summaries if s.get("status") == "no_coords")
            n_rev = sum(int(s.get("review", 0) or 0) for s in summaries)
            if records_now:
                st.success(f"Extracted {len(records_now)} occurrence record(s) across {len(summaries)} input(s).")
            else:
                reasons = []
                if n_no_text:
                    reasons.append(f"{n_no_text} scanned/empty PDF(s)")
                if n_no_coords:
                    reasons.append(f"{n_no_coords} file(s) with 0 printed coordinates")
                if n_rev:
                    reasons.append(f"{n_rev} mention(s) routed to Review Queue")
                if n_err:
                    reasons.append(f"{n_err} error(s)")
                detail = "; ".join(reasons) or "inspect the per-file diagnostics and execution log below"
                st.warning(f"Extracted 0 occurrence records ({detail}).")

            st.subheader("Per-File Pipeline Diagnostics")
            st.dataframe(pd.DataFrame(summaries), use_container_width=True)
            for s in summaries:
                if s.get("error"):
                    st.error(f"{s['file']}: {s['error']}")

        if logs and not just_ran:
            with st.expander("Pipeline Execution Log", expanded=(len(records_now) == 0)):
                st.code("\n".join(logs), language="text")

    with tab_review:
        uploaded_predictions = st.file_uploader(
            "Load existing OccSift predictions JSON",
            type=["json"],
            key="predictions_json",
        )
        if uploaded_predictions is not None and st.session_state.get("loaded_predictions_name") != uploaded_predictions.name:
            try:
                payload = json.loads(uploaded_predictions.getvalue().decode("utf-8"))
                items = payload.get("records", []) if isinstance(payload, dict) else payload
                if not isinstance(items, list):
                    raise ValueError("Expected a JSON list or an object with a records list")
                st.session_state["records"] = [OccurrenceRecord.model_validate(item) for item in items]
                st.session_state["loaded_predictions_name"] = uploaded_predictions.name
                st.rerun()
            except Exception as exc:
                st.error(f"Could not load predictions: {exc}")

        records: list[OccurrenceRecord] = st.session_state["records"]
        agent_reports: list[dict] = st.session_state.get("agent_reports", [])
        if agent_reports:
            tot_calls = sum(r.get("calls", 0) for r in agent_reports)
            tot_tokens = sum(r.get("total_tokens", 0) for r in agent_reports)
            all_pts = [p for r in agent_reports for p in r.get("points", [])]
            a1, a2, a3, a4, a5 = st.columns(5)
            a1.metric("Calls", tot_calls)
            a2.metric("Tokens", tot_tokens)
            a3.metric("Linked", sum(p["status"] == "linked" for p in all_pts))
            a4.metric("Excluded", sum(p["status"] == "excluded" for p in all_pts))
            a5.metric("Review", sum(p["status"] == "review" for p in all_pts))
        if not records:
            st.info("No extracted records yet. Run extraction in Tab 1 or load a predictions JSON file.")
        else:
            n_pass = sum(1 for r in records if r.qc_status == "pass")
            n_warn = sum(1 for r in records if r.qc_status == "warning")
            n_fail = sum(1 for r in records if r.qc_status == "fail")
            n_dup = sum(1 for r in records if r.duplicate_of)
            m1, m2, m3, m4, m5 = st.columns(5)
            m1.metric("Total Records", len(records))
            m2.metric("QC Pass", n_pass)
            m3.metric("QC Warn", n_warn)
            m4.metric("QC Fail", n_fail)
            m5.metric("Duplicates", n_dup)

            geo_points = [
                {"lat": r.decimal_latitude, "lon": r.decimal_longitude}
                for r in records
                if r.decimal_latitude is not None and r.decimal_longitude is not None
            ]
            if geo_points:
                st.subheader("Spatial Preview")
                st.caption(
                    f"Plotting {len(geo_points)} georeferenced record(s) (local visualization, no external map API)."
                )
                st.map(pd.DataFrame(geo_points))

            st.subheader("Human-in-the-Loop Verification Table")
            rows = []
            for r in records:
                rows.append(
                    {
                        "approved": r.approved if r.approved is not None else (r.qc_status == "pass"),
                        "record_id": r.record_id,
                        "block_id": r.block_id or "",
                        "table_id": r.table_id or "",
                        "row_id": r.row_id or "",
                        "cell_count": len(r.cell_ids),
                        "merged_sources": len(r.source_record_ids),
                        "locality_variants": ";".join(r.locality_variants),
                        "evidence_blocks": len(r.source_block_ids),
                        "relation_path_status": r.relation_path_status,
                        "evidence_roles": ";".join(span.role for span in r.evidence_spans),
                        "scientific_name": r.scientific_name,
                        "vernacular_name": r.vernacular_name or "",
                        "decimal_latitude": r.decimal_latitude,
                        "decimal_longitude": r.decimal_longitude,
                        "verbatim_locality": r.verbatim_locality or "",
                        "qc_status": r.qc_status,
                        "grounding_score": r.grounding_score,
                        "relation_grounding_score": r.relation_grounding_score,
                        "duplicate_of": r.duplicate_of or "",
                        "qc_flags": ";".join(r.qc_flags),
                        "verbatim_quote": r.verbatim_quote or "",
                    }
                )
            edited_df = st.data_editor(pd.DataFrame(rows), use_container_width=True, num_rows="fixed")
            for idx, row in edited_df.iterrows():
                records[idx].approved = bool(row["approved"])
                records[idx].scientific_name = str(row["scientific_name"])
                vern = str(row["vernacular_name"]).strip()
                records[idx].vernacular_name = vern or None
                lat_val = row["decimal_latitude"]
                lon_val = row["decimal_longitude"]
                records[idx].decimal_latitude = float(lat_val) if pd.notna(lat_val) else None
                records[idx].decimal_longitude = float(lon_val) if pd.notna(lon_val) else None

        st.divider()
        st.subheader("PointAgent Review Queue (`points.json`)")
        uploaded_ledger = st.file_uploader(
            "Load PointAgent Ledger (points.json)",
            type=["json"],
            key="points_ledger_json",
        )
        if uploaded_ledger is not None and st.session_state.get("loaded_ledger_name") != uploaded_ledger.name:
            try:
                ledger_payload = json.loads(uploaded_ledger.getvalue().decode("utf-8"))
                if not isinstance(ledger_payload, dict) or "points" not in ledger_payload:
                    raise ValueError("Expected a PointAgent points.json object with a 'points' list")
                st.session_state["ledger_rows"] = load_point_ledger(ledger_payload)
                st.session_state["ledger_meta"] = {
                    "doc_id": str(ledger_payload.get("doc_id") or "point_agent_doc"),
                    "source_file": str((ledger_payload.get("settings") or {}).get("source") or uploaded_ledger.name),
                }
                st.session_state["loaded_ledger_name"] = uploaded_ledger.name
                st.rerun()
            except Exception as exc:
                st.error(f"Could not load PointAgent ledger: {exc}")

        ledger_rows: list[dict] = st.session_state.get("ledger_rows", [])
        if ledger_rows:
            status_filter = st.multiselect(
                "Filter ledger statuses",
                options=["review", "excluded", "linked", "pending"],
                default=["review"],
                key="ledger_status_filter",
            )
            filtered_rows = [r for r in ledger_rows if r.get("status") in status_filter] if status_filter else ledger_rows
            if not filtered_rows:
                st.info("No points match the selected status filter.")
            else:
                display_cols = [
                    "approve",
                    "point_id",
                    "source_file",
                    "status",
                    "reason",
                    "curated_scientific_name",
                    "curated_locality",
                    "raw",
                    "lat",
                    "lon",
                    "rejected_detail",
                    "quote",
                    "block",
                    "page",
                ]
                edited_ledger = st.data_editor(
                    pd.DataFrame(filtered_rows)[display_cols],
                    use_container_width=True,
                    num_rows="fixed",
                    key="ledger_editor",
                )
                if st.button("Merge Approved Review Points into Export Records"):
                    meta = st.session_state.get("ledger_meta", {})
                    merged_input_rows: list[dict] = []
                    for base_row, edited_row in zip(filtered_rows, edited_ledger.to_dict(orient="records")):
                        combined = dict(base_row)
                        combined.update(edited_row)
                        merged_input_rows.append(combined)
                    merged = build_approved_review_records(
                        meta.get("doc_id", "point_agent_doc"),
                        meta.get("source_file", "point_agent_doc"),
                        merged_input_rows,
                    )
                    if merged:
                        existing_ids = {r.record_id for r in st.session_state["records"]}
                        added = [r for r in merged if r.record_id not in existing_ids]
                        st.session_state["records"].extend(added)
                        st.success(f"Merged {len(added)} human-approved record(s) into export queue.")
                    else:
                        st.warning("Check 'approve' and provide a scientific name before merging.")

    with tab_export:
        records = st.session_state["records"]
        if not records:
            st.info("No records available to export.")
        else:
            dwc_df = pd.DataFrame([record_to_dwc_row(r) for r in records], columns=DWC_COLUMNS)
            csv_bytes = dwc_df.to_csv(index=False).encode("utf-8-sig")
            geojson_bytes = json.dumps(
                records_to_geojson_dict(records), ensure_ascii=False, indent=2
            ).encode("utf-8")
            json_bytes = json.dumps(
                [r.model_dump(mode="json") for r in records], ensure_ascii=False, indent=2
            ).encode("utf-8")

            export_reports = st.session_state.get("agent_reports", [])
            r1c1, r1c2 = st.columns(2)
            r1c1.download_button(
                "Download DwC CSV",
                data=csv_bytes,
                file_name="occurrences_dwc.csv",
                mime="text/csv",
                use_container_width=True,
            )
            r1c2.download_button(
                "Download GeoJSON",
                data=geojson_bytes,
                file_name="occurrences.geojson",
                mime="application/geo+json",
                use_container_width=True,
            )
            r2c1, r2c2 = st.columns(2)
            r2c1.download_button(
                "Download JSON",
                data=json_bytes,
                file_name="occurrences.json",
                mime="application/json",
                use_container_width=True,
            )
            if export_reports:
                ledger_payload = export_reports[0] if len(export_reports) == 1 else {"reports": export_reports}
                ledger_bytes = json.dumps(ledger_payload, ensure_ascii=False, indent=2).encode("utf-8")
                r2c2.download_button(
                    "Download Ledger JSON",
                    data=ledger_bytes,
                    file_name="points_ledger.json",
                    mime="application/json",
                    use_container_width=True,
                )

            st.divider()
            st.subheader("Benchmark Against Ground Truth CSV")
            gt_file = st.file_uploader("Upload Ground Truth CSV", type=["csv"], key="gt_csv")
            if gt_file is not None:
                with tempfile.NamedTemporaryFile(suffix=".csv", delete=False) as tmp:
                    tmp.write(gt_file.getvalue())
                    tmp_path = Path(tmp.name)
                try:
                    report = evaluate_extractions(records, tmp_path)
                    st.markdown(format_evaluation_markdown(report))
                finally:
                    tmp_path.unlink(missing_ok=True)


if __name__ == "__main__":
    main()
