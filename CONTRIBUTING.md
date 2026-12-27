# Contributing to OccSift

Thank you for helping improve OccSift!

## Development Setup

```bash
python -m pip install -e ".[dev,ui]"
cp .env.example .env   # add your own API key(s); never commit .env
```

## Running Tests & Checks

```bash
pytest -q
python -m py_compile src/occsift/ui/app.py
```

If you have local benchmark corpora installed under `benchmarks/*/documents/`, you can also verify corpus integrity and ground truth:

```bash
python tools/corpus/build_oa_corpus_100.py --verify
python tools/verify/verify_oa_ground_truth.py
python tools/verify/verify_gold_20.py
python tools/verify/verify_final_test_20.py
python tools/verify/verify_final_blind_20.py
python tools/verify/verify_final_blind_20_b.py
```

## Repository Hygiene

- **Never commit** `.env` files, API keys, raw publisher PDFs/XMLs (`benchmarks/*/documents/`), local caches (`.occsift_*_cache*`), or large raw run outputs (`benchmarks/runs/`).
- Place curated, compact evaluation summaries under `benchmarks/reports/`.
- Keep scripts in the appropriate `tools/` subfolder (`corpus/`, `verify/`, `eval/`, or `baselines/`).
- Update `CHANGELOG.md` and relevant benchmark documentation alongside code or dataset changes.
- Preserve honest ground-truth provenance: never mark AI-audited annotations as `human_verified`.
