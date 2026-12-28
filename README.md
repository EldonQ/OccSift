# OccSift

**Coordinate-anchored, span-grounded species occurrence extraction from scientific literature and survey spreadsheets.**

[![CI](https://github.com/EldonQ/OccSift/actions/workflows/ci.yml/badge.svg)](https://github.com/EldonQ/OccSift/actions/workflows/ci.yml)
[![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-blue.svg)](https://www.python.org/downloads/)
[![License: MIT](https://img.shields.io/badge/license-MIT-green.svg)](LICENSE)
[![Standard: Darwin Core](https://img.shields.io/badge/standard-Darwin%20Core-teal.svg)](https://dwc.tdwg.org/)

OccSift extracts, validates, taxonomically resolves, and exports **Darwin Core** species occurrence records from PDFs, JATS XML, DOCX, Markdown, TXT, and ecological survey spreadsheets (`.xlsx` / `.xls` / `.csv`).

It separates **deterministic geometry** from **contextual language reasoning**: coordinates are parsed deterministically at zero LLM cost, while the LLM focuses strictly on attributing each printed coordinate pair to verbatim, focal species and localities—filtering out hosts, comparative museum specimens, distribution ranges, and negative-control papers.

```mermaid
flowchart LR
    A["Input<br/>PDF · JATS XML · DOCX · MD · TXT · XLSX"] --> B["Parse & Structure<br/>Heading Breadcrumbs · Tables"]
    B --> C["Deterministic Coord Scan<br/>DD · DDM · DMS (0 LLM tokens)"]
    C --> D["PointAgent<br/>Bounded Reads · Role Filtering"]
    D --> E["Grounding & QC<br/>Verbatim Span Check · GBIF Match"]
    E --> F["Outputs<br/>DwC CSV · GeoJSON · JSON · Review Queue"]
```

## Key Features

- **Zero-cost coordinate anchoring** — Deterministically detects and converts DMS, DDM, DD, Unicode-minus, and Chinese coordinate pairs. Papers without printed coordinates stop with **0 LLM calls and 0 tokens**.
- **Verbatim span grounding** — Links only scientific names and localities verified verbatim in source excerpts; uncertain mentions are routed to a human-in-the-loop (HITL) review queue instead of hallucinated.
- **Role filtering** — Distinguishes focal study collections from comparative museum material, hosts, distribution ranges, background mentions, and references.
- **Multi-provider LLM support** — Works with OpenAI, DeepSeek, Anthropic, Gemini, OpenRouter, Qwen, Qianwen AI, air-outer, or local servers (`ollama`, `vllm`, `lmstudio`), plus an offline `mock` mode.
- **Deterministic survey spreadsheets** — Parses heterogeneous `.xlsx` / `.xls` / `.csv` ecological survey tables in seconds with **0 LLM tokens**.
- **Standards-compliant exports & HITL UI** — Outputs Darwin Core CSV, GeoJSON, and JSON alongside a `points.json` audit ledger and optional Streamlit review workbench.

## Installation

```bash
git clone https://github.com/EldonQ/OccSift.git
cd OccSift

python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate

pip install -e .                   # Core CLI & Python API
pip install -e ".[ui]"             # Add optional Streamlit review workbench
pip install -e ".[dev,ui]"         # Development & test suite
```

## Quickstart

Configure any cloud or local LLM via `.env` (or skip for `--scan-only` / `mock` / spreadsheet modes):

```bash
cp .env.example .env               # Add key(s) for your provider (never commit .env)
occsift providers                  # List built-in LLM presets
occsift doctor --provider openai   # Verify credentials and endpoint connectivity
```

### CLI

```bash
# 1. Zero-cost local coordinate scan (no API key, no upload)
occsift points paper.xml --scan-only -o output/scan

# 2. Extract occurrences with PointAgent (flagship workflow)
occsift points paper.pdf --provider openai --model gpt-4o-mini --resolve-taxonomy -o output/points

# 3. Extract from ecological survey spreadsheets (deterministic, 0 LLM tokens)
occsift extract survey_data.xlsx -o output/tabular

# 4. Offline demo using bundled sample files
occsift extract examples/sample_paper_en.txt examples/sample_paper_zh.txt --provider mock -o output/demo

# 5. Launch the optional Streamlit HITL review workbench
occsift ui
```

### Python API

```python
from occsift import (
    export_darwin_core_csv,
    export_geojson,
    parse_document,
    run_point_agent,
)

# Zero-cost local coordinate scan (pass an LLM client to link species)
doc = parse_document("examples/sample_paper_en.txt")
records, report = run_point_agent(doc, llm_client=None)
print(f"Scanned {len(report['points'])} printed coordinate mention(s)")

# Export extracted records to Darwin Core CSV and GeoJSON
export_darwin_core_csv(records, "output/occurrences_dwc.csv")
export_geojson(records, "output/occurrences.geojson")
```

## Output Formats

| File | Description |
|---|---|
| `occurrences_dwc.csv` | Standardized **Darwin Core** fields (`scientificName`, `decimalLatitude`, `decimalLongitude`, `verbatimLocality`, `verbatimCoordinates`, `verbatimQuote`, `qcStatus`, etc.) |
| `occurrences.geojson` | RFC 7946 `FeatureCollection` ready for QGIS, ArcGIS, or web maps |
| `occurrences.json` | Full structured records including provenance spans, QC flags, and taxonomic metadata |
| `points.json` | Complete `PointAgent` audit ledger (`linked`, `excluded`, and `review` decisions with token accounting) |

## Benchmark Highlights

Evaluated across **120 curated CC-BY 4.0 papers** (plants, fungi, invertebrates, vertebrates, marine surveys, and negative controls) on `step-canvas-internal` (`distance_threshold_km = 1.0`). See **[docs/benchmarks.md](docs/benchmarks.md)** for full tables, ablation studies, failure taxonomy, and dataset provenance.

| Benchmark Suite | Papers | Precision | Recall | F1 | Notes |
|---|---:|---:|---:|---:|---|
| `multilingual_pdf` (EN + ES PDFs) | 4 | 1.000 | 1.000 | **1.000** | 57/57 records, 0.0 km error |
| `oa_expanded` (Cross-kingdom XML) | 12 | 0.943 | 0.868 | **0.904** | 38 GT rows, 1.000 grounding |
| `oa_corpus_100 / val_20` | 20 | 0.931 | 1.000 | **0.964** | 67 GT rows, 0.0007 km error |
| `oa_corpus_100 / blind_b_20` | 20 | 0.861 | 0.743 | **0.798** | Strictly blind, 183 GT rows |
| Negative controls (XML + PDF) | 21 | 1.000 | 1.000 | **1.000** | **0 FP, 0 LLM calls, 0 tokens** |
| Tabular ecological surveys | 4 | — | — | — | 3,877/3,877 valid WGS84, **0 tokens** |

- **95.2% fewer tokens** than the standard chunked pipeline (`20,095` vs `420,725`) with **`+0.146` F1** on 8 shared PDF/TXT files.
- **77.2% fewer tokens** than model-matched `ARETE 0.2` across English PDFs (and handles Spanish & negative controls cleanly).
- **Provenance:** XML ground-truth sets carry honest status `triple_ai_audited_no_human_signoff` (`human_signoff_completed: false`); human sign-off can be ingested via `scripts/apply_human_signoff.py`.

## Project Structure

```text
OccSift/
├── src/occsift/
│   ├── cli.py              # Typer CLI entry point (`occsift`)
│   ├── config.py           # YAML/env configuration & provider presets
│   ├── schemas.py          # Pydantic data models
│   ├── agents/             # Flagship coordinate-anchored PointAgent
│   ├── parsers/            # PDF, JATS XML, DOCX, MD/TXT, MinerU & spreadsheets
│   ├── geo/                # Deterministic coordinate parser & geocoder
│   ├── llm/                # Multi-provider cloud & local LLM adapters
│   ├── postprocess/        # GBIF Backbone resolution, QC & DwC/GeoJSON export
│   ├── evaluation/         # Metrics & multi-config benchmarking
│   ├── pipeline/           # Standard chunked pipeline & provenance graph
│   └── ui/                 # Optional Streamlit HITL review workbench
├── configs/                # Configuration & multi-model matrix templates
├── docs/                   # Architecture, configuration & benchmark docs
├── benchmarks/
│   ├── datasets/           # 120-paper benchmark datasets & ground truth
│   └── results/            # Tracked milestone JSON summaries
├── scripts/                # Verification, corpus, evaluation & baseline scripts
├── examples/               # Sample EN/ZH literature & ground truth
└── tests/                  # Offline pytest regression suite
```

## Documentation

- [Architecture](docs/architecture.md) — First-principles design, package layout, and `PointAgent` workflow
- [Configuration](docs/configuration.md) — LLM providers, `.env`, YAML template, MinerU OCR, geocoding, and GBIF matching
- [Benchmarks & Verification](docs/benchmarks.md) — Full results, model-matched ablations, audit summary, and third-party attribution
- [Contributing](CONTRIBUTING.md) · [Changelog](CHANGELOG.md)

## Citation

If you use OccSift in your research, please cite it using [CITATION.cff](CITATION.cff):

```bibtex
@software{occsift2026,
  title   = {OccSift: Coordinate-anchored species occurrence extraction from scientific literature},
  author  = {{OccSift Contributors}},
  version = {0.2.0},
  year    = {2026},
  url     = {https://github.com/EldonQ/OccSift},
  license = {MIT}
}
```

## License

Released under the [MIT License](LICENSE). See [docs/benchmarks.md](docs/benchmarks.md#third-party-attribution) for third-party dataset and external baseline terms.
