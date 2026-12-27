# Inter-Annotator Agreement (IAA) Report — `oa_corpus_100/gold_20`

- **Date:** 2026-12-25 | **Status:** `dual_subagent_adjudicated_pending_human_signoff`
- **Leak-Free Guarantee:** All 20 papers are strictly held out from `clean_final_v1` / `oa_expanded_v1`, and **both blind subagents completed annotation BEFORE any `occsift` model prediction was executed**.

> **MEE Scientific Integrity Caveat:** Annotator A and Annotator B are independent, blind, read-only AI subagents. Exact agreement (`F1 = 1.000`, `Jaccard = 1.000`) confirms protocol clarity and deterministic XML grounding, **but does not replace independent human-expert verification** (dual agents from the same model family can share systematic blind spots). Complete spot-check sign-off in `human_spotcheck_packet_20.xlsx` before claiming human-verified labels in a published manuscript.

## Overall & Per-Stratum IAA

| Stratum | Papers | A | B | TP | Precision | Recall | F1 | Jaccard |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `01_plants` | 3 | 13 | 13 | 13 | 1.000 | 1.000 | 1.000 | 1.000 |
| `02_fungi_lichens` | 4 | 22 | 22 | 22 | 1.000 | 1.000 | 1.000 | 1.000 |
| `03_invertebrates` | 3 | 9 | 9 | 9 | 1.000 | 1.000 | 1.000 | 1.000 |
| `04_vertebrates` | 3 | 19 | 19 | 19 | 1.000 | 1.000 | 1.000 | 1.000 |
| `05_marine_ecological_surveys` | 3 | 8 | 8 | 8 | 1.000 | 1.000 | 1.000 | 1.000 |
| `06_negative_controls` | 4 | 0 | 0 | 0 | 1.000 | 1.000 | 1.000 | 1.000 |
| **Overall** | **20** | **71** | **71** | **71** | **1.000** | **1.000** | **1.000** | **1.000** |

## By Journal / Publisher

| Journal | Papers | A | B | TP | F1 |
|---|---:|---:|---:|---:|---:|
| Biodiversity Data Journal | 5 | 12 | 12 | 12 | 1.000 |
| Journal of Fungi | 2 | 12 | 12 | 12 | 1.000 |
| MycoKeys | 2 | 10 | 10 | 10 | 1.000 |
| PLOS One | 2 | 0 | 0 | 0 | 1.000 |
| PeerJ | 1 | 15 | 15 | 15 | 1.000 |
| PhytoKeys | 2 | 12 | 12 | 12 | 1.000 |
| Scientific Reports | 2 | 0 | 0 | 0 | 1.000 |
| ZooKeys | 4 | 10 | 10 | 10 | 1.000 |

## Per-Paper Summary

| paper_id | stratum | journal | GT | excl | scanned_pts | tables | A/B F1 |
|---|---|---|---:|---:|---:|---:|---:|
| `01_plants_pmc13871199_2026` | `01_plants` | PhytoKeys | 7 | 1 | 8 | 3 | 1.000 |
| `01_plants_pmc13717514_2026` | `01_plants` | PhytoKeys | 5 | 0 | 5 | 3 | 1.000 |
| `01_plants_pmc13782977_2026` | `01_plants` | Biodiversity Data Journal | 1 | 3 | 4 | 2 | 1.000 |
| `02_fungi_lichens_pmc13839321_2026` | `02_fungi_lichens` | MycoKeys | 3 | 2 | 6 | 1 | 1.000 |
| `02_fungi_lichens_pmc13834930_2026` | `02_fungi_lichens` | MycoKeys | 7 | 1 | 8 | 0 | 1.000 |
| `02_fungi_lichens_pmc13804337_2026` | `02_fungi_lichens` | Journal of Fungi | 8 | 0 | 8 | 0 | 1.000 |
| `02_fungi_lichens_pmc13515007_2026` | `02_fungi_lichens` | Journal of Fungi | 4 | 1 | 5 | 1 | 1.000 |
| `03_invertebrates_pmc13875049_2026` | `03_invertebrates` | ZooKeys | 2 | 1 | 3 | 0 | 1.000 |
| `03_invertebrates_pmc13740958_2026` | `03_invertebrates` | ZooKeys | 4 | 0 | 4 | 1 | 1.000 |
| `03_invertebrates_pmc13421426_2026` | `03_invertebrates` | Biodiversity Data Journal | 3 | 0 | 3 | 2 | 1.000 |
| `04_vertebrates_pmc13755816_2026` | `04_vertebrates` | ZooKeys | 3 | 1 | 4 | 3 | 1.000 |
| `04_vertebrates_pmc13749064_2026` | `04_vertebrates` | ZooKeys | 1 | 5 | 6 | 4 | 1.000 |
| `04_vertebrates_pmc13526328_2026` | `04_vertebrates` | PeerJ | 15 | 1 | 16 | 1 | 1.000 |
| `05_marine_ecological_surveys_pmc13782978_2026` | `05_marine_ecological_surveys` | Biodiversity Data Journal | 2 | 2 | 4 | 2 | 1.000 |
| `05_marine_ecological_surveys_pmc13397064_2026` | `05_marine_ecological_surveys` | Biodiversity Data Journal | 2 | 10 | 10 | 2 | 1.000 |
| `05_marine_ecological_surveys_pmc13202218_2026` | `05_marine_ecological_surveys` | Biodiversity Data Journal | 4 | 1 | 4 | 7 | 1.000 |
| `06_negative_controls_pmc13893143_2026` | `06_negative_controls` | PLOS One | 0 | 0 | 0 | 2 | 1.000 |
| `06_negative_controls_pmc13877117_2026` | `06_negative_controls` | PLOS One | 0 | 0 | 0 | 19 | 1.000 |
| `06_negative_controls_pmc13578241_2026` | `06_negative_controls` | Scientific Reports | 0 | 0 | 0 | 17 | 1.000 |
| `06_negative_controls_pmc13578756_2026` | `06_negative_controls` | Scientific Reports | 0 | 0 | 0 | 18 | 1.000 |

Minor non-substantive differences: `46` `verbatimLocality` phrasing diffs, `1` `excluded_coordinates` logging diffs (all species & coordinates match 71/71 exactly).
