# `multilingual_pdf`

Four CC-BY 4.0 peer-reviewed PDFs in English and Spanish with **57** AI-assisted source-audited occurrence records (`distance_threshold_km = 1.0`).

| `paper_id` | Taxon | Language | Pages | GT Rows | DOI |
|---|---|---|---:|---:|---|
| `en_insects_megachilidae_nakhchivan_2025` | Bees (Hymenoptera) | en | 20 | 24 | `10.3897/zookeys.1262.173271` |
| `en_insects_melandryidae_leigong_2025` | Beetles (Coleoptera) | en | 17 | 21 | `10.3897/zookeys.1261.172411` |
| `en_isopods_brazil_caves_2024` | Isopods (Isopoda) | en | 20 | 6 | `10.5852/ejt.2024.921.2421` |
| `es_scorpions_centruroides_2025` | Scorpions (Arachnida) | es | 60 | 6 | `10.25085/resa.840409` |

Raw PDFs live under `documents/` (local-only, gitignored). Verify checksums and CSV integrity with:

```bash
python scripts/verify_benchmarks.py --target multilingual_pdf
```
