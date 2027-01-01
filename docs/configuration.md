# Configuration

OccSift reads environment variables, a local `.env` file, an optional YAML file (`--config occsift.yaml`) and CLI flags. Explicit CLI options override file settings.

## Workbench

Run `occsift ui` after installing `python -m pip install -e ".[ui,spatial]"`. Use `occsift ui --port 8502` if port 8501 is busy. The server listens on the loopback address. The sidebar controls the session independently of the CLI YAML file. The language follows the browser on first load and can be changed in the sidebar. The interactive map uses Chinese labels.

| Tab | How to use it |
| --- | --- |
| Extract · 数据提取 | Upload documents, paste text or combine both. **Scan locally** skips the model, MinerU and GBIF. Recognized survey tables produce records directly. **Run Extraction** sends literature excerpts to the selected model. Cloud OCR can upload PDFs and GBIF can receive names when enabled. |
| Review · 点位复核 | Import matching `occurrences.json` and `points.json`, or a saved `scan.json` or `points_ledger.json`. Select the files together. Each import replaces the current batch. Check the quote before approving a row. Supply a name and merge checked candidates before changing the status filter. |
| Spatial checks · 空间核查 | Check the current records and unresolved review candidates. Download missing Natural Earth layers on the first run. Rebuild the map after editing. The map includes source excerpts and exact coordinates. |
| Export & evaluate · 导出与评估 | Download full JSON for future review. Use the approval filter to restrict record exports and scoring. GeoJSON skips missing or out-of-range coordinates. The original ledger remains available separately, even for a scan with zero records. |

Edits are held in the browser session. Save both the records and the original ledger before refreshing or starting a new batch. Changing a name clears any previous taxonomy match. Changing a coordinate clears the old uncertainty estimate. Evidence quotes and initial QC columns are read-only. The decorative header uses a simplified [Natural Earth land layer](https://www.naturalearthdata.com/downloads/10m-physical-vectors/10m-land/).

## Environment Variables

Copy `.env.example` to `.env` and fill in only the provider(s) you use:

```bash
cp .env.example .env
```

Never commit `.env` to version control.

## Supported LLM Providers

List all built-in presets at any time with:

```bash
occsift providers
```

| Provider | Protocol | Environment Key | Notes |
|---|---|---|---|
| `air-outer` | OpenAI-compatible | `AIR_OUTER_API_KEY`, `AIR_OUTER_MODEL` | **Default** Step endpoint (`step-canvas-internal`) |
| `openai` | OpenAI-compatible | `OPENAI_API_KEY` | OpenAI official API |
| `deepseek` | OpenAI-compatible | `DEEPSEEK_API_KEY` | DeepSeek API |
| `anthropic` | Anthropic Messages | `ANTHROPIC_API_KEY` | Claude models |
| `gemini` | OpenAI-compatible | `GEMINI_API_KEY` | Google Gemini endpoint |
| `openrouter` | OpenAI-compatible | `OPENROUTER_API_KEY` | Multi-model router |
| `qwen` | OpenAI-compatible | `DASHSCOPE_API_KEY` | Alibaba DashScope |
| `qianwenai` / `qianwenai-plan` | OpenAI-compatible | `QIANWENAI_API_KEY` | Qianwen AI platform |
| `ollama` / `vllm` / `lmstudio` | OpenAI-compatible | *(none)* | Local inference servers |
| `custom` | OpenAI-compatible | `OCCSIFT_API_KEY` | Custom `--base-url` and `--model` |

Verify connectivity and credentials with:

```bash
occsift doctor
# or check another preset:
occsift doctor --provider openai
```

## YAML Configuration

Copy the template and customize as needed:

```bash
cp configs/occsift.example.yaml occsift.yaml
occsift points paper.xml --config occsift.yaml -o output/points
```

Key sections in `configs/occsift.example.yaml`:

- `llm`: provider preset, model name, temperature, `reasoning_effort`, token limit, timeout, and retry count.
- `mineru`: optional cloud OCR/layout parsing for scanned PDFs (`MINERU_API_KEY`). Local PyMuPDF parsing is the default. Set `bypass_proxy: true` to connect directly without system proxy variables (useful if your proxy drops TLS to `cdn-mineru.openxlab.org.cn`).
- `geocoding` configures optional offline CSV gazetteer lookup (`provider: "gazetteer"`). The [spatial map](spatial.md) uses local reference files, independently of geocoding.
- `taxonomy`: optional live GBIF Backbone matching.
- `qc`: minimum grounding score, coordinate mismatch tolerance, and spatial outlier MAD threshold.

## Runtime Caches

The CLI and example YAML both reuse `.occsift_mineru_cache/` for parsed PDFs. Removing it can require a fresh upload and OCR run. The CLI uses `.occsift_taxon_cache.json` and `.occsift_geocache.json` by default. The YAML template places these two JSON files under `.cache/`. All these paths are ignored by Git.
