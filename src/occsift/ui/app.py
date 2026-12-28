"""Optional Streamlit Human-in-the-Loop (HITL) workbench for occsift."""

from __future__ import annotations

import json
import tempfile
from pathlib import Path

import pandas as pd
import streamlit as st

from occsift.config import LLMConfig, OccSiftConfig, PROVIDER_PRESETS
from occsift.evaluation.metrics import evaluate_extractions, format_evaluation_markdown
from occsift.postprocess.export import (
    DWC_COLUMNS,
    record_to_dwc_row,
    records_to_geojson_dict,
)
from occsift.llm.clients import create_llm_client
from occsift.parsers.mineru import MinerUClient
from occsift.parsers.document import parse_document, parse_raw_text
from occsift.pipeline.runner import ExtractionPipeline
from occsift.agents.point_agent import run_point_agent
from occsift.schemas import OccurrenceRecord
from occsift.postprocess.taxonomy import GBIFTaxonomyResolver

st.set_page_config(
    page_title="OccSift — Species Occurrence Workbench",
    layout="wide",
)


def _init_state() -> None:
    if "records" not in st.session_state:
        st.session_state["records"] = []
    if "text_input" not in st.session_state:
        st.session_state["text_input"] = ""
    if "agent_reports" not in st.session_state:
        st.session_state["agent_reports"] = []
    if "ledger_rows" not in st.session_state:
        st.session_state["ledger_rows"] = []
    if "ledger_meta" not in st.session_state:
        st.session_state["ledger_meta"] = {}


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


def _build_sidebar_config() -> tuple[OccSiftConfig, str, int]:
    st.sidebar.header("LLM & Pipeline Settings")
    engine = st.sidebar.selectbox(
        "Extraction Engine",
        ["Point Agent (Coordinate-Anchored)", "Standard Pipeline"],
        index=0,
    )
    max_calls = int(st.sidebar.number_input("Agent Max Calls / Document", min_value=1, max_value=50, value=8))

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
    reasoning_effort = st.sidebar.selectbox(
        "Reasoning Effort",
        ["", "low", "medium", "high", "xhigh", "max"],
        index=0,
    )

    st.sidebar.divider()
    chunk_strategy = st.sidebar.selectbox("Chunking Strategy", ["auto", "whole_document", "chunked"], index=0)
    inherit_context = st.sidebar.checkbox("Inherit study-area/species context", value=True)

    st.sidebar.divider()
    mineru_enabled = st.sidebar.checkbox("Enable MinerU PDF OCR API", value=False)
    mineru_model = st.sidebar.selectbox("MinerU Model Version", ["vlm", "pipeline"], index=0)
    mineru_token = st.sidebar.text_input(
        "MinerU Token (MINERU_API_KEY)",
        value="",
        type="password",
    )

    st.sidebar.divider()
    geocode_enabled = st.sidebar.checkbox("Enable Geocoding Fallback", value=False)
    geocode_provider = st.sidebar.selectbox("Geocoder", ["nominatim", "amap", "auto", "gazetteer"], index=0)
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

    if mineru_enabled and st.sidebar.button("Test MinerU Connection"):
        m_ok, m_msg = MinerUClient(cfg.mineru).test_connection()
        if m_ok:
            st.sidebar.success(m_msg)
        else:
            st.sidebar.error(m_msg)

    return cfg, engine, max_calls


def main() -> None:
    _init_state()
    st.title("occsift — Literature Occurrence Extraction & HITL Review")
    st.caption(
        "Taxon-agnostic species occurrence extraction, verbatim grounding verification, "
        "non-destructive QC, and Darwin Core / GeoJSON export."
    )

    cfg, engine, max_calls = _build_sidebar_config()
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
            height=240,
        )
        st.session_state["text_input"] = pasted_text

        if st.button("Run Extraction", type="primary"):
            if not uploaded_files and not st.session_state["text_input"].strip():
                st.warning("Upload at least one document/spreadsheet or paste literature text first.")
            else:
                extracted: list[OccurrenceRecord] = []
                agent_reports: list[dict] = []
                try:
                    with st.spinner("Extracting and validating occurrence records..."):
                        if engine.startswith("Point Agent"):
                            cfg.llm.max_tokens = min(cfg.llm.max_tokens, 1024)
                            cfg.llm.max_retries = max(cfg.llm.max_retries, 1)
                            client = create_llm_client(cfg.llm)
                            resolver = GBIFTaxonomyResolver(cfg.taxonomy) if cfg.taxonomy.enabled else None
                            if uploaded_files:
                                with tempfile.TemporaryDirectory() as tmpdir:
                                    for index, uf in enumerate(uploaded_files, start=1):
                                        tmp_path = Path(tmpdir) / uf.name
                                        if tmp_path.exists():
                                            tmp_path = Path(tmpdir) / f"{index}_{uf.name}"
                                        tmp_path.write_bytes(uf.getvalue())
                                        doc = parse_document(
                                            tmp_path,
                                            mineru_config=cfg.mineru if (cfg.mineru.enabled and tmp_path.suffix.lower() == ".pdf") else None,
                                        )
                                        recs, rep = run_point_agent(
                                            doc,
                                            client,
                                            max_calls=max_calls,
                                            allow_read=True,
                                            max_reads=2,
                                            taxonomy_resolver=resolver,
                                        )
                                        extracted.extend(recs)
                                        agent_reports.append(rep)
                            if st.session_state["text_input"].strip():
                                doc = parse_raw_text(st.session_state["text_input"])
                                recs, rep = run_point_agent(
                                    doc,
                                    client,
                                    max_calls=max_calls,
                                    allow_read=True,
                                    max_reads=2,
                                    taxonomy_resolver=resolver,
                                )
                                extracted.extend(recs)
                                agent_reports.append(rep)
                        else:
                            pipeline = ExtractionPipeline(config=cfg)
                            if uploaded_files:
                                with tempfile.TemporaryDirectory() as tmpdir:
                                    saved_paths = []
                                    for index, uf in enumerate(uploaded_files, start=1):
                                        tmp_path = Path(tmpdir) / uf.name
                                        if tmp_path.exists():
                                            tmp_path = Path(tmpdir) / f"{index}_{uf.name}"
                                        tmp_path.write_bytes(uf.getvalue())
                                        saved_paths.append(tmp_path)
                                    recs, summary = pipeline.extract_batch(saved_paths)
                                    extracted.extend(recs)
                                    st.info(
                                        f"Batch: {summary.succeeded_files}/{summary.total_files} files | "
                                        f"elapsed={summary.elapsed_s:.2f}s | tokens={summary.total_tokens}"
                                    )
                                    for error in summary.failed_files:
                                        st.warning(f"Failed {error.source_file}: {error.error}")
                                    for error in summary.partial_files:
                                        st.warning(f"Partial {error.source_file}: {error.error}")
                            if st.session_state["text_input"].strip():
                                extracted.extend(pipeline.extract_text(st.session_state["text_input"]))

                    st.session_state["records"] = extracted
                    st.session_state["agent_reports"] = agent_reports
                    st.success(f"Extracted {len(extracted)} occurrence records.")
                except Exception as exc:
                    st.error(f"Extraction failed: {exc}")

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
