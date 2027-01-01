# Changelog

## [Unreleased]

- Redesigned the bilingual Streamlit workbench for local scans, extraction, evidence review, spatial checks and filtered exports. Added multi-document JSON import and preserved the original ledger when a reviewer edits records or approves candidates.
- Made cloud OCR and GBIF opt-in in the workbench. Aligned table handling with the local CLI path. Packaged the styles, header artwork and interactive map with the wheel.
- Fixed coordinate parsing when seconds use a single prime. Guarded CLI batches against duplicate output names and retries against stale partial results.
- Added optional `occsift spatial` checks for saved exports, with separate review candidates, reference geography, within-paper distances and a portable map. See [spatial checks](docs/spatial.md) for assumptions and replay instructions.
- Separated extraction and benchmark assets from manuscript figures and downstream analyses. Moved evaluators to `scripts/eval/` and annotation tools to `scripts/review/`. See [script commands](scripts/README.md).
- Unified arete CSV parsing and paired PDF scoring. New review workbooks and generated reports are kept apart from the archived labels and scores. The example YAML uses local PDF parsing by default.

- Standardized the entire codebase, CLI, benchmarks, and Streamlit UI on **`PointAgent`** + deterministic tabular ingestion:
  - Fixed Streamlit runtime bugs (`ParsedDocument.tables` -> table block count, stale `Provider Preset` switching, `build_approved_review_records` with `page=None`, multi-file metadata, auto-populated Tab 2 review queue, Tab 3 `points_ledger.json` export, `2×2` full-width export buttons).
  - Added MinerU progress `on_event` callbacks and explicit opt-in `mineru.bypass_proxy` (`--mineru-bypass-proxy` / UI checkbox) to skip system HTTP(S) proxies when needed.
  - Added pure-Chinese species name grounding (`chinese_vernacular_only` QC flag, preferring Latin names when present and skipping GBIF lookups on non-Latin names) and Chinese labeled coordinates (`纬度：...，经度：...` / `经度...，纬度...`), plus CJK whitespace-tolerant locality grounding.
  - Removed all external map/geocoding API services (`AmapGeocoder`, `NominatimGeocoder`, `AutoRoutingGeocoder`, `AMAP_API_KEY`); kept offline `LocalGazetteerGeocoder` and local `st.map` point visualization.
  - Removed legacy chunked Standard Pipeline (`src/occsift/pipeline/`, `src/occsift/llm/prompts.py`, `occsift extract`, `occsift extract-bundle`, `ChunkingConfig`, legacy schema classes, and 9 legacy pipeline-only tests); relocated shared helpers (`strip_json_fences`, `consolidate_records`, `discover_input_files`) and unified `occsift points` for both literature and spreadsheets.

- Removed all user-facing offline demo modes and built-in sample text buttons from the Streamlit UI, CLI provider listing, config templates, and docs; defaulted online extraction across CLI, UI, and `LLMConfig` to `air-outer` (`step-canvas-internal`) with `PointAgent`.

- Reorganized the repository to open-source scientific Python conventions:
  - Structured `src/occsift/` into clean semantic subpackages (`agents/`, `parsers/`, `geo/`, `llm/`, `postprocess/`, `evaluation/`, `pipeline/`, `ui/`) with zero changes to extraction logic.
  - Streamlined repository root: moved templates to `configs/`, added `docs/` (`architecture.md`, `configuration.md`, `benchmarks.md`), and removed Windows-specific/redundant root files (`environment.json`, `requirements.lock`, `THIRD_PARTY_NOTICES.md`).
  - Reorganized `benchmarks/` into `benchmarks/datasets/` (`oa_corpus_100`, `oa_expanded`, `multilingual_pdf`, `negative_controls`, local `human_external`) and flat `benchmarks/results/` JSON summaries, removing intermediate annotation scratch files.
  - Replaced `tools/` with a streamlined `scripts/` directory including the unified `scripts/verify_benchmarks.py`.
  - Rewrote `README.md` with Mermaid workflow diagram, OS-agnostic quickstart, Python API example, and concise benchmark highlights.
- Pruned deprecated pre-`PointAgent` prototypes (`agent.py`, `study_agent.py`, `study_sources.py`, `occsift study` CLI command, obsolete `benchmarks/literature_candidates/` fixture, and 7 legacy `tools/` scripts with their obsolete tests) and consolidated 11 duplicated split scripts into parameterized CLIs.
- Renamed project from **OCCMiner** (`occminer`) to **OccSift** (`occsift`) and migrated repository to `https://github.com/EldonQ/OccSift` (preserving version `0.2.0` and full benchmark provenance).
- Completed **Phase 2c** (single-model `step-canvas-internal` evaluation, `src/` strictly frozen at `af827cb`) and independent 3rd-pass XML source audits across all 5 spot-check packets (92 papers, 519 kept GT rows, 6 raw-XML-verified rejections, 229/229 excluded verified; honest `triple_ai_audited_no_human_signoff` status).
- Completed Phase 2b (`final_blind_20`), model-matched ablation suite, heterogeneous Chinese tabular survey benchmark, live GBIF Backbone & EOO ecological impact study, and Streamlit `points.json` HITL review queue.

## [0.2.0] - 2026-12-15

- Added scope-aware extraction and benchmark tooling for species distribution data.
