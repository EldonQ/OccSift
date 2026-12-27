# Final Test Evaluation (`final_test_20`: Frozen `4d0f210` Blind → Phase 2b Diagnostic)

- **Frozen blind baseline:** `oa_corpus_100_step_v2` at commit `4d0f210` (strictly untouched before scoring).
- **Ground-truth status:** `dual_subagent_adjudicated_pending_human_signoff` (`benchmarks/oa_corpus_100/final_test_20/annotation/iaa_report.md`).
- **Evaluation:** `distance_threshold_km = 1.0`, `deduplicate_predictions = True`.

## Headline Comparison

| Run | Papers | GT | Pred | TP | FP | FN | Precision | Recall | F1 | MeanErr (km) | Grounding | Review | Tokens |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `oa_corpus_100_step_v1` (pre-fix) | 20 | 93 | 54 | 53 | 1 | 40 | 0.982 | 0.570 | 0.721 | 0.0 | 1.0 | 36 | 31,636 |
| `oa_corpus_100_step_v2` (frozen blind `4d0f210`) | 20 | 93 | 67 | 56 | 11 | 37 | 0.836 | 0.602 | 0.700 | 0.0 | 1.0 | 31 | 26,522 |
| **`oa_corpus_100_step_v3` (Phase 2b `5bf5736`, diagnostic)** | **20** | **93** | **94** | **89** | **5** | **4** | **0.947** | **0.957** | **0.952** | **0.0** | **1.0** | **1** | **31,820** |

## By Stratum (`v1` → `v2` frozen → `v3` Phase 2b)

| Stratum | Papers | GT | v1 F1 | v2 F1 | v3 P | v3 R | v3 F1 | Δ(v3−v2) | v3 Review |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `01_plants` | 3 | 14 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | +0.000 | 0 |
| `02_fungi_lichens` | 4 | 23 | 0.647 | 0.686 | 0.870 | 0.870 | 0.870 | +0.184 | 1 |
| `03_invertebrates` | 3 | 17 | 0.970 | 1.000 | 1.000 | 1.000 | 1.000 | +0.000 | 0 |
| `04_vertebrates` | 3 | 30 | 0.410 | 0.304 | 1.000 | 1.000 | 1.000 | +0.696 | 0 |
| `05_marine_ecological_surveys` | 3 | 9 | 0.615 | 0.706 | 0.800 | 0.889 | 0.842 | +0.136 | 0 |
| `06_negative_controls` | 4 | 0 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | +0.000 | 0 |

## By Journal (`v1` → `v2` frozen → `v3` Phase 2b)

| Journal | Papers | GT | v1 F1 | v2 F1 | v3 P | v3 R | v3 F1 | Δ(v3−v2) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Biodiversity Data Journal | 5 | 10 | 0.667 | 0.737 | 0.818 | 0.900 | 0.857 | +0.120 |
| Journal of Fungi | 2 | 11 | 0.000 | 0.000 | 1.000 | 1.000 | 1.000 | +1.000 |
| MycoKeys | 2 | 12 | 0.957 | 1.000 | 0.750 | 0.750 | 0.750 | -0.250 |
| PLOS One | 2 | 0 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | +0.000 |
| PeerJ | 2 | 22 | 0.000 | 0.000 | 1.000 | 1.000 | 1.000 | +1.000 |
| PhytoKeys | 2 | 14 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | +0.000 |
| Scientific Reports | 2 | 0 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | +0.000 |
| ZooKeys | 3 | 24 | 0.958 | 0.958 | 1.000 | 1.000 | 1.000 | +0.042 |

## Per-Paper Breakdown (`v3` Phase 2b `5bf5736`)

| paper_id | stratum | journal | GT | Pred | TP | FP | FN | P | R | F1 | Review | Tokens |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `01_plants_pmc13717518_2026` | `01_plants` | PhytoKeys | 2 | 2 | 2 | 0 | 0 | 1.000 | 1.000 | 1.000 | 0 | 3,133 |
| `01_plants_pmc13732283_2026` | `01_plants` | Biodiversity Data Journal | 0 | 0 | 0 | 0 | 0 | 0.000 | 0.000 | 0.000 | 0 | 1,372 |
| `01_plants_pmc13768863_2026` | `01_plants` | PhytoKeys | 12 | 12 | 12 | 0 | 0 | 1.000 | 1.000 | 1.000 | 0 | 3,232 |
| `02_fungi_lichens_pmc13413331_2026` | `02_fungi_lichens` | Journal of Fungi | 0 | 0 | 0 | 0 | 0 | 0.000 | 0.000 | 0.000 | 0 | 985 |
| `02_fungi_lichens_pmc13514841_2026` | `02_fungi_lichens` | Journal of Fungi | 11 | 11 | 11 | 0 | 0 | 1.000 | 1.000 | 1.000 | 1 | 3,182 |
| `02_fungi_lichens_pmc13782974_2026` | `02_fungi_lichens` | MycoKeys | 8 | 8 | 5 | 3 | 3 | 0.625 | 0.625 | 0.625 | 0 | 1,844 |
| `02_fungi_lichens_pmc13815777_2026` | `02_fungi_lichens` | MycoKeys | 4 | 4 | 4 | 0 | 0 | 1.000 | 1.000 | 1.000 | 0 | 1,151 |
| `03_invertebrates_pmc13491012_2026` | `03_invertebrates` | Biodiversity Data Journal | 1 | 1 | 1 | 0 | 0 | 1.000 | 1.000 | 1.000 | 0 | 961 |
| `03_invertebrates_pmc13821180_2026` | `03_invertebrates` | ZooKeys | 15 | 15 | 15 | 0 | 0 | 1.000 | 1.000 | 1.000 | 0 | 3,834 |
| `03_invertebrates_pmc13839319_2026` | `03_invertebrates` | ZooKeys | 1 | 1 | 1 | 0 | 0 | 1.000 | 1.000 | 1.000 | 0 | 1,031 |
| `04_vertebrates_pmc13239490_2026` | `04_vertebrates` | PeerJ | 6 | 6 | 6 | 0 | 0 | 1.000 | 1.000 | 1.000 | 0 | 1,650 |
| `04_vertebrates_pmc13283368_2026` | `04_vertebrates` | PeerJ | 16 | 16 | 16 | 0 | 0 | 1.000 | 1.000 | 1.000 | 0 | 4,663 |
| `04_vertebrates_pmc13839316_2026` | `04_vertebrates` | ZooKeys | 8 | 8 | 8 | 0 | 0 | 1.000 | 1.000 | 1.000 | 0 | 1,731 |
| `05_marine_ecological_surveys_pmc13294930_2026` | `05_marine_ecological_surveys` | Biodiversity Data Journal | 4 | 4 | 4 | 0 | 0 | 1.000 | 1.000 | 1.000 | 0 | 955 |
| `05_marine_ecological_surveys_pmc13482321_2026` | `05_marine_ecological_surveys` | Biodiversity Data Journal | 5 | 4 | 4 | 0 | 1 | 1.000 | 0.800 | 0.889 | 0 | 1,148 |
| `05_marine_ecological_surveys_pmc13749067_2026` | `05_marine_ecological_surveys` | Biodiversity Data Journal | 0 | 2 | 0 | 2 | 0 | 0.000 | 0.000 | 0.000 | 0 | 948 |
| `06_negative_controls_pmc13569836_2026` | `06_negative_controls` | Scientific Reports | 0 | 0 | 0 | 0 | 0 | 0.000 | 0.000 | 0.000 | 0 | 0 |
| `06_negative_controls_pmc13578247_2026` | `06_negative_controls` | Scientific Reports | 0 | 0 | 0 | 0 | 0 | 0.000 | 0.000 | 0.000 | 0 | 0 |
| `06_negative_controls_pmc13847360_2026` | `06_negative_controls` | PLOS One | 0 | 0 | 0 | 0 | 0 | 0.000 | 0.000 | 0.000 | 0 | 0 |
| `06_negative_controls_pmc13885559_2026` | `06_negative_controls` | PLOS One | 0 | 0 | 0 | 0 | 0 | 0.000 | 0.000 | 0.000 | 0 | 0 |

## Remaining Error Taxonomy (`v3` Phase 2b `5bf5736`)

- FN causes: `{'wrong_or_missing_cooccurring_species': 3, 'scanner_missed_coord': 1}`

- **`02_fungi_lichens_pmc13782974_2026`** (MycoKeys):
  - FP: *Simplicillium puwenense* (19.116667, 98.733333)
  - FP: *Simplicillium puwenense* (17.966667, 102.6)
  - FP: *Simplicillium puwenense* (22.633333, 99.85)
  - FN `wrong_or_missing_cooccurring_species`: *Simplicillium formicae* (17.966667, 102.6)
  - FN `wrong_or_missing_cooccurring_species`: *Simplicillium formicae* (19.116667, 98.733333)
  - FN `wrong_or_missing_cooccurring_species`: *Simplicillium formicae* (22.633333, 99.85)
- **`05_marine_ecological_surveys_pmc13482321_2026`** (Biodiversity Data Journal):
  - FN `scanner_missed_coord`: *Nitella gracilis* (48.232194, 19.100056)
- **`05_marine_ecological_surveys_pmc13749067_2026`** (Biodiversity Data Journal):
  - FP: *Carcharhinus leucas* (34.0, -119.4)
  - FP: *Carcharhinus leucas* (28.97, -113.48)
