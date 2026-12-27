# Inter-Annotator Agreement (IAA) Report — `oa_corpus_100/final_blind_20_b`

- **Date:** 2026-12-27 | **Status:** `dual_subagent_adjudicated_pending_human_signoff`
- **Leak-Free Guarantee:** Pre-registered in `splits.json` (`final_blind_20_b`, commit `1f06ed5`) BEFORE any Phase 2c `src/` edit (`af827cb`), and NEVER inspected prior to freezing `af827cb`.

> **MEE Scientific Integrity Caveat:** Annotator E and Annotator F are independent, blind, read-only AI subagents. Agreement confirms protocol clarity and deterministic XML grounding, **but does not replace independent human-expert verification**.

## Raw Overall & Per-Stratum IAA (Before Adjudication)

| Stratum | Papers | A | B | TP | Precision | Recall | F1 | Jaccard |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `01_plants` | 4 | 11 | 13 | 10 | 0.909 | 0.769 | 0.833 | 0.714 |
| `02_fungi_lichens` | 4 | 46 | 46 | 46 | 1.000 | 1.000 | 1.000 | 1.000 |
| `03_invertebrates` | 5 | 49 | 43 | 43 | 0.878 | 1.000 | 0.935 | 0.878 |
| `04_vertebrates` | 4 | 78 | 78 | 77 | 0.987 | 0.987 | 0.987 | 0.975 |
| `06_negative_controls` | 3 | 0 | 0 | 0 | 1.000 | 1.000 | 1.000 | 1.000 |
| **Overall** | **20** | **184** | **180** | **176** | **0.957** | **0.978** | **0.967** | **0.936** |

## By Journal / Publisher

| Journal | Papers | A | B | TP | F1 |
|---|---:|---:|---:|---:|---:|
| Biodiversity Data Journal | 4 | 0 | 1 | 0 | 0.000 |
| MycoKeys | 4 | 46 | 46 | 46 | 1.000 |
| PLOS One | 2 | 0 | 0 | 0 | 1.000 |
| PhytoKeys | 2 | 11 | 12 | 10 | 0.870 |
| Scientific Reports | 1 | 0 | 0 | 0 | 1.000 |
| ZooKeys | 7 | 127 | 121 | 120 | 0.968 |

## Per-Paper Summary

| paper_id | stratum | journal | A | B | GT | excl | scanned_pts | tables | A/B F1 |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|
| `01_plants_pmc13613079_2026` | `01_plants` | Biodiversity Data Journal | 0 | 1 | 0 | 26 | 13 | 6 | 0.000 |
| `01_plants_pmc13717478_2026` | `01_plants` | Biodiversity Data Journal | 0 | 0 | 0 | 39 | 5 | 6 | 1.000 |
| `01_plants_pmc13740955_2026` | `01_plants` | PhytoKeys | 2 | 2 | 2 | 0 | 2 | 2 | 1.000 |
| `01_plants_pmc13782979_2026` | `01_plants` | PhytoKeys | 9 | 10 | 9 | 10 | 13 | 3 | 0.842 |
| `02_fungi_lichens_pmc13782982_2026` | `02_fungi_lichens` | MycoKeys | 3 | 3 | 3 | 1 | 7 | 2 | 1.000 |
| `02_fungi_lichens_pmc13797744_2026` | `02_fungi_lichens` | MycoKeys | 5 | 5 | 5 | 0 | 6 | 0 | 1.000 |
| `02_fungi_lichens_pmc13809982_2026` | `02_fungi_lichens` | MycoKeys | 3 | 3 | 3 | 0 | 3 | 4 | 1.000 |
| `02_fungi_lichens_pmc13839291_2026` | `02_fungi_lichens` | MycoKeys | 35 | 35 | 35 | 0 | 34 | 2 | 1.000 |
| `03_invertebrates_pmc13109734_2026` | `03_invertebrates` | Biodiversity Data Journal | 0 | 0 | 0 | 16 | 9 | 2 | 1.000 |
| `03_invertebrates_pmc13421427_2026` | `03_invertebrates` | Biodiversity Data Journal | 0 | 0 | 0 | 23 | 11 | 2 | 1.000 |
| `03_invertebrates_pmc13778582_2026` | `03_invertebrates` | ZooKeys | 15 | 9 | 15 | 2 | 12 | 1 | 0.750 |
| `03_invertebrates_pmc13782980_2026` | `03_invertebrates` | ZooKeys | 22 | 22 | 22 | 0 | 34 | 0 | 1.000 |
| `03_invertebrates_pmc13812795_2026` | `03_invertebrates` | ZooKeys | 12 | 12 | 12 | 1 | 12 | 1 | 1.000 |
| `04_vertebrates_pmc13570258_2026` | `04_vertebrates` | ZooKeys | 5 | 5 | 5 | 2 | 6 | 5 | 1.000 |
| `04_vertebrates_pmc13589301_2026` | `04_vertebrates` | ZooKeys | 2 | 2 | 2 | 0 | 2 | 1 | 1.000 |
| `04_vertebrates_pmc13650591_2026` | `04_vertebrates` | ZooKeys | 39 | 39 | 39 | 0 | 40 | 14 | 0.974 |
| `04_vertebrates_pmc13723010_2026` | `04_vertebrates` | ZooKeys | 32 | 32 | 32 | 0 | 35 | 2 | 1.000 |
| `06_negative_controls_pmc13578431_2026` | `06_negative_controls` | Scientific Reports | 0 | 0 | 0 | 0 | 0 | 6 | 1.000 |
| `06_negative_controls_pmc13851063_2026` | `06_negative_controls` | PLOS One | 0 | 0 | 0 | 0 | 0 | 14 | 1.000 |
| `06_negative_controls_pmc13885639_2026` | `06_negative_controls` | PLOS One | 0 | 0 | 0 | 0 | 0 | 2 | 1.000 |

Substantive disagreements adjudicated via raw XML: `4` | minor `verbatimLocality` phrasing diffs: `63` | `excluded_coordinates` logging diffs: `106`.
