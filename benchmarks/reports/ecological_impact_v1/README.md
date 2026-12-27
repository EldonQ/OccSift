# Ecological Downstream Utility & GBIF Backbone Case Study (`ecological_impact_v1`)

## 1. Taxonomic Standardization (Live GBIF Species Match API)

- **Occurrences analyzed:** `587` (`oa_corpus_100_step_v4`, 100 papers) + `102` (`mee_eval_v5`, 20 files) = **`689`** records
- **Unique canonical names queried:** **`260`**
- **GBIF Backbone resolved:** **`236/260` (90.77%)** (`{'NONE': 24, 'EXACT': 97, 'HIGHERRANK': 131, 'FUZZY': 8}`)
- **Name normalizations (accepted != extracted):** `10` | **Ranks:** `{'GENUS': 127, 'SPECIES': 101, 'SUBSPECIES': 4, 'KINGDOM': 3, 'VARIETY': 1}` | **API errors:** `0`

| Kingdom | Unique Taxa |
|---|---:|
| Animalia | 132 |
| Fungi | 71 |
| Plantae | 33 |

## 2. EOO (Extent of Occurrence) Fidelity Ratio

| Suite | Eligible Species | Matched EOO Species | Mean EOO Ratio (Pred / GT) | Papers w/ Hull |
|---|---:|---:|---:|---:|
| `oa_expanded_v1 (mee_eval_v5)` | 4 | 4 | 1.0000 | 4 |
| `clean_final_v1 (mee_eval_v5)` | 4 | 4 | 1.0000 | 2 |
| `val_20 (oa_corpus_100_step_v4)` | 8 | 8 | 1.0000 | 7 |
| `final_test_20 (oa_corpus_100_step_v4)` | 12 | 11 | 0.8597 | 7 |
| `final_blind_20 (oa_corpus_100_step_v4)` | 12 | 12 | 0.9069 | 6 |
| `final_blind_20_b (oa_corpus_100_step_v4)` | 26 | 22 | 1.0000 | 6 |

## 3. Coordinate Quality & HITL Automation Ratio (`oa_corpus_100_step_v4`)

- **WGS84 validity:** `587/587` (100%)
- **Coordinate formats:** `{'DD (decimal degrees)': 275, 'DMS (arc-second)': 221, 'DDM (arc-minute)': 91}`
- **HITL automation:** `647` auto-linked + `90` auto-excluded = **`84.04%`** resolved automatically; `140` routed to Streamlit review queue; 15 negative controls = `0` mentions / `0` tokens.

