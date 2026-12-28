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
from occsift.config import GeocodingConfig, LLMConfig, MinerUConfig, OccSiftConfig, PROVIDER_PRESETS
from occsift.evaluation.metrics import evaluate_extractions, format_evaluation_markdown
from occsift.llm.clients import create_llm_client
from occsift.parsers.document import parse_document, parse_raw_text
from occsift.parsers.mineru import MinerUClient
from occsift.parsers.tabular import TABULAR_SUFFIXES, extract_tabular_file
from occsift.pipeline.runner import ExtractionPipeline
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
        page_int = int(page) if page is not None and pd.notna(page) else None
        records.append(
            OccurrenceRecord(
                record_id=f"{doc_id}_hitl_p{pid}",
                doc_id=doc_id,
                source_file=source_file,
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


def _build_sidebar_config() -> tuple[OccSiftConfig, str, int, bool, bool]:
    st.sidebar.header("LLM & Pipeline Settings")
    engine = st.sidebar.selectbox(
        "Extraction Engine",
        ["Point Agent (Coordinate-Anchored)", "Standard Pipeline"],
        index=0,
    )
    max_calls = int(st.sidebar.number_input("Agent Max Calls / Document", min_value=1, max_value=50, value=8))
    auto_fallback_locality = st.sidebar.checkbox(
        "Fallback to Standard Pipeline if 0 coords found",
        value=True,
        help=(
            "For papers that report localities without printed lat/lon (common in Chinese taxonomy/survey papers), "
            "automatically fall back to Standard Pipeline."
        ),
    )

    providers = [k for k, v in PROVIDER_PRESETS.items() if v.protocol != "mock"]
    default_idx = providers.index("air-outer") if "air-outer" in providers else 0
    provider = st.sidebar.selectbox("Provider Preset", providers, index=default_idx)
    preset = PROVIDER_PRESETS[provider]
    default_model = LLMConfig(provider=provider).resolve_model()
    env_key_present = bool(LLMConfig(provider=provider).resolve_api_key())

    model = st.sidebar.text_input("Model", value=default_model)
    base_url = st.sidebar.text_input("Base URL", value=preset.base_url or "")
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
    effort_options = ["", "low", "medium", "high", "xhigh", "max"]
    default_effort_idx = 1 if provider == "air-outer" else 0
    reasoning_effort = st.sidebar.selectbox(
        "Reasoning Effort",
        effort_options,
        index=default_effort_idx,
    )

    st.sidebar.divider()
    chunk_strategy = st.sidebar.selectbox("Chunking Strategy", ["auto", "whole_document", "chunked"], index=0)
    inherit_context = st.sidebar.checkbox("Inherit study-area/species context", value=True)

    st.sidebar.divider()
    mineru_env_present = bool(MinerUConfig().resolve_api_token())
    auto_mineru_ocr = st.sidebar.checkbox(
        "Auto-use MinerU OCR for scanned PDFs (< 80 chars/page)",
        value=mineru_env_present,
        help="Automatically switch to MinerU cloud OCR when a PDF has very little embedded text (e.g., scanned CNKI PDFs).",
    )
    mineru_enabled = st.sidebar.checkbox("Always use MinerU PDF OCR API", value=False)
    mineru_model = st.sidebar.selectbox("MinerU Model Version", ["vlm", "pipeline"], index=0)
    mineru_token = st.sidebar.text_input(
        "MinerU Token (MINERU_API_KEY)",
        value="",
        type="password",
    )
    if mineru_env_present and not mineru_token.strip():
        st.sidebar.caption("Loaded `MINERU_API_KEY` from `.env`.")

    st.sidebar.divider()
    geocode_enabled = st.sidebar.checkbox("Enable Geocoding Fallback", value=False)
    geocode_provider = st.sidebar.selectbox("Geocoder", ["nominatim", "amap", "auto", "gazetteer"], index=0)
    if GeocodingConfig().resolve_amap_key():
        st.sidebar.caption("Loaded `AMAP_API_KEY` from `.env`.")
    resolve_taxonomy = st.sidebar.checkbox("Resolve Taxonomy (GBIF Backbone)", value=False)

    cfg = OccSiftConfig()
    cfg.llm.provider = provider
    cfg.llm.model = model.strip() or None
    cfg.llm.base_url = base_url.strip() or None
    cfg.llm.api_key = api_key.strip() or None
    cfg.llm.temperature = float(temperature)
    cfg.llm.reasoning_effort = reasoning_effort or None
    cfg.chunking.strategy = chunk_strategy  # type: ignore[assignment]
    cfg.chunking.inherit_context = inherit_context
    cfg.mineru.enabled = mineru_enabled
    cfg.mineru.model_version = mineru_model  # type: ignore[assignment]
    cfg.mineru.api_token = mineru_token.strip() or None
    cfg.geocoding.enabled = geocode_enabled
    cfg.geocoding.provider = geocode_provider  # type: ignore[assignment]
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

    return cfg, engine, max_calls, auto_mineru_ocr, auto_fallback_locality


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
    engine: str,
    max_calls: int,
    auto_mineru_ocr: bool,
    auto_fallback_locality: bool,
    uploaded_files: list,
    pasted_text: str,
) -> None:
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
            elif event.get("stage") in ("llm_done", "chunk_done"):
                flush_stream()
            log(_format_event(event))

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
            n_tables = len(doc.tables)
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
                        doc = parse_document(file_path, mineru_config=ocr_cfg)
                        used_ocr = True
                        pages = len(doc.pages)
                        total_chars = sum(len(p.text.strip()) for p in doc.pages)
                        chars_per_page = total_chars / max(1, pages)
                        n_tables = len(doc.tables)
                        log(
                            f"MinerU OCR complete: {pages} page(s), {total_chars:,} chars ({chars_per_page:.0f} chars/page), {n_tables} table(s)"
                        )
                    except Exception as ocr_exc:
                        has_errors = True
                        log(f"ERROR MinerU OCR failed: {type(ocr_exc).__name__}: {ocr_exc}")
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
                "engine_used": engine,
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

            if engine.startswith("Point Agent"):
                pa_cfg = cfg.model_copy(deep=True)
                pa_cfg.llm.max_tokens = min(pa_cfg.llm.max_tokens, 1024)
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

                if n_pts == 0 and total_chars >= SCANNED_CHARS_PER_PAGE_THRESHOLD and auto_fallback_locality:
                    log(
                        "0 printed coordinate pairs found -> falling back to Standard Pipeline for locality-only extraction..."
                    )
                    pipe_cfg = cfg.model_copy(deep=True)
                    pipe_client = create_llm_client(pipe_cfg.llm, on_token=handle_token)
                    pipeline = ExtractionPipeline(config=pipe_cfg, llm_client=pipe_client)
                    recs = pipeline.extract_document(doc, on_event=handle_event)
                    row["engine_used"] = "Standard Pipeline (fallback: 0 coords)"
                    row["tokens"] = int(pipeline._total_tokens)
                    n_geo = sum(
                        1 for r in recs if r.decimal_latitude is not None and r.decimal_longitude is not None
                    )
                    log(
                        f"Fallback complete: {len(recs)} record(s) ({n_geo} georeferenced, {len(recs) - n_geo} locality-only)"
                    )
                elif n_pts == 0 and not auto_fallback_locality:
                    row["status"] = "no_coords"
                    row["error"] = "0 printed coordinate pairs (enable fallback or switch to Standard Pipeline)"

                extracted.extend(recs)
                row["records"] = len(recs)
                return row

            pipe_cfg = cfg.model_copy(deep=True)
            pipe_client = create_llm_client(pipe_cfg.llm, on_token=handle_token)
            pipeline = ExtractionPipeline(config=pipe_cfg, llm_client=pipe_client)
            recs = pipeline.extract_document(doc, on_event=handle_event)
            extracted.extend(recs)
            row["records"] = len(recs)
            row["tokens"] = int(pipeline._total_tokens)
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
                        recs = extract_tabular_file(tmp_path, config=cfg)
                        n_geo = sum(
                            1 for r in recs if r.decimal_latitude is not None and r.decimal_longitude is not None
                        )
                        if resolver is not None and recs:
                            resolver.enrich_records(recs)
                        extracted.extend(recs)
                        log(f"Tabular extract complete: {len(recs)} record(s), {n_geo} georeferenced (0 LLM tokens)")
                        summaries.append(
                            {
                                "file": uf.name,
                                "pages": 1,
                                "chars": 0,
                                "chars_per_page": 0.0,
                                "ocr_used": False,
                                "coords_found": n_geo,
                                "engine_used": "Tabular (deterministic)",
                                "records": len(recs),
                                "review": 0,
                                "tokens": 0,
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
                        doc = parse_document(
                            tmp_path,
                            mineru_config=cfg.mineru if use_mineru_direct else None,
                        )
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
                            "engine_used": engine,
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
                            "engine_used": engine,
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


def main() -> None:
    _init_state()
    st.title("OccSift — Literature Occurrence Extraction & HITL Review")
    st.caption(
        "Taxon-agnostic species occurrence extraction, verbatim grounding verification, "
        "non-destructive QC, and Darwin Core / GeoJSON export."
    )

    cfg, engine, max_calls, auto_mineru_ocr, auto_fallback_locality = _build_sidebar_config()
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

        if st.button("Run Extraction", type="primary"):
            if not uploaded_files and not st.session_state["text_input"].strip():
                st.warning("Upload at least one document/spreadsheet or paste literature text first.")
            else:
                _run_extraction_ui(
                    cfg=cfg,
                    engine=engine,
                    max_calls=max_calls,
                    auto_mineru_ocr=auto_mineru_ocr,
                    auto_fallback_locality=auto_fallback_locality,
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

        if logs:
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
            a1.metric("Agent Calls", tot_calls)
            a2.metric("Agent Tokens", tot_tokens)
            a3.metric("Linked Mentions", sum(p["status"] == "linked" for p in all_pts))
            a4.metric("Excluded Mentions", sum(p["status"] == "excluded" for p in all_pts))
            a5.metric("Review Mentions", sum(p["status"] == "review" for p in all_pts))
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
            m3.metric("QC Warning", n_warn)
            m4.metric("QC Fail", n_fail)
            m5.metric("Duplicate Rows", n_dup)

            geo_points = [
                {"lat": r.decimal_latitude, "lon": r.decimal_longitude}
                for r in records
                if r.decimal_latitude is not None and r.decimal_longitude is not None
            ]
            if geo_points:
                st.subheader("Spatial Preview")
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
                    merged = build_approved_review_records(
                        meta.get("doc_id", "point_agent_doc"),
                        meta.get("source_file", "point_agent_doc"),
                        edited_ledger.to_dict(orient="records"),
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

            c1, c2, c3 = st.columns(3)
            c1.download_button(
                "Download Darwin Core CSV",
                data=csv_bytes,
                file_name="occurrences_dwc.csv",
                mime="text/csv",
            )
            c2.download_button(
                "Download GeoJSON",
                data=geojson_bytes,
                file_name="occurrences.geojson",
                mime="application/geo+json",
            )
            c3.download_button(
                "Download Full JSON",
                data=json_bytes,
                file_name="occurrences.json",
                mime="application/json",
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
