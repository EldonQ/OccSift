# Inter-Annotator Agreement (IAA) Report — `oa_corpus_100/final_blind_20`

- **Date:** 2026-12-27 | **Status:** `dual_subagent_adjudicated_pending_human_signoff`
- **Leak-Free Guarantee:** All 20 papers were pre-registered in `splits.json` (`final_blind_20`, commit `53d7ca5`) BEFORE any Phase 2b code edit (`5bf5736`), and NEVER inspected prior to freezing `5bf5736`. Both blind subagents annotated the raw XMLs BEFORE any predictions were scored.

> **MEE Scientific Integrity Caveat:** Annotator C and Annotator D are independent, blind, read-only AI subagents. Agreement confirms protocol clarity and deterministic XML grounding, **but does not replace independent human-expert verification**. Complete spot-check sign-off in `human_spotcheck_packet_blind_20.xlsx` and run `tools/apply_human_signoff.py --apply`.

## Raw Overall & Per-Stratum IAA (Before Adjudication)

| Stratum | Papers | A | B | TP | Precision | Recall | F1 | Jaccard |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `01_plants` | 3 | 44 | 44 | 44 | 1.000 | 1.000 | 1.000 | 1.000 |
| `02_fungi_lichens` | 5 | 61 | 61 | 61 | 1.000 | 1.000 | 1.000 | 1.000 |
| `03_invertebrates` | 4 | 18 | 18 | 18 | 1.000 | 1.000 | 1.000 | 1.000 |
| `04_vertebrates` | 3 | 15 | 18 | 15 | 1.000 | 0.833 | 0.909 | 0.833 |
| `05_marine_ecological_surveys` | 1 | 0 | 0 | 0 | 1.000 | 1.000 | 1.000 | 1.000 |
| `06_negative_controls` | 4 | 0 | 0 | 0 | 1.000 | 1.000 | 1.000 | 1.000 |
| **Overall** | **20** | **138** | **141** | **138** | **1.000** | **0.979** | **0.989** | **0.979** |

## By Journal / Publisher

| Journal | Papers | A | B | TP | F1 |
|---|---:|---:|---:|---:|---:|
| Biodiversity Data Journal | 4 | 20 | 20 | 20 | 1.000 |
| Journal of Fungi | 3 | 52 | 52 | 52 | 1.000 |
| MycoKeys | 2 | 9 | 9 | 9 | 1.000 |
| PLOS One | 2 | 0 | 0 | 0 | 1.000 |
| PhytoKeys | 2 | 24 | 24 | 24 | 1.000 |
| Scientific Reports | 2 | 0 | 0 | 0 | 1.000 |
| ZooKeys | 5 | 33 | 36 | 33 | 0.957 |

## Per-Paper Summary

| paper_id | stratum | journal | A | B | GT | excl | scanned_pts | tables | A/B F1 |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|
| `01_plants_pmc13531027_2026` | `01_plants` | Biodiversity Data Journal | 20 | 20 | 20 | 0 | 2 | 1 | 1.000 |
| `01_plants_pmc13717488_2026` | `01_plants` | PhytoKeys | 12 | 12 | 12 | 4 | 17 | 2 | 1.000 |
| `01_plants_pmc13768834_2026` | `01_plants` | PhytoKeys | 12 | 12 | 12 | 0 | 12 | 2 | 1.000 |
| `02_fungi_lichens_pmc13413039_2026` | `02_fungi_lichens` | Journal of Fungi | 7 | 7 | 7 | 0 | 8 | 8 | 1.000 |
| `02_fungi_lichens_pmc13514304_2026` | `02_fungi_lichens` | Journal of Fungi | 22 | 22 | 22 | 0 | 22 | 1 | 1.000 |
| `02_fungi_lichens_pmc13793903_2026` | `02_fungi_lichens` | MycoKeys | 3 | 3 | 3 | 1 | 3 | 1 | 1.000 |
| `02_fungi_lichens_pmc13793904_2026` | `02_fungi_lichens` | MycoKeys | 6 | 6 | 6 | 0 | 7 | 1 | 1.000 |
| `02_fungi_lichens_pmc13804203_2026` | `02_fungi_lichens` | Journal of Fungi | 23 | 23 | 23 | 1 | 24 | 3 | 1.000 |
| `03_invertebrates_pmc13135201_2026` | `03_invertebrates` | Biodiversity Data Journal | 0 | 0 | 0 | 18 | 17 | 4 | 1.000 |
| `03_invertebrates_pmc13153808_2026` | `03_invertebrates` | Biodiversity Data Journal | 0 | 0 | 0 | 4 | 4 | 2 | 1.000 |
| `03_invertebrates_pmc13774968_2026` | `03_invertebrates` | ZooKeys | 2 | 2 | 2 | 0 | 2 | 0 | 1.000 |
| `03_invertebrates_pmc13815776_2026` | `03_invertebrates` | ZooKeys | 16 | 16 | 16 | 1 | 25 | 1 | 1.000 |
| `04_vertebrates_pmc13601919_2026` | `04_vertebrates` | ZooKeys | 11 | 14 | 11 | 3 | 14 | 3 | 0.880 |
| `04_vertebrates_pmc13662635_2026` | `04_vertebrates` | ZooKeys | 3 | 3 | 3 | 0 | 3 | 3 | 1.000 |
| `04_vertebrates_pmc13717490_2026` | `04_vertebrates` | ZooKeys | 1 | 1 | 1 | 0 | 2 | 3 | 1.000 |
| `05_marine_ecological_surveys_pmc13379711_2026` | `05_marine_ecological_surveys` | Biodiversity Data Journal | 0 | 0 | 0 | 2 | 34 | 5 | 1.000 |
| `06_negative_controls_pmc13572422_2026` | `06_negative_controls` | Scientific Reports | 0 | 0 | 0 | 0 | 0 | 5 | 1.000 |
| `06_negative_controls_pmc13578280_2026` | `06_negative_controls` | Scientific Reports | 0 | 0 | 0 | 0 | 0 | 3 | 1.000 |
| `06_negative_controls_pmc13872945_2026` | `06_negative_controls` | PLOS One | 0 | 0 | 0 | 0 | 0 | 5 | 1.000 |
| `06_negative_controls_pmc13880822_2026` | `06_negative_controls` | PLOS One | 0 | 0 | 0 | 0 | 0 | 7 | 1.000 |

Substantive disagreements adjudicated via raw XML: `1` | minor `verbatimLocality` phrasing diffs: `93` | `excluded_coordinates` logging diffs: `3`.
