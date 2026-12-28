# `oa_corpus_100`

100 held-out, deduplicated **CC-BY 4.0** full-text JATS XML papers from Europe PMC across 6 strata (`01_plants`, `02_fungi_lichens`, `03_invertebrates`, `04_vertebrates`, `05_marine_ecological_surveys`, `06_negative_controls`) and 8 peer-reviewed journals (`876` scanned coordinate mentions, `319` tables, zero DOI/PMCID overlap with `multilingual_pdf` or `oa_expanded`).

Raw XMLs live under `documents/` (gitignored).

## Splits (`splits/`)

| Split | Papers | Audited GT | Notes |
|---|---:|---:|---|
| `val_20` | 20 | 67 | Validation split (4 negative controls) |
| `test_20` | 20 | 93 | Diagnostic/test split (4 negative controls) |
| `blind_a_20` | 20 | 138 | Blind holdout #1 (4 negative controls) |
| `blind_b_20` | 20 | 183 | Strictly leak-free blind holdout #2 (3 negative controls) |

All 4 splits carry `triple_ai_audited_no_human_signoff` (`human_signoff_completed: false`); see [docs/benchmarks.md](../../../docs/benchmarks.md). Twelve papers remain untouched in `splits.json["remaining_pool"]`.

## Verification

```bash
python scripts/build_oa_corpus.py --verify
python scripts/verify_benchmarks.py --target oa_splits
```
