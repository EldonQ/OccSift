# Contributing to OccSift

Thank you for contributing to OccSift!

## Development Setup

```bash
python -m pip install -e ".[dev,ui,spatial]"
cp .env.example .env   # add your own API key(s); never commit .env
```

## Running Tests & Checks

```bash
pytest -q
python -m pip check
python -m py_compile src/occsift/ui/app.py
```

If local benchmark source files are installed under `benchmarks/datasets/*/documents/`, verify dataset integrity with:

```bash
python scripts/build_oa_corpus.py --verify
python scripts/verify_benchmarks.py
```

## Repository Hygiene

- **Never commit** `.env` files, API keys, raw publisher PDFs/XMLs (`benchmarks/datasets/*/documents/`), local caches (`.cache/`), or raw run outputs (`benchmarks/runs/`).
- Keep configuration templates in `configs/`, user documentation in `docs/`, and benchmark scripts in `scripts/`.
- Preserve honest ground-truth provenance: never mark AI-audited annotations as `human_verified`.
- Update `CHANGELOG.md` and relevant docs alongside code or dataset changes.
