# OccSift

OccSift extracts **species occurrence records** from scientific literature and survey tables. It keeps the original text and location of the evidence so a reviewer can check which species belongs at each site.

For literature, a local parser finds printed coordinate pairs. One agent reads nearby text, headings and table cells to identify the focal taxa. It can request more context within a fixed budget. Each candidate ends up linked, excluded or queued for review. With no coordinate candidates the agent makes no model calls.

## Open the workbench

From the project root in a Python 3.10+ environment, install the interface and local map tools.

```sh
python -m pip install -e ".[ui,spatial]"
occsift ui
```

Open [127.0.0.1:8501](http://127.0.0.1:8501). Choose **中文** or **English** in the sidebar. Try **Scan locally** on [the English example](examples/sample_paper_en.txt) without a model key, or import prior JSON results in **Review**. Download edits before replacing a batch. See the [workbench guide](docs/configuration.md#workbench) and [空间核查说明](docs/spatial.md).

![OccSift workbench showing source upload, text entry, local scan and model settings](docs/workbench.png)

## Try it locally

In an activated Python 3.10+ environment, run the following commands from the repository root.

```sh
python -m pip install -e .
occsift points examples/sample_paper_en.txt examples/sample_paper_zh.txt --scan-only -o output/scan
```

The English example has four coordinate mentions and the Chinese example has two. Open `output/scan/sample_paper_en/scan.json` to inspect the text, coordinates and document audit. A scan returns candidates with status `pending`. It does not create species records.

## Extract and review

Copy [.env.example](.env.example) to `.env` if you need a new local configuration. Choose a provider with `occsift providers` and set its key. The default provider is `air-outer`. See [configuration](docs/configuration.md) for other providers, local inference and OCR.

```sh
occsift points examples/sample_paper_en.txt -o output/linked
occsift points data/raw/tables -o data/outputs/survey
```

Use the second command after adding your own survey spreadsheet. Tables with supported columns are processed locally without an LLM. Literature inputs can be PDF, JATS XML, DOCX, Markdown or text. A cloud model receives excerpts. Enabling MinerU sends PDFs to its OCR service on a cache miss.

| Output under each document's name | What to check |
| --- | --- |
| `scan.json` | Local literature scan, coordinate candidates and coverage gaps |
| `points.json` | Agent decisions, requests for additional context, review reasons and usage |
| `occurrences.json` | Extracted records, evidence spans and quality flags |
| `occurrences_dwc.csv` and `occurrences.geojson` | Darwin Core fields and mapped points for analysis |

## Check the map after extraction

Use the optional [spatial checks](docs/spatial.md) on one saved run. The first command below installs the GIS dependencies. The second caches public reference layers and writes a local interactive map, CSV, GeoJSON and summary.

```sh
python -m pip install -e ".[spatial]"
occsift spatial output/linked --download --relief -o output/spatial
```

Open `output/spatial/map.html` in a browser. Cached runs work offline without `--download`. The map separates exported occurrences from unresolved candidates. Flags never change the original coordinates, approval status or agent decisions.

## Working on OccSift

| Directory | Purpose |
| --- | --- |
| [src/occsift](src/occsift/) | Parsers, coordinate handling, PointAgent, quality checks, exporters, evaluation, CLI and UI |
| [examples](examples/) · [configs](configs/) | Small examples and configuration templates |
| [data](data/README.md) | Local source documents, spreadsheets and extraction outputs |
| [benchmarks](benchmarks/README.md) | Annotated datasets, review records and saved evaluation results |
| [scripts](scripts/README.md) | Corpus preparation, evaluation, arete comparison and annotation tools |
| [tests](tests/) | Offline regression tests |

Read the [architecture](docs/architecture.md), [evaluation notes](docs/benchmarks.md) and [development instructions](CONTRIBUTING.md). Source code is available under the [MIT license](LICENSE). See [CITATION.cff](CITATION.cff) for software citation and [dataset attribution](docs/benchmarks.md#third-party-attribution) for external materials.
