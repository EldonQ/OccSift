# How OccSift turns a document into records

The unit of extraction is a species at a documented site. One coordinate mention may refer to multiple species. A coordinate in a study-area description can also belong to no occurrence at all.

## Literature

1. [Parse the document](../src/occsift/parsers/document.py) into pages, blocks, headings and tables. PDF parsing uses PyMuPDF locally. [MinerU](../src/occsift/parsers/mineru.py) is an optional cloud parser for OCR and table layout.
2. [Scan coordinates](../src/occsift/geo/coords.py) in decimal degrees, degrees and decimal minutes, or degrees, minutes and seconds. [PointAgent](../src/occsift/agents/point_agent.py) also handles tables with separate latitude and longitude columns.
3. [Audit coverage](../src/occsift/agents/document_audit.py) for missing text layers, unresolved specimen references and station tables that may need inspection. The audit flags gaps even in `--scan-only` mode.
4. PointAgent presents each candidate with nearby text and heading context. The model can ask for an adjacent block, a heading, specimen material or a search for a station code. The CLI limits work with `--max-calls`, `--max-reads` and `--batch-size`.
5. Validate proposed species and locality evidence against the source. Store accepted links, exclusions and unresolved cases in `points.json`. A matching text span alone cannot prove that the species was observed at that site. Hosts, synonyms and multi-species checklists need particular scrutiny.

## Survey spreadsheets

[Tabular extraction](../src/occsift/parsers/tabular.py) reads structured CSV, XLS and XLSX rows directly. It shares the [record schema](../src/occsift/schemas.py) and [exports](../src/occsift/postprocess/export.py) with literature extraction. It does not use PointAgent or create a literature ledger.

## Entry points

- [Spatial screening](spatial.md) consumes `occurrences.json` and optional `points.json` after extraction. It writes a separate review layer and an offline map. It has no effect on the extraction or scoring path.
- [CLI](../src/occsift/cli.py) and [review UI](../src/occsift/ui/app.py) share the extraction and spatial pipelines. [Workbench helpers](../src/occsift/ui/workspace.py) validate imports, apply human edits to copies and group records by document before mapping.
- [LLM clients](../src/occsift/llm/clients.py) implement the provider protocols. The decision prompts live with PointAgent.
- [Evaluation](../src/occsift/evaluation/) scores records against labels. Dataset-specific scripts live under [scripts/eval](../scripts/eval/).
