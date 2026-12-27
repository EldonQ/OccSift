# 100-Paper Production Stress Test & 20-Paper Held-Out Benchmark (`oa_corpus_100_step_v1`)

- **Engine:** `occsift points` (`PointAgent`, **zero `src/occsift/` changes** before/during run)
- **Provider / Model:** `air-outer` / `step-canvas-internal` (`--max-calls 8 --max-tokens 1024 --max-retries 1 --max-reads 2`)

## Part 1 — Full 100-Paper Stress Test

- **Completion:** **96/100** clean completions (`errors=4`, types={'KeyError': 4})
- **Coordinates & Decisions:** `876` mentions → `500` linked (`458` unique records), `115` excluded, `261` review (**29.79%** review rate)
- **Cost:** `143` API calls, `185,486` total tokens (**2182.2 tokens / positive paper**)
- **WGS84 Validity:** `0` invalid coordinates
- **15 Negative Controls (113 tables):** `mentions=0`, `records=0`, `calls=0`, `tokens=0`

| Stratum | Papers | OK | Err | Mentions | Linked | Excluded | Review | Records | Calls | Tokens |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `01_plants` | 20 | 19 | 1 | 168 | 101 | 25 | 42 | 98 | 30 | 36,316 |
| `02_fungi_lichens` | 20 | 20 | 0 | 200 | 153 | 14 | 33 | 142 | 32 | 43,165 |
| `03_invertebrates` | 20 | 20 | 0 | 191 | 130 | 25 | 36 | 106 | 31 | 37,956 |
| `04_vertebrates` | 15 | 14 | 1 | 232 | 110 | 5 | 117 | 106 | 34 | 53,372 |
| `05_marine_ecological_surveys` | 10 | 8 | 2 | 85 | 6 | 46 | 33 | 6 | 16 | 14,677 |
| `06_negative_controls` | 15 | 15 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |

### By Journal / Publisher (All 100 Papers)

| Journal | Papers | OK | Err | Mentions | Linked | Excluded | Review | Records | Tokens |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Biodiversity Data Journal | 26 | 24 | 2 | 190 | 23 | 96 | 71 | 19 | 33,497 |
| ZooKeys | 24 | 23 | 1 | 331 | 228 | 5 | 98 | 203 | 67,792 |
| MycoKeys | 12 | 12 | 0 | 95 | 92 | 1 | 2 | 83 | 18,810 |
| PhytoKeys | 12 | 11 | 1 | 115 | 96 | 0 | 19 | 94 | 26,864 |
| Journal of Fungi | 8 | 8 | 0 | 105 | 61 | 13 | 31 | 59 | 24,355 |
| PLOS One | 8 | 8 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| Scientific Reports | 7 | 7 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| PeerJ | 3 | 3 | 0 | 40 | 0 | 0 | 40 | 0 | 14,168 |

## Part 2 — Strictly Held-Out `gold_20` Accuracy Evaluation

> **Leak-Free Guarantee:** Both blind subagents finished annotating `gold_20` (`IAA F1 = 1.000`, 71/71 rows) **before** any `occsift` model prediction ran. Status: `dual_subagent_adjudicated_pending_human_signoff` (spot-check packet: `benchmarks/oa_corpus_100/gold_20/annotation/human_spotcheck_packet_20.xlsx`).

**Overall (`gold_20`, 20 papers, 71 GT):** TP=41, FP=0, FN=30, **Precision=1.000**, **Recall=0.578**, **F1=0.732**, MeanErr=0.0 km, Grounding=1.0, Tokens=21,483

### By Stratum (`gold_20`)

| Stratum | Papers | GT | Pred | TP | FP | FN | Precision | Recall | F1 | MeanErr (km) | Grounding | Review | Tokens |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `01_plants` | 3 | 13 | 4 | 4 | 0 | 9 | 1.000 | 0.308 | 0.471 | 0.0000 | 1.000 | 12 | 3,291 |
| `02_fungi_lichens` | 4 | 22 | 22 | 22 | 0 | 0 | 1.000 | 1.000 | 1.000 | 0.0000 | 1.000 | 0 | 5,214 |
| `03_invertebrates` | 3 | 9 | 9 | 9 | 0 | 0 | 1.000 | 1.000 | 1.000 | 0.0000 | 1.000 | 0 | 2,805 |
| `04_vertebrates` | 3 | 19 | 4 | 4 | 0 | 15 | 1.000 | 0.210 | 0.348 | 0.0000 | 1.000 | 17 | 7,696 |
| `05_marine_ecological_surveys` | 3 | 8 | 2 | 2 | 0 | 6 | 1.000 | 0.250 | 0.400 | 0.0000 | 1.000 | 4 | 2,477 |
| `06_negative_controls` | 4 | 0 | 0 | 0 | 0 | 0 | 1.000 | 1.000 | 1.000 | — | — | 0 | 0 |

### By Journal / Publisher (`gold_20`)

| Journal | Papers | GT | Pred | TP | FP | FN | Precision | Recall | F1 | Review | Tokens |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Biodiversity Data Journal | 5 | 12 | 6 | 6 | 0 | 6 | 1.000 | 0.500 | 0.667 | 6 | 4,145 |
| Journal of Fungi | 2 | 12 | 12 | 12 | 0 | 0 | 1.000 | 1.000 | 1.000 | 0 | 2,706 |
| MycoKeys | 2 | 10 | 10 | 10 | 0 | 0 | 1.000 | 1.000 | 1.000 | 0 | 2,508 |
| PLOS One | 2 | 0 | 0 | 0 | 0 | 0 | 1.000 | 1.000 | 1.000 | 0 | 0 |
| PeerJ | 1 | 15 | 0 | 0 | 0 | 15 | 0.000 | 0.000 | 0.000 | 16 | 5,608 |
| PhytoKeys | 2 | 12 | 3 | 3 | 0 | 9 | 1.000 | 0.250 | 0.400 | 10 | 2,504 |
| Scientific Reports | 2 | 0 | 0 | 0 | 0 | 0 | 1.000 | 1.000 | 1.000 | 0 | 0 |
| ZooKeys | 4 | 10 | 10 | 10 | 0 | 0 | 1.000 | 1.000 | 1.000 | 1 | 4,012 |

### Per-Paper Held-Out Breakdown (`gold_20`)

| paper_id | stratum | journal | GT | Pred | TP | FP | FN | P | R | F1 | Review | Tokens | Error |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| `01_plants_pmc13717514_2026` | `01_plants` | PhytoKeys | 5 | 0 | 0 | 0 | 5 | 0.000 | 0.000 | 0.000 | 5 | 1,069 | — |
| `01_plants_pmc13782977_2026` | `01_plants` | Biodiversity Data Journal | 1 | 1 | 1 | 0 | 0 | 1.000 | 1.000 | 1.000 | 2 | 787 | — |
| `01_plants_pmc13871199_2026` | `01_plants` | PhytoKeys | 7 | 3 | 3 | 0 | 4 | 1.000 | 0.429 | 0.600 | 5 | 1,435 | — |
| `02_fungi_lichens_pmc13515007_2026` | `02_fungi_lichens` | Journal of Fungi | 4 | 4 | 4 | 0 | 0 | 1.000 | 1.000 | 1.000 | 0 | 1,132 | — |
| `02_fungi_lichens_pmc13804337_2026` | `02_fungi_lichens` | Journal of Fungi | 8 | 8 | 8 | 0 | 0 | 1.000 | 1.000 | 1.000 | 0 | 1,574 | — |
| `02_fungi_lichens_pmc13834930_2026` | `02_fungi_lichens` | MycoKeys | 7 | 7 | 7 | 0 | 0 | 1.000 | 1.000 | 1.000 | 0 | 1,394 | — |
| `02_fungi_lichens_pmc13839321_2026` | `02_fungi_lichens` | MycoKeys | 3 | 3 | 3 | 0 | 0 | 1.000 | 1.000 | 1.000 | 0 | 1,114 | — |
| `03_invertebrates_pmc13421426_2026` | `03_invertebrates` | Biodiversity Data Journal | 3 | 3 | 3 | 0 | 0 | 1.000 | 1.000 | 1.000 | 0 | 881 | — |
| `03_invertebrates_pmc13740958_2026` | `03_invertebrates` | ZooKeys | 4 | 4 | 4 | 0 | 0 | 1.000 | 1.000 | 1.000 | 0 | 1,040 | — |
| `03_invertebrates_pmc13875049_2026` | `03_invertebrates` | ZooKeys | 2 | 2 | 2 | 0 | 0 | 1.000 | 1.000 | 1.000 | 0 | 884 | — |
| `04_vertebrates_pmc13526328_2026` | `04_vertebrates` | PeerJ | 15 | 0 | 0 | 0 | 15 | 0.000 | 0.000 | 0.000 | 16 | 5,608 | — |
| `04_vertebrates_pmc13749064_2026` | `04_vertebrates` | ZooKeys | 1 | 1 | 1 | 0 | 0 | 1.000 | 1.000 | 1.000 | 1 | 1,069 | — |
| `04_vertebrates_pmc13755816_2026` | `04_vertebrates` | ZooKeys | 3 | 3 | 3 | 0 | 0 | 1.000 | 1.000 | 1.000 | 0 | 1,019 | — |
| `05_marine_ecological_surveys_pmc13202218_2026` | `05_marine_ecological_surveys` | Biodiversity Data Journal | 4 | 0 | 0 | 0 | 4 | 0.000 | 0.000 | 0.000 | 0 | 645 | — |
| `05_marine_ecological_surveys_pmc13397064_2026` | `05_marine_ecological_surveys` | Biodiversity Data Journal | 2 | 0 | 0 | 0 | 2 | 0.000 | 0.000 | 0.000 | 2 | 1,033 | — |
| `05_marine_ecological_surveys_pmc13782978_2026` | `05_marine_ecological_surveys` | Biodiversity Data Journal | 2 | 2 | 2 | 0 | 0 | 1.000 | 1.000 | 1.000 | 2 | 799 | — |
| `06_negative_controls_pmc13578241_2026` | `06_negative_controls` | Scientific Reports | 0 | 0 | 0 | 0 | 0 | 0.000 | 0.000 | 0.000 | 0 | 0 | — |
| `06_negative_controls_pmc13578756_2026` | `06_negative_controls` | Scientific Reports | 0 | 0 | 0 | 0 | 0 | 0.000 | 0.000 | 0.000 | 0 | 0 | — |
| `06_negative_controls_pmc13877117_2026` | `06_negative_controls` | PLOS One | 0 | 0 | 0 | 0 | 0 | 0.000 | 0.000 | 0.000 | 0 | 0 | — |
| `06_negative_controls_pmc13893143_2026` | `06_negative_controls` | PLOS One | 0 | 0 | 0 | 0 | 0 | 0.000 | 0.000 | 0.000 | 0 | 0 | — |

### Held-Out Error Taxonomy (`gold_20`)

- FN causes: `{'review(unsupported_evidence)': 20, 'agent_excluded(background)': 4, 'review(no_new_context)': 4, 'wrong_or_missing_cooccurring_species': 2}`
- Stress-test review reasons (100 papers): `{'unsupported_evidence': 153, 'request_or_response_error': 13, 'ambiguous': 13, 'invalid_decision': 36, 'read_limit': 12, 'no_new_context': 34}`

- **`01_plants_pmc13717514_2026`** (PhytoKeys):
  - FN `review(unsupported_evidence)`: *Salvia zayuensis* (28.878056, 96.068333)
  - FN `review(unsupported_evidence)`: *Salvia zayuensis* (29.166389, 96.414722)
  - FN `review(unsupported_evidence)`: *Salvia toxantha* (32.521667, 103.868056)
  - FN `review(unsupported_evidence)`: *Salvia toxantha* (30.790278, 101.535278)
  - FN `review(unsupported_evidence)`: *Salvia toxantha* (31.047778, 101.616111)
- **`01_plants_pmc13871199_2026`** (PhytoKeys):
  - FN `review(unsupported_evidence)`: *Lysimachia luzhouensis* (28.251, 105.764)
  - FN `review(unsupported_evidence)`: *Lysimachia luzhouensis* (28.254, 105.739)
  - FN `wrong_or_missing_cooccurring_species`: *Lysimachia wilsonii* (28.26, 105.734)
  - FN `wrong_or_missing_cooccurring_species`: *Lysimachia wilsonii* (28.263, 105.733)
- **`04_vertebrates_pmc13526328_2026`** (PeerJ):
  - FN `review(no_new_context)`: *Pristimantis cantrix* (0.659583, -77.645)
  - FN `review(unsupported_evidence)`: *Pristimantis cantrix* (0.5625, -77.711917)
  - FN `review(unsupported_evidence)`: *Pristimantis cantrix* (0.564694, -77.712056)
  - FN `review(unsupported_evidence)`: *Pristimantis cantrix* (0.567, -77.71325)
  - FN `review(unsupported_evidence)`: *Pristimantis cantrix* (0.518806, -77.764028)
  - FN `review(unsupported_evidence)`: *Pristimantis cantrix* (0.515999, -77.769306)
  - FN `review(no_new_context)`: *Pristimantis carchi* (0.76925, -78.042639)
  - FN `review(no_new_context)`: *Pristimantis carchi* (0.764944, -78.043999)
  - FN `review(no_new_context)`: *Pristimantis carchi* (0.774444, -78.041528)
  - FN `review(unsupported_evidence)`: *Pristimantis carchi* (0.566694, -77.718278)
  - FN `review(unsupported_evidence)`: *Pristimantis carchi* (0.567, -77.71325)
  - FN `review(unsupported_evidence)`: *Pristimantis carchi* (0.802778, -78.004667)
  - FN `review(unsupported_evidence)`: *Pristimantis levi* (0.768333, -78.051861)
  - FN `review(unsupported_evidence)`: *Pristimantis levi* (0.768528, -78.055583)
  - FN `review(unsupported_evidence)`: *Pristimantis marquezi* (0.679611, -77.797917)
- **`05_marine_ecological_surveys_pmc13202218_2026`** (Biodiversity Data Journal):
  - FN `agent_excluded(background)`: *Calonectris borealis* (39.051389, -28.014167)
  - FN `agent_excluded(background)`: *Calonectris borealis* (38.727778, -27.213333)
  - FN `agent_excluded(background)`: *Calonectris borealis* (38.465833, -28.333333)
  - FN `agent_excluded(background)`: *Calonectris borealis* (38.5825, -28.704722)
- **`05_marine_ecological_surveys_pmc13397064_2026`** (Biodiversity Data Journal):
  - FN `review(unsupported_evidence)`: *Scina nana* (35.5103, 35.4711)
  - FN `review(unsupported_evidence)`: *Scina nana* (35.4553, 35.4902)
