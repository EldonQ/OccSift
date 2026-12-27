# Model-Matched Ablation & Head-to-Head Comparison (`step-canvas-internal`)

All systems below ran on the **exact same LLM** (`step-canvas-internal` via `air-outer`) and scored with `distance_threshold_km = 1.0`, `deduplicate_predictions = True`, points-only.

## 1. Ablation: `PointAgent` (full) vs `PointAgent` (`--no-read`) — 20 files

| Variant | Papers | TP | FP | FN | Precision | Recall | F1 | Review | Calls | Tokens |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `PointAgent` (full, `max_reads=2`) | 20 | 102 | 2 | 5 | 0.981 | 0.953 | 0.967 | 0 | 19 | 31,578 |
| `PointAgent` (`--no-read`) | 20 | 102 | 2 | 5 | 0.981 | 0.953 | 0.967 | 0 | 19 | 30,248 |

## 2. Architecture Comparison: `PointAgent` vs `Standard Pipeline` (8 shared PDF/TXT files incl. 3 negatives)

| Engine | TP | FP | FN | Precision | Recall | F1 | Total Records | Tokens |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| **`PointAgent` (flagship)** | 66 | 1 | 3 | 0.985 | 0.957 | **0.971** | 67 | **20,095** |
| `Standard Pipeline` (`occsift extract`) | 59 | 15 | 10 | 0.797 | 0.855 | 0.825 | 204 | 420,725 |

### Per-Paper: `PointAgent` vs `Standard Pipeline` vs `ARETE 0.2` (same model: `step-canvas-internal`)

| Paper | GT | PointAgent F1 / FP (tok) | Standard Pipeline F1 / FP (tok; all recs) | ARETE 0.2 F1 / FP (tok; raw rows / status) |
|---|---:|---|---|---|
| `en_insects_megachilidae_nakhchivan_2025` | 24 | 1.000 (5,488) | 0.741 (59,148; 53 recs) | 0.000 (27,277; 0 rows) |
| `en_insects_melandryidae_leigong_2025` | 21 | 1.000 (7,006) | 0.923 (36,787; 44 recs) | 1.000 (16,664; 69 rows) |
| `en_isopods_brazil_caves_2024` | 6 | 1.000 (1,998) | 0.769 (28,675; 24 recs) | 1.000 (19,659; 8 rows) |
| `es_scorpions_centruroides_2025` | 6 | 1.000 (2,380) | 0.923 (129,590; 70 recs) | FAILED (null_result: 0 tok) |
| `holzapfelae` | 12 | 0.818 (3,223) | 0.833 (6,396; 13 recs) | 0.917 (3,685; 22 rows) |
| `en_ensemble_ecosystem_2024` | 0 | 0 FP (0 tok) | 0 georef / 0 raw FP (57,159 tok) | 0 georef / 23 raw FP (35,713 tok) |
| `en_gut_microbiome_2024` | 0 | 0 FP (0 tok) | 0 georef / 0 raw FP (50,791 tok) | not run |
| `en_probability_generating_2026` | 0 | 0 FP (0 tok) | 0 georef / 0 raw FP (52,179 tok) | not run |

## 3. `holzapfelae` Reviewed GT Comparison (`holzapfelae_reviewed.csv`)

| System | GT | Pred | TP | FP | FN | Precision | Recall | F1 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `point_agent_full` | 12 | 10 | 10 | 0 | 2 | 1.000 | 0.833 | 0.909 |
| `point_agent_no_read` | 12 | 10 | 10 | 0 | 2 | 1.000 | 0.833 | 0.909 |
| `standard_pipeline` | 12 | 12 | 11 | 1 | 1 | 0.917 | 0.917 | 0.917 |
| `arete_0_2_16k` | 12 | 12 | 12 | 0 | 0 | 1.000 | 1.000 | 1.000 |

## 4. `ARETE 0.2` Default-Budget Failure on `step-canvas-internal`

- **`holzapfelae` (default `max_tokens=8192`, `reasoning_effort=None`):** `status=null_result`, `error=arete returned NULL`, `finish_reason=length`, `completion_characters=0`, `prompt_tokens=3122`, `completion_tokens=8192`, `reasoning_tokens=8192`, `total_tokens=11314`. Retrying with `ARETE_REASONING_EFFORT=low` and `ARETE_MAX_TOKENS=16000` (`holzapfelae_16k`) succeeded.
