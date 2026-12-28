# Configuration

OccSift reads settings from environment variables (or a local `.env` file), an optional YAML config file (`--config configs/occsift.yaml`), and CLI flags. CLI flags take highest precedence.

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
- `geocoding`: optional **offline** local CSV gazetteer lookup (`provider: "gazetteer"`). No external map or geocoding APIs are used; the Streamlit UI renders extracted coordinates locally via `st.map`.
- `taxonomy`: optional live GBIF Backbone matching (cached under `.cache/taxon_cache.json`).
- `qc`: minimum grounding score, coordinate mismatch tolerance, and spatial outlier MAD threshold.

## Runtime Caches

Local caches are stored under `.cache/` (gitignored):

- `.cache/taxon_cache.json` — GBIF Backbone lookup cache
- `.cache/geocache.json` — offline gazetteer lookup cache
- `.cache/mineru/` — MinerU parsed PDF cache
