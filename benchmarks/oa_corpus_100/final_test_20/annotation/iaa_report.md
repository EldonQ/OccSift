# Inter-Annotator Agreement (IAA) Report — `oa_corpus_100/final_test_20`

- **Date:** 2026-12-27 | **Status:** `dual_subagent_adjudicated_pending_human_signoff`
- **Leak-Free Guarantee:** All 20 papers were pre-registered in `splits.json` (`final_test_20`) and NEVER inspected before or during Phase 1 (`4d0f210`). Both blind subagents annotated the raw XMLs BEFORE any model predictions were scored.

> **MEE Scientific Integrity Caveat:** Annotator A and Annotator B are independent, blind, read-only AI subagents. Agreement confirms protocol clarity and deterministic XML grounding, **but does not replace independent human-expert verification**. Complete spot-check sign-off in `human_spotcheck_packet_final_20.xlsx` and run `tools/apply_human_signoff.py --apply`.

## Raw Overall & Per-Stratum IAA (Before Adjudication)

| Stratum | Papers | A | B | TP | Precision | Recall | F1 | Jaccard |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `01_plants` | 3 | 14 | 14 | 14 | 1.000 | 1.000 | 1.000 | 1.000 |
| `02_fungi_lichens` | 4 | 24 | 24 | 24 | 1.000 | 1.000 | 1.000 | 1.000 |
| `03_invertebrates` | 3 | 17 | 17 | 17 | 1.000 | 1.000 | 1.000 | 1.000 |
| `04_vertebrates` | 3 | 30 | 30 | 30 | 1.000 | 1.000 | 1.000 | 1.000 |
| `05_marine_ecological_surveys` | 3 | 9 | 9 | 9 | 1.000 | 1.000 | 1.000 | 1.000 |
| `06_negative_controls` | 4 | 0 | 0 | 0 | 1.000 | 1.000 | 1.000 | 1.000 |
| **Overall** | **20** | **94** | **94** | **94** | **1.000** | **1.000** | **1.000** | **1.000** |

## By Journal / Publisher

| Journal | Papers | A | B | TP | F1 |
|---|---:|---:|---:|---:|---:|
| Biodiversity Data Journal | 5 | 10 | 10 | 10 | 1.000 |
| Journal of Fungi | 2 | 12 | 12 | 12 | 1.000 |
| MycoKeys | 2 | 12 | 12 | 12 | 1.000 |
| PLOS One | 2 | 0 | 0 | 0 | 1.000 |
| PeerJ | 2 | 22 | 22 | 22 | 1.000 |
| PhytoKeys | 2 | 14 | 14 | 14 | 1.000 |
| Scientific Reports | 2 | 0 | 0 | 0 | 1.000 |
| ZooKeys | 3 | 24 | 24 | 24 | 1.000 |

## Per-Paper Summary

| paper_id | stratum | journal | A | B | GT | excl | scanned_pts | tables | A/B F1 |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|
| `01_plants_pmc13717518_2026` | `01_plants` | PhytoKeys | 2 | 2 | 2 | 0 | 2 | 1 | 1.000 |
| `01_plants_pmc13732283_2026` | `01_plants` | Biodiversity Data Journal | 0 | 0 | 0 | 8 | 7 | 4 | 1.000 |
| `01_plants_pmc13768863_2026` | `01_plants` | PhytoKeys | 12 | 12 | 12 | 0 | 12 | 0 | 1.000 |
| `02_fungi_lichens_pmc13413331_2026` | `02_fungi_lichens` | Journal of Fungi | 0 | 0 | 0 | 0 | 2 | 5 | 1.000 |
| `02_fungi_lichens_pmc13514841_2026` | `02_fungi_lichens` | Journal of Fungi | 12 | 12 | 12 | 0 | 16 | 1 | 1.000 |
| `02_fungi_lichens_pmc13782974_2026` | `02_fungi_lichens` | MycoKeys | 8 | 8 | 8 | 0 | 8 | 3 | 1.000 |
| `02_fungi_lichens_pmc13815777_2026` | `02_fungi_lichens` | MycoKeys | 4 | 4 | 4 | 0 | 4 | 1 | 1.000 |
| `03_invertebrates_pmc13491012_2026` | `03_invertebrates` | Biodiversity Data Journal | 1 | 1 | 1 | 0 | 2 | 0 | 1.000 |
| `03_invertebrates_pmc13821180_2026` | `03_invertebrates` | ZooKeys | 15 | 15 | 15 | 0 | 16 | 1 | 1.000 |
| `03_invertebrates_pmc13839319_2026` | `03_invertebrates` | ZooKeys | 1 | 1 | 1 | 0 | 2 | 0 | 1.000 |
| `04_vertebrates_pmc13239490_2026` | `04_vertebrates` | PeerJ | 6 | 6 | 6 | 0 | 6 | 11 | 1.000 |
| `04_vertebrates_pmc13283368_2026` | `04_vertebrates` | PeerJ | 16 | 16 | 16 | 0 | 18 | 1 | 1.000 |
| `04_vertebrates_pmc13839316_2026` | `04_vertebrates` | ZooKeys | 8 | 8 | 8 | 3 | 8 | 4 | 1.000 |
| `05_marine_ecological_surveys_pmc13294930_2026` | `05_marine_ecological_surveys` | Biodiversity Data Journal | 4 | 4 | 4 | 0 | 2 | 4 | 1.000 |
| `05_marine_ecological_surveys_pmc13482321_2026` | `05_marine_ecological_surveys` | Biodiversity Data Journal | 5 | 5 | 5 | 0 | 4 | 2 | 1.000 |
| `05_marine_ecological_surveys_pmc13749067_2026` | `05_marine_ecological_surveys` | Biodiversity Data Journal | 0 | 0 | 0 | 4 | 2 | 0 | 1.000 |
| `06_negative_controls_pmc13569836_2026` | `06_negative_controls` | Scientific Reports | 0 | 0 | 0 | 0 | 0 | 8 | 1.000 |
| `06_negative_controls_pmc13578247_2026` | `06_negative_controls` | Scientific Reports | 0 | 0 | 0 | 0 | 0 | 1 | 1.000 |
| `06_negative_controls_pmc13847360_2026` | `06_negative_controls` | PLOS One | 0 | 0 | 0 | 0 | 0 | 3 | 1.000 |
| `06_negative_controls_pmc13885559_2026` | `06_negative_controls` | PLOS One | 0 | 0 | 0 | 0 | 0 | 3 | 1.000 |

Substantive disagreements adjudicated via raw XML: `0` | minor `verbatimLocality` phrasing diffs: `28` | `excluded_coordinates` logging diffs: `4`.
