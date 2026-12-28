# Changelog

## [Unreleased]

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
