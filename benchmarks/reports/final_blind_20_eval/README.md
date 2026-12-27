# Blind Evaluation (`final_blind_20`: Frozen Phase 2b `5bf5736` → Phase 2c Diagnostic)

- **Pre-registration:** `splits.json` commit `53d7ca5` (before any Phase 2b `src/` edits).
- **Frozen blind baseline:** `oa_corpus_100_step_v3` at commit `5bf5736`.
- **Evaluation:** `distance_threshold_km = 1.0`, `deduplicate_predictions = True`.

## Headline Comparison

| Run | Papers | GT | Pred | TP | FP | FN | Precision | Recall | F1 | MeanErr (km) | Grounding | Review | Tokens |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `oa_corpus_100_step_v1` (pre-fix) | 20 | 138 | 115 | 91 | 24 | 47 | 0.791 | 0.659 | 0.719 | 0.0 | 1.0 | 10 | 37,285 |
| `oa_corpus_100_step_v2` (Phase 1 `4d0f210`) | 20 | 138 | 118 | 94 | 24 | 44 | 0.797 | 0.681 | 0.734 | 0.0 | 1.0 | 15 | 43,144 |
| `oa_corpus_100_step_v3` (frozen blind `5bf5736`) | 20 | 138 | 121 | 94 | 27 | 44 | 0.777 | 0.681 | 0.726 | 0.0 | 1.0 | 21 | 50,081 |
| **`oa_corpus_100_step_v4` (Phase 2c `af827cb`, diagnostic)** | **20** | **138** | **119** | **115** | **4** | **23** | **0.966** | **0.833** | **0.895** | **0.0** | **1.0** | **21** | **58,926** |

## By Stratum (`v4` Phase 2c `af827cb`)

| Stratum | Papers | GT | v1 F1 | v2 F1 | v3 F1 | P | R | F1 | Review |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `01_plants` | 3 | 44 | 0.667 | 0.703 | 0.703 | 0.960 | 0.545 | 0.696 | 1 |
| `02_fungi_lichens` | 5 | 61 | 0.621 | 0.621 | 0.605 | 0.967 | 0.967 | 0.967 | 0 |
| `03_invertebrates` | 4 | 18 | 0.914 | 0.944 | 0.944 | 0.944 | 0.944 | 0.944 | 19 |
| `04_vertebrates` | 3 | 15 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 1 |
| `05_marine_ecological_surveys` | 1 | 0 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 0 |
| `06_negative_controls` | 4 | 0 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 0 |

## By Journal (`v4` Phase 2c `af827cb`)

| Journal | Papers | GT | v1 F1 | v2 F1 | v3 F1 | P | R | F1 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Biodiversity Data Journal | 4 | 20 | 0.000 | 0.182 | 0.182 | 0.667 | 0.100 | 0.174 |
| Journal of Fungi | 3 | 52 | 0.551 | 0.551 | 0.535 | 0.962 | 0.962 | 0.962 |
| MycoKeys | 2 | 9 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 |
| PLOS One | 2 | 0 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 |
| PhytoKeys | 2 | 24 | 0.923 | 0.923 | 0.923 | 1.000 | 0.917 | 0.957 |
| Scientific Reports | 2 | 0 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 |
| ZooKeys | 5 | 33 | 0.954 | 0.970 | 0.970 | 0.970 | 0.970 | 0.970 |

## Per-Paper Breakdown (`v4` Phase 2c `af827cb`)

| paper_id | stratum | journal | GT | Pred | TP | FP | FN | P | R | F1 | Review | Tokens |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `01_plants_pmc13531027_2026` | `01_plants` | Biodiversity Data Journal | 20 | 3 | 2 | 1 | 18 | 0.667 | 0.100 | 0.174 | 0 | 3,277 |
| `01_plants_pmc13717488_2026` | `01_plants` | PhytoKeys | 12 | 12 | 12 | 0 | 0 | 1.000 | 1.000 | 1.000 | 0 | 9,367 |
| `01_plants_pmc13768834_2026` | `01_plants` | PhytoKeys | 12 | 10 | 10 | 0 | 2 | 1.000 | 0.833 | 0.909 | 1 | 3,450 |
| `02_fungi_lichens_pmc13413039_2026` | `02_fungi_lichens` | Journal of Fungi | 7 | 7 | 7 | 0 | 0 | 1.000 | 1.000 | 1.000 | 0 | 1,940 |
| `02_fungi_lichens_pmc13514304_2026` | `02_fungi_lichens` | Journal of Fungi | 22 | 22 | 20 | 2 | 2 | 0.909 | 0.909 | 0.909 | 0 | 5,574 |
| `02_fungi_lichens_pmc13793903_2026` | `02_fungi_lichens` | MycoKeys | 3 | 3 | 3 | 0 | 0 | 1.000 | 1.000 | 1.000 | 0 | 1,002 |
| `02_fungi_lichens_pmc13793904_2026` | `02_fungi_lichens` | MycoKeys | 6 | 6 | 6 | 0 | 0 | 1.000 | 1.000 | 1.000 | 0 | 5,080 |
| `02_fungi_lichens_pmc13804203_2026` | `02_fungi_lichens` | Journal of Fungi | 23 | 23 | 23 | 0 | 0 | 1.000 | 1.000 | 1.000 | 0 | 6,436 |
| `03_invertebrates_pmc13135201_2026` | `03_invertebrates` | Biodiversity Data Journal | 0 | 0 | 0 | 0 | 0 | 0.000 | 0.000 | 0.000 | 16 | 3,468 |
| `03_invertebrates_pmc13153808_2026` | `03_invertebrates` | Biodiversity Data Journal | 0 | 0 | 0 | 0 | 0 | 0.000 | 0.000 | 0.000 | 0 | 1,056 |
| `03_invertebrates_pmc13774968_2026` | `03_invertebrates` | ZooKeys | 2 | 2 | 2 | 0 | 0 | 1.000 | 1.000 | 1.000 | 0 | 1,046 |
| `03_invertebrates_pmc13815776_2026` | `03_invertebrates` | ZooKeys | 16 | 16 | 15 | 1 | 1 | 0.938 | 0.938 | 0.938 | 3 | 4,916 |
| `04_vertebrates_pmc13601919_2026` | `04_vertebrates` | ZooKeys | 11 | 11 | 11 | 0 | 0 | 1.000 | 1.000 | 1.000 | 0 | 4,036 |
| `04_vertebrates_pmc13662635_2026` | `04_vertebrates` | ZooKeys | 3 | 3 | 3 | 0 | 0 | 1.000 | 1.000 | 1.000 | 0 | 1,063 |
| `04_vertebrates_pmc13717490_2026` | `04_vertebrates` | ZooKeys | 1 | 1 | 1 | 0 | 0 | 1.000 | 1.000 | 1.000 | 1 | 942 |
| `05_marine_ecological_surveys_pmc13379711_2026` | `05_marine_ecological_surveys` | Biodiversity Data Journal | 0 | 0 | 0 | 0 | 0 | 0.000 | 0.000 | 0.000 | 0 | 6,273 |
| `06_negative_controls_pmc13572422_2026` | `06_negative_controls` | Scientific Reports | 0 | 0 | 0 | 0 | 0 | 0.000 | 0.000 | 0.000 | 0 | 0 |
| `06_negative_controls_pmc13578280_2026` | `06_negative_controls` | Scientific Reports | 0 | 0 | 0 | 0 | 0 | 0.000 | 0.000 | 0.000 | 0 | 0 |
| `06_negative_controls_pmc13872945_2026` | `06_negative_controls` | PLOS One | 0 | 0 | 0 | 0 | 0 | 0.000 | 0.000 | 0.000 | 0 | 0 |
| `06_negative_controls_pmc13880822_2026` | `06_negative_controls` | PLOS One | 0 | 0 | 0 | 0 | 0 | 0.000 | 0.000 | 0.000 | 0 | 0 |

## Remaining Error Taxonomy (`v4` Phase 2c `af827cb`)

- FN causes: `{'wrong_or_missing_cooccurring_species': 21, 'agent_excluded(historical)': 1, 'review(ambiguous)': 1}`

- **`01_plants_pmc13531027_2026`** (Biodiversity Data Journal):
  - FP: *Calanthe striata* (36.491672, 126.361878)
  - FN `wrong_or_missing_cooccurring_species`: *Andrena opacifovea* (36.491672, 126.361878)
  - FN `wrong_or_missing_cooccurring_species`: *Andrena sasaki* (36.491672, 126.361878)
  - FN `wrong_or_missing_cooccurring_species`: *Andrena yamato* (36.491672, 126.361878)
  - FN `wrong_or_missing_cooccurring_species`: *Apis cerana* (36.491672, 126.361878)
  - FN `wrong_or_missing_cooccurring_species`: *Celastrina argiolus* (36.491672, 126.361878)
  - FN `wrong_or_missing_cooccurring_species`: *Ceratina japonica* (36.491672, 126.361878)
  - FN `wrong_or_missing_cooccurring_species`: *Ectophasia rotundiventris* (36.491672, 126.361878)
  - FN `wrong_or_missing_cooccurring_species`: *Empis sp.* (36.491672, 126.361878)
  - FN `wrong_or_missing_cooccurring_species`: *Episyrphus balteatus* (36.491672, 126.361878)
  - FN `wrong_or_missing_cooccurring_species`: *Eristalis kyokoae* (36.491672, 126.361878)
  - FN `wrong_or_missing_cooccurring_species`: *Eucera nipponensis* (33.475042, 126.826369)
  - FN `wrong_or_missing_cooccurring_species`: *Eupeodes corollae* (36.491672, 126.361878)
  - FN `wrong_or_missing_cooccurring_species`: *Eurema mandarina* (36.491672, 126.361878)
  - FN `wrong_or_missing_cooccurring_species`: *Lasioglossum formosae* (36.491672, 126.361878)
  - FN `wrong_or_missing_cooccurring_species`: *Nomada sp.* (36.491672, 126.361878)
  - FN `wrong_or_missing_cooccurring_species`: *Orthonevra karumaiensis* (36.491672, 126.361878)
  - FN `wrong_or_missing_cooccurring_species`: *Osmia taurus* (36.491672, 126.361878)
  - FN `wrong_or_missing_cooccurring_species`: *Paragus haemorrhous* (36.491672, 126.361878)
- **`01_plants_pmc13768834_2026`** (PhytoKeys):
  - FN `review(ambiguous)`: *Tabernaemontana cameroonensis* (0.233333, 6.466667)
  - FN `agent_excluded(historical)`: *Tabernaemontana cameroonensis* (4.366667, 9.133333)
- **`02_fungi_lichens_pmc13514304_2026`** (Journal of Fungi):
  - FP: *Collybia subtropica* (35.61668, 106.12019)
  - FP: *Collybia subtropica* (35.3991, 106.36841)
  - FN `wrong_or_missing_cooccurring_species`: *Collybia violea* (35.3991, 106.36841)
  - FN `wrong_or_missing_cooccurring_species`: *Collybia violea* (35.61668, 106.12019)
- **`03_invertebrates_pmc13815776_2026`** (ZooKeys):
  - FP: *Ummidia zilchi* (13.6921, -89.2196)
  - FN `wrong_or_missing_cooccurring_species`: *Reichlingia sp.* (17.3204, -88.5689)
