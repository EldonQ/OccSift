# Strictly Leak-Free Blind Evaluation (`final_blind_20_b`, Frozen Phase 2c `af827cb`)

- **Pre-registration:** `splits.json` commit `1f06ed5` (before any Phase 2c `src/` edits).
- **Engine frozen at commit `af827cb`** (zero edits after blind annotation/scoring).
- **Evaluation:** `distance_threshold_km = 1.0`, `deduplicate_predictions = True`.

## Headline Comparison (`v1` → `v2` → `v3` → `v4` Frozen Phase 2c)

| Run | Papers | GT | Pred | TP | FP | FN | Precision | Recall | F1 | MeanErr (km) | Grounding | Review | Tokens |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `oa_corpus_100_step_v1` (pre-fix) | 20 | 183 | 160 | 131 | 29 | 52 | 0.819 | 0.716 | 0.764 | 0.0 | 1.0 | 50 | 47,298 |
| `oa_corpus_100_step_v2` (Phase 1 `4d0f210`) | 20 | 183 | 163 | 142 | 21 | 41 | 0.871 | 0.776 | 0.821 | 0.0 | 1.0 | 46 | 58,286 |
| `oa_corpus_100_step_v3` (Phase 2b `5bf5736`) | 20 | 183 | 165 | 134 | 31 | 49 | 0.812 | 0.732 | 0.770 | 0.0 | 1.0 | 52 | 65,114 |
| **`oa_corpus_100_step_v4` (frozen Phase 2c `af827cb`)** | **20** | **183** | **158** | **136** | **22** | **47** | **0.861** | **0.743** | **0.798** | **0.0** | **1.0** | **55** | **65,834** |

## By Stratum (`v1` → `v2` → `v3` → `v4`)

| Stratum | Papers | GT | v1 F1 | v2 F1 | v3 F1 | v4 P | v4 R | v4 F1 | Δ(v4−v3) | v4 Review |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `01_plants` | 4 | 10 | 0.571 | 0.556 | 0.526 | 0.556 | 0.500 | 0.526 | +0.000 | 24 |
| `02_fungi_lichens` | 4 | 46 | 0.978 | 0.978 | 0.918 | 1.000 | 0.848 | 0.918 | +0.000 | 7 |
| `03_invertebrates` | 5 | 49 | 0.756 | 0.915 | 0.926 | 0.957 | 0.898 | 0.926 | +0.000 | 9 |
| `04_vertebrates` | 4 | 78 | 0.667 | 0.694 | 0.617 | 0.750 | 0.615 | 0.676 | +0.059 | 15 |
| `06_negative_controls` | 3 | 0 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | +0.000 | 0 |

## By Journal (`v1` → `v2` → `v3` → `v4`)

| Journal | Papers | GT | v1 F1 | v2 F1 | v3 F1 | v4 P | v4 R | v4 F1 | Δ(v4−v3) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Biodiversity Data Journal | 4 | 0 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | +0.000 |
| MycoKeys | 4 | 46 | 0.978 | 0.978 | 0.918 | 1.000 | 0.848 | 0.918 | +0.000 |
| PLOS One | 2 | 0 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | +0.000 |
| PhytoKeys | 2 | 10 | 0.571 | 0.556 | 0.526 | 0.556 | 0.500 | 0.526 | +0.000 |
| Scientific Reports | 1 | 0 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | +0.000 |
| ZooKeys | 7 | 127 | 0.701 | 0.785 | 0.741 | 0.844 | 0.724 | 0.780 | +0.039 |

## Per-Paper Breakdown (`v4` Frozen Phase 2c `af827cb`)

| paper_id | stratum | journal | GT | Pred | TP | FP | FN | P | R | F1 | Review | Tokens |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `01_plants_pmc13613079_2026` | `01_plants` | Biodiversity Data Journal | 0 | 0 | 0 | 0 | 0 | 0.000 | 0.000 | 0.000 | 13 | 2,764 |
| `01_plants_pmc13717478_2026` | `01_plants` | Biodiversity Data Journal | 0 | 0 | 0 | 0 | 0 | 0.000 | 0.000 | 0.000 | 5 | 1,042 |
| `01_plants_pmc13740955_2026` | `01_plants` | PhytoKeys | 2 | 2 | 2 | 0 | 0 | 1.000 | 1.000 | 1.000 | 0 | 952 |
| `01_plants_pmc13782979_2026` | `01_plants` | PhytoKeys | 8 | 7 | 3 | 4 | 5 | 0.429 | 0.375 | 0.400 | 6 | 3,318 |
| `02_fungi_lichens_pmc13782982_2026` | `02_fungi_lichens` | MycoKeys | 3 | 3 | 3 | 0 | 0 | 1.000 | 1.000 | 1.000 | 1 | 1,717 |
| `02_fungi_lichens_pmc13797744_2026` | `02_fungi_lichens` | MycoKeys | 5 | 0 | 0 | 0 | 5 | 0.000 | 0.000 | 0.000 | 6 | 3,061 |
| `02_fungi_lichens_pmc13809982_2026` | `02_fungi_lichens` | MycoKeys | 3 | 3 | 3 | 0 | 0 | 1.000 | 1.000 | 1.000 | 0 | 1,067 |
| `02_fungi_lichens_pmc13839291_2026` | `02_fungi_lichens` | MycoKeys | 35 | 33 | 33 | 0 | 2 | 1.000 | 0.943 | 0.971 | 0 | 10,971 |
| `03_invertebrates_pmc13109734_2026` | `03_invertebrates` | Biodiversity Data Journal | 0 | 1 | 0 | 1 | 0 | 0.000 | 0.000 | 0.000 | 6 | 1,875 |
| `03_invertebrates_pmc13421427_2026` | `03_invertebrates` | Biodiversity Data Journal | 0 | 0 | 0 | 0 | 0 | 0.000 | 0.000 | 0.000 | 1 | 6,304 |
| `03_invertebrates_pmc13778582_2026` | `03_invertebrates` | ZooKeys | 15 | 11 | 10 | 1 | 5 | 0.909 | 0.667 | 0.769 | 1 | 2,777 |
| `03_invertebrates_pmc13782980_2026` | `03_invertebrates` | ZooKeys | 22 | 22 | 22 | 0 | 0 | 1.000 | 1.000 | 1.000 | 1 | 7,523 |
| `03_invertebrates_pmc13812795_2026` | `03_invertebrates` | ZooKeys | 12 | 12 | 12 | 0 | 0 | 1.000 | 1.000 | 1.000 | 0 | 3,126 |
| `04_vertebrates_pmc13570258_2026` | `04_vertebrates` | ZooKeys | 5 | 3 | 0 | 3 | 5 | 0.000 | 0.000 | 0.000 | 0 | 1,204 |
| `04_vertebrates_pmc13589301_2026` | `04_vertebrates` | ZooKeys | 2 | 2 | 2 | 0 | 0 | 1.000 | 1.000 | 1.000 | 0 | 1,180 |
| `04_vertebrates_pmc13650591_2026` | `04_vertebrates` | ZooKeys | 39 | 39 | 39 | 0 | 0 | 1.000 | 1.000 | 1.000 | 0 | 9,313 |
| `04_vertebrates_pmc13723010_2026` | `04_vertebrates` | ZooKeys | 32 | 20 | 7 | 13 | 25 | 0.350 | 0.219 | 0.269 | 15 | 7,640 |
| `06_negative_controls_pmc13578431_2026` | `06_negative_controls` | Scientific Reports | 0 | 0 | 0 | 0 | 0 | 0.000 | 0.000 | 0.000 | 0 | 0 |
| `06_negative_controls_pmc13851063_2026` | `06_negative_controls` | PLOS One | 0 | 0 | 0 | 0 | 0 | 0.000 | 0.000 | 0.000 | 0 | 0 |
| `06_negative_controls_pmc13885639_2026` | `06_negative_controls` | PLOS One | 0 | 0 | 0 | 0 | 0 | 0.000 | 0.000 | 0.000 | 0 | 0 |

## Remaining Error Taxonomy (`v4` Frozen Blind)

- FN causes: `{'wrong_or_missing_cooccurring_species': 35, 'review(unsupported_evidence)': 7, 'review(invalid_decision)': 5}`

- **`01_plants_pmc13782979_2026`** (PhytoKeys):
  - FP: *Poa bulbosa var. vivipara* (38.965, -77.0988)
  - FP: *Poa akmanii* (38.08, 30.45)
  - FP: *Poa akmanii* (36.83306, 30.33944)
  - FP: *Poa bactriana subsp. drobovii* (32.364444, 50.0775)
  - FN `wrong_or_missing_cooccurring_species`: *Poa bactriana subsp. drobovii* (38.922778, 42.858139)
  - FN `wrong_or_missing_cooccurring_species`: *Poa bactriana subsp. drobovii var. spicata* (38.923333, 42.865)
  - FN `wrong_or_missing_cooccurring_species`: *Poa bactriana subsp. drobovii var. spicata* (38.922778, 42.858139)
  - FN `review(unsupported_evidence)`: *Poa bulbosa subsp. bulbosa var. cabiana* (36.2092, 32.9036)
  - FN `review(unsupported_evidence)`: *Poa girdevensis* (36.725556, 29.632222)
- **`02_fungi_lichens_pmc13797744_2026`** (MycoKeys):
  - FN `review(invalid_decision)`: *Asterostroma spina* (18.699491, 108.869944)
  - FN `review(invalid_decision)`: *Asterostroma spina* (18.725211, 109.868396)
  - FN `review(invalid_decision)`: *Asterostroma spina* (19.119217, 109.090931)
  - FN `review(invalid_decision)`: *Asterostroma spina* (19.165119, 109.750721)
  - FN `review(invalid_decision)`: *Steccherinum dacrydiicola* (19.119217, 109.090931)
- **`02_fungi_lichens_pmc13839291_2026`** (MycoKeys):
  - FN `wrong_or_missing_cooccurring_species`: *Gerronema distantae* (28.808611, 110.261944)
  - FN `wrong_or_missing_cooccurring_species`: *Gerronema eccentricum* (28.661944, 110.073889)
- **`03_invertebrates_pmc13109734_2026`** (Biodiversity Data Journal):
  - FP: *Silometopus ambiguus* (51.367, 3.367)
- **`03_invertebrates_pmc13778582_2026`** (ZooKeys):
  - FP: *Isyndus reticulatus* (24.355278, 99.035)
  - FN `wrong_or_missing_cooccurring_species`: *Cotesia hyblaea* (21.516617, 109.791186)
  - FN `wrong_or_missing_cooccurring_species`: *Cotesia hyblaea* (24.4425, 118.064444)
  - FN `wrong_or_missing_cooccurring_species`: *Brachymeria lasus* (24.355278, 99.035)
  - FN `wrong_or_missing_cooccurring_species`: *Calleida sp.* (24.355278, 99.035)
  - FN `wrong_or_missing_cooccurring_species`: *Isyndus reticulatus* (23.922222, 117.418333)
- **`04_vertebrates_pmc13570258_2026`** (ZooKeys):
  - FP: *Macrourus holotrachys* (-22.5, -70.666667)
  - FP: *Macrourus holotrachys* (-20.25, -70.666667)
  - FP: *Macrourus holotrachys* (-35.25, -73.083333)
  - FN `wrong_or_missing_cooccurring_species`: *Clavellomimus macruri* (-35.25, -73.083333)
  - FN `wrong_or_missing_cooccurring_species`: *Clavellomimus macruri* (-22.5, -70.666667)
  - FN `wrong_or_missing_cooccurring_species`: *Neoclavella holotrachia* (-35.25, -73.083333)
  - FN `wrong_or_missing_cooccurring_species`: *Neoclavella holotrachia* (-22.5, -70.666667)
  - FN `wrong_or_missing_cooccurring_species`: *Neoclavella holotrachia* (-20.25, -70.666667)
- **`04_vertebrates_pmc13723010_2026`** (ZooKeys):
  - FP: *Centrotypus asmodeus* (1.3624, 103.771)
  - FP: *Membracis luconica* (1.2927, 103.7705)
  - FP: *Membracis luconica* (1.3991, 103.8052)
  - FP: *Centrotus semivitreus* (1.3525, 103.8242)
  - FP: *Centrotus semivitreus* (1.3711, 103.7815)
  - FP: *Centrotus semivitreus* (1.3395, 103.8522)
  - FP: *Sipylus nodipennis* (1.3383, 103.7813)
  - FP: *Centrotus congestus* (1.3008, 103.9122)
  - FP: *Centrotus congestus* (1.4093, 103.7801)
  - FP: *Centrotus congestus* (1.2978, 103.7681)
  - FP: *Leptocentrus gazella* (1.2218, 103.8479)
  - FP: *Leptocentrus gazella* (1.407, 103.9545)
  - FP: *Leptocentrus gazella* (1.257, 103.815)
  - FN `wrong_or_missing_cooccurring_species`: *Centrotypus belus* (1.3624, 103.771)
  - FN `wrong_or_missing_cooccurring_species`: *Gargara luconica* (1.2927, 103.7705)
  - FN `wrong_or_missing_cooccurring_species`: *Gargara projecta* (1.3991, 103.8052)
  - FN `wrong_or_missing_cooccurring_species`: *Gargara sordida* (1.3525, 103.8242)
  - FN `wrong_or_missing_cooccurring_species`: *Gargara sordida* (1.3711, 103.7815)
  - FN `wrong_or_missing_cooccurring_species`: *Gargara triangulata* (1.3395, 103.8522)
  - FN `wrong_or_missing_cooccurring_species`: *Leptobelus aff. elevatus* (1.3542, 103.8264)
  - FN `wrong_or_missing_cooccurring_species`: *Leptocentrus sp.* (1.257, 103.815)
  - FN `wrong_or_missing_cooccurring_species`: *Leptocentrus sp.* (1.407, 103.9545)
  - FN `wrong_or_missing_cooccurring_species`: *Leptocentrus taurus* (1.2218, 103.8479)
  - FN `wrong_or_missing_cooccurring_species`: *Sipylus sp.* (1.3383, 103.7813)
  - FN `review(unsupported_evidence)`: *Tricentrus cf. albomaculatus* (1.2477, 103.6241)
  - FN `wrong_or_missing_cooccurring_species`: *Tricentrus cf. albomaculatus* (1.2952, 103.777)
  - FN `wrong_or_missing_cooccurring_species`: *Tricentrus cf. albomaculatus* (1.2953, 103.7757)
  - FN `wrong_or_missing_cooccurring_species`: *Tricentrus cf. albomaculatus* (1.2973, 103.7768)
  - FN `review(unsupported_evidence)`: *Tricentrus cf. albomaculatus* (1.3135, 103.789)
  - FN `wrong_or_missing_cooccurring_species`: *Tricentrus cf. albomaculatus* (1.3338, 103.7813)
  - FN `wrong_or_missing_cooccurring_species`: *Tricentrus cf. albomaculatus* (1.334, 103.7812)
  - FN `wrong_or_missing_cooccurring_species`: *Tricentrus cf. albomaculatus* (1.3599, 103.7458)
  - FN `review(unsupported_evidence)`: *Tricentrus cf. albomaculatus* (1.3832, 103.7573)
  - FN `review(unsupported_evidence)`: *Tricentrus cf. albomaculatus* (1.4154, 103.8313)
  - FN `review(unsupported_evidence)`: *Tricentrus cf. albomaculatus* (1.431, 103.7078)
  - FN `wrong_or_missing_cooccurring_species`: *Tricentrus fulgidus* (1.2978, 103.7681)
  - FN `wrong_or_missing_cooccurring_species`: *Tricentrus fulgidus* (1.3008, 103.9122)
  - FN `wrong_or_missing_cooccurring_species`: *Tricentrus fulgidus* (1.4093, 103.7801)
