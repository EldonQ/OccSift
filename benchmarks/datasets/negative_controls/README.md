# `negative_controls`

Three CC-BY 4.0 PLOS Computational Biology papers containing no explicit species occurrence records (header-only ground-truth CSVs). Any extracted occurrence record is a false positive.

| `paper_id` | Year | Pages | Expected Records |
|---|---:|---:|---:|
| `en_ensemble_ecosystem_2024` | 2024 | 29 | 0 |
| `en_gut_microbiome_2024` | 2024 | 16 | 0 |
| `en_probability_generating_2026` | 2026 | 20 | 0 |

Raw PDFs live under `documents/` (local-only, gitignored). Verify checksums with:

```bash
python scripts/verify_benchmarks.py --target negative_controls
```
