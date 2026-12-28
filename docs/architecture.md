# Architecture

OccSift follows a first-principles separation between **deterministic geometry** and **contextual language reasoning**:

- **Coordinate extraction is deterministic parsing.** Regular expressions and strict DMS/DDM/DD validators locate and convert every printed coordinate pair without spending LLM tokens.
- **Species–coordinate attribution is contextual reasoning.** An LLM decides whether a coordinate pair represents a focal occurrence record (vs. host, comparative museum material, distribution range, or reference) and links it to verbatim scientific names and localities.
- **Every linked record is span-grounded.** Extracted names and localities must match verbatim text in the source excerpts; ambiguous or ungrounded points are routed to human review rather than hallucinated.

## Package Layout (`src/occsift/`)

| Module / Subpackage | Responsibility |
|---|---|
| `cli.py` | Typer CLI entry point (`occsift`) |
| `config.py` | YAML/env configuration and cloud/local LLM provider presets |
| `schemas.py` | Pydantic data models (`ParsedDocument`, `OccurrenceRecord`, `EvidenceGraph`, etc.) |
| `agents/` | Flagship coordinate-anchored `PointAgent` (`point_agent.py`) and document audit (`document_audit.py`) |
| `parsers/` | Format parsers for PDF/JATS XML/DOCX/MD/TXT (`document.py`), MinerU OCR (`mineru.py`), and ecological spreadsheets (`tabular.py`) |
| `geo/` | Deterministic coordinate scanning/parsing (`coords.py`) and optional offline CSV gazetteer lookup (`geocoder.py`) |
| `llm/` | Unified protocol adapter (`clients.py`), base interface (`base.py`), and extraction prompts (`prompts.py`) |
| `postprocess/` | GBIF Backbone taxonomic resolution (`taxonomy.py`), duplicate consolidation (`merging.py`), quality checks (`qc.py`), and Darwin Core CSV / JSON / GeoJSON export (`export.py`) |
| `evaluation/` | Spatial/taxonomic evaluation metrics (`metrics.py`) and multi-config `PointAgent` benchmarking (`benchmark.py`) |
| `ui/` | Optional Streamlit `PointAgent` extraction, local map visualization, and HITL review workbench (`app.py`) |

## `PointAgent` Workflow

1. **Parse & Structure** (`occsift.parsers.document`): Extract text blocks, tables, and hierarchical ancestor heading breadcrumbs from PDF (PyMuPDF or optional MinerU OCR), JATS XML, DOCX, Markdown, or TXT.
2. **Coordinate Anchor Scan** (`occsift.geo.coords`): Deterministically scan every printed coordinate pair (`DD`, `DDM`, `DMS`, Unicode minus, Chinese hemispheres, and Chinese labeled `纬度/经度` pairs). Papers with zero printed coordinate pairs exit immediately with **0 LLM calls and 0 tokens**.
3. **Bounded Evidence Reads** (`occsift.agents.point_agent`): Batch coordinate anchors with their local excerpt and heading breadcrumbs. Supports both Latin scientific names (preferred) and verbatim pure-Chinese species names when no Latin name appears. When evidence is missing, the agent may issue bounded read-only actions (`previous`, `next`, `heading`, `material`, `search`).
4. **Role Filtering & Grounding Verification**: Separate focal study occurrences from `historical`, `range`, `host`, `background`, and `reference` mentions. Reject ungrounded scientific names or malformed decisions and route uncertain points to the `review` queue.
5. **Post-Processing, Local Visualization & Export**: Optionally resolve Latin names against the GBIF Backbone API, run QC checks, preview points locally in Streamlit (`st.map`, zero external map APIs), and emit Darwin Core CSV, GeoJSON, and JSON alongside a full `points.json` audit ledger.

## Tabular Survey Mode

For structured ecological survey spreadsheets (`.xlsx`, `.xls`, `.csv`), `occsift.parsers.tabular` parses records deterministically (**0 LLM tokens**), validates WGS84 coordinates, applies QC flags, and exports the exact same Darwin Core CSV / GeoJSON / JSON schemas.
