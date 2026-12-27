# MEE Unified Evaluation (`mee_eval_v5`) — `occsift points` (`step-canvas-internal`)

- **Engine:** `occsift points` (`PointAgent` after 5 universal root-cause fixes)
- **Provider / Model:** `air-outer` / `step-canvas-internal` (`--max-calls 8 --max-tokens 1024 --max-retries 1 --max-reads 2`)
- **Evaluation:** `distance_threshold_km = 1.0`, `deduplicate_predictions = True`

## Acceptance Gate Scorecard (G3–G7)

| Gate | Target | Actual | Status |
|---|---|---|---|
| **G3 (`oa_expanded_v1`, 12 CC-BY XMLs)** | F1≥0.80, P≥0.85, Err≤0.05 km, Ground≥0.99, Neg 0 FP/tok | F1=0.904 (was 0.304), P=0.943, Err=0.0, Ground=1.0 | PASS |
| **G4 (`clean_final_v1`, 4 PDFs EN+ES)** | Micro-F1≥0.88, Megachil≥0.85, Scorp≥0.80, Meland/Iso=1.000 | Micro-F1=1.000, Megachil=1.000, Scorp=1.000, Meland=1.000, Iso=1.000 | PASS |
| **G5 (`holzapfelae` external human GT)** | Raw F1≥0.76, Rev F1≥0.85, P=1.000 | Raw F1=0.818, Rev F1=0.909, P=0.900 | FAIL |
| **G6 (All 6 Negative Controls)** | 0 FP / 0 calls / 0 tokens | FP=0, calls=0, tokens=0 | PASS |
| **G7 (vs `arete 0.2`)** | Higher F1, ≥70% fewer tokens, ES no crash | Token reduction=79.5% (15194 vs 74214), ES err=None | PASS |

## Suite Summary

| Suite | Papers | GT | Pred | TP | FP | FN | Precision | Recall | F1 | MeanErr (km) | Grounding | Mentions | Review | Calls | Tokens |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `oa_expanded_v1` (before v1) | 12 | 38 | 8 | 7 | 1 | 31 | 0.875 | 0.184 | 0.304 | 0.0000 | 1.000 | 47 | 30 | 10 | 8192 |
| `oa_expanded_v1` (v2) | 12 | 38 | 35 | 33 | 2 | 5 | 0.943 | 0.868 | 0.904 | 0.0000 | 1.000 | 48 | 0 | 9 | 12662 |
| `clean_final_v1` (v2) | 4 | 57 | 57 | 57 | 0 | 0 | 1.000 | 1.000 | 1.000 | 0.0000 | 1.000 | 67 | 0 | 8 | 17684 |
| `holzapfelae` raw (v2) | 1 | 12 | 10 | 9 | 1 | 3 | 0.900 | 0.750 | 0.818 | 0.0000 | 1.000 | 11 | 0 | 2 | 3445 |
| `holzapfelae` reviewed (v2) | 1 | 12 | 10 | 10 | 0 | 2 | 1.000 | 0.833 | 0.909 | 0.0000 | 1.000 | 11 | 0 | 2 | 3445 |
| All 6 Negative Controls (v2) | 6 | 0 | 0 | 0 | 0 | 0 | 1.000 | 1.000 | 1.000 | — | — | 0 | 0 | 0 | 0 |
| **Overall 20 Files (v2)** | 20 | 107 | 102 | 99 | 3 | 8 | 0.971 | 0.925 | 0.947 | 0.0000 | 1.000 | 126 | 0 | 19 | 33791 |

## `oa_expanded_v1` by Kingdom

| Group | Papers | GT | Pred | TP | FP | FN | Precision | Recall | F1 | MeanErr (km) | Grounding | Review | Tokens |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| plants | 3 | 13 | 13 | 13 | 0 | 0 | 1.000 | 1.000 | 1.000 | 0.0000 | 1.000 | 0 | 4175 |
| fungi | 3 | 17 | 14 | 12 | 2 | 5 | 0.857 | 0.706 | 0.774 | 0.0000 | 1.000 | 0 | 3823 |
| vertebrates_marine | 3 | 8 | 8 | 8 | 0 | 0 | 1.000 | 1.000 | 1.000 | 0.0000 | 1.000 | 0 | 4664 |
| negative_controls | 3 | 0 | 0 | 0 | 0 | 0 | 1.000 | 1.000 | 1.000 | — | — | 0 | 0 |

## Per-Paper Breakdown (All 20 Files)

| Suite | Group | paper_id | GT | Pred | TP | FP | FN | P | R | F1 | Mentions | Review | Calls | Tokens | Error |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| `oa_expanded_v1` | plants | `plants_pmc13883044_2026` | 2 | 2 | 2 | 0 | 0 | 1.000 | 1.000 | 1.000 | 3 | 0 | 1 | 1118 | — |
| `oa_expanded_v1` | plants | `plants_pmc13887140_2026` | 10 | 10 | 10 | 0 | 0 | 1.000 | 1.000 | 1.000 | 10 | 0 | 1 | 2134 | — |
| `oa_expanded_v1` | plants | `plants_pmc13887143_2026` | 1 | 1 | 1 | 0 | 0 | 1.000 | 1.000 | 1.000 | 2 | 0 | 1 | 923 | — |
| `oa_expanded_v1` | fungi | `fungi_pmc13839287_2026` | 2 | 1 | 1 | 0 | 1 | 1.000 | 0.500 | 0.667 | 2 | 0 | 1 | 871 | — |
| `oa_expanded_v1` | fungi | `fungi_pmc13839318_2026` | 10 | 8 | 6 | 2 | 4 | 0.750 | 0.600 | 0.667 | 8 | 0 | 1 | 1760 | — |
| `oa_expanded_v1` | fungi | `fungi_pmc13883042_2026` | 5 | 5 | 5 | 0 | 0 | 1.000 | 1.000 | 1.000 | 5 | 0 | 1 | 1192 | — |
| `oa_expanded_v1` | vertebrates_marine | `vertebrates_marine_pmc13831273_2026` | 1 | 1 | 1 | 0 | 0 | 1.000 | 1.000 | 1.000 | 10 | 0 | 1 | 2268 | — |
| `oa_expanded_v1` | vertebrates_marine | `vertebrates_marine_pmc13809980_2026` | 2 | 2 | 2 | 0 | 0 | 1.000 | 1.000 | 1.000 | 2 | 0 | 1 | 914 | — |
| `oa_expanded_v1` | vertebrates_marine | `vertebrates_marine_pmc13797743_2026` | 5 | 5 | 5 | 0 | 0 | 1.000 | 1.000 | 1.000 | 6 | 0 | 1 | 1482 | — |
| `oa_expanded_v1` | negative_controls | `negative_controls_pmc13895715_2026` | 0 | 0 | 0 | 0 | 0 | 0.000 | 0.000 | 0.000 | 0 | 0 | 0 | 0 | — |
| `oa_expanded_v1` | negative_controls | `negative_controls_pmc13862287_2026` | 0 | 0 | 0 | 0 | 0 | 0.000 | 0.000 | 0.000 | 0 | 0 | 0 | 0 | — |
| `oa_expanded_v1` | negative_controls | `negative_controls_pmc13855002_2026` | 0 | 0 | 0 | 0 | 0 | 0.000 | 0.000 | 0.000 | 0 | 0 | 0 | 0 | — |
| `clean_final_v1` | en_insects | `en_insects_megachilidae_nakhchivan_2025` | 24 | 24 | 24 | 0 | 0 | 1.000 | 1.000 | 1.000 | 24 | 0 | 3 | 5818 | — |
| `clean_final_v1` | en_insects | `en_insects_melandryidae_leigong_2025` | 21 | 21 | 21 | 0 | 0 | 1.000 | 1.000 | 1.000 | 27 | 0 | 3 | 7268 | — |
| `clean_final_v1` | en_isopods | `en_isopods_brazil_caves_2024` | 6 | 6 | 6 | 0 | 0 | 1.000 | 1.000 | 1.000 | 6 | 0 | 1 | 2108 | — |
| `clean_final_v1` | es_arachnids | `es_scorpions_centruroides_2025` | 6 | 6 | 6 | 0 | 0 | 1.000 | 1.000 | 1.000 | 10 | 0 | 1 | 2490 | — |
| `human_external_v1` | external_human_gt | `holzapfelae` | 12 | 10 | 9 | 1 | 3 | 0.900 | 0.750 | 0.818 | 11 | 0 | 2 | 3445 | — |
| `negative_papers_v1` | negative_controls | `en_ensemble_ecosystem_2024` | 0 | 0 | 0 | 0 | 0 | 0.000 | 0.000 | 0.000 | 0 | 0 | 0 | 0 | — |
| `negative_papers_v1` | negative_controls | `en_gut_microbiome_2024` | 0 | 0 | 0 | 0 | 0 | 0.000 | 0.000 | 0.000 | 0 | 0 | 0 | 0 | — |
| `negative_papers_v1` | negative_controls | `en_probability_generating_2026` | 0 | 0 | 0 | 0 | 0 | 0.000 | 0.000 | 0.000 | 0 | 0 | 0 | 0 | — |

## Remaining Errors

### FN Causes

- `wrong_or_missing_cooccurring_species`: **6**
- `scanner_missed_coord`: **2**

### Paper FP / FN Details

- **`fungi_pmc13839287_2026`** (oa_expanded_v1):
  - FN `wrong_or_missing_cooccurring_species`: *Qujingunimyces erythrinae* (25.519444, 103.746667)
- **`fungi_pmc13839318_2026`** (oa_expanded_v1):
  - FP: *Cordyceps blattae* (22.516667, 100.033333)
  - FP: *Cordyceps blattae* (20.683333, 101.983333)
  - FN `wrong_or_missing_cooccurring_species`: *Ophiocordyceps blattae* (22.516667, 100.033333)
  - FN `wrong_or_missing_cooccurring_species`: *Ophiocordyceps blattae* (20.683333, 101.983333)
  - FN `wrong_or_missing_cooccurring_species`: *Ophiocordyceps sporangifera* (30.683333, 120.333333)
  - FN `wrong_or_missing_cooccurring_species`: *Ophiocordyceps sporangifera* (30.7, 120.333333)
- **`holzapfelae`** (human_external_v1):
  - FP: *Araneus holzapfelae* (-25.74, 28.19)
  - FN `scanner_missed_coord`: *Araneus holzapfelae* (-25.35, 30.84)
  - FN `scanner_missed_coord`: *Araneus holzapfelae* (-25.123, 32.237)
  - FN `wrong_or_missing_cooccurring_species`: *Anapistula ataecina* (-25.74, 28.19)