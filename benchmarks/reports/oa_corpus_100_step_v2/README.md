# 100-Paper Production Stress Test & 20-Paper Benchmark (`oa_corpus_100_step_v2`)

- **Engine:** `occsift points` (`PointAgent`, **zero `src/occsift/` changes** before/during run)
- **Provider / Model:** `air-outer` / `step-canvas-internal` (`--max-calls 8 --max-tokens 1024 --max-retries 1 --max-reads 2`)

## Part 1 — Full 100-Paper Stress Test

- **Completion:** **100/100** clean completions (`errors=0`, types={})
- **Coordinates & Decisions:** `876` mentions → `630` linked (`569` unique records), `100` excluded, `146` review (**16.67%** review rate)
- **Cost:** `150` API calls, `212,184` total tokens (**2496.3 tokens / positive paper**)
- **WGS84 Validity:** `0` invalid coordinates
- **15 Negative Controls (113 tables):** `mentions=0`, `records=0`, `calls=0`, `tokens=0`

| Stratum | Papers | OK | Err | Mentions | Linked | Excluded | Review | Records | Calls | Tokens |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `01_plants` | 20 | 20 | 0 | 168 | 115 | 8 | 45 | 110 | 37 | 46,724 |
| `02_fungi_lichens` | 20 | 20 | 0 | 200 | 154 | 3 | 43 | 143 | 29 | 43,353 |
| `03_invertebrates` | 20 | 20 | 0 | 191 | 145 | 31 | 15 | 116 | 32 | 44,150 |
| `04_vertebrates` | 15 | 15 | 0 | 232 | 196 | 6 | 30 | 181 | 35 | 57,697 |
| `05_marine_ecological_surveys` | 10 | 10 | 0 | 85 | 20 | 52 | 13 | 19 | 17 | 20,260 |
| `06_negative_controls` | 15 | 15 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |

### By Journal / Publisher (All 100 Papers)

| Journal | Papers | OK | Err | Mentions | Linked | Excluded | Review | Records | Tokens |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Biodiversity Data Journal | 26 | 26 | 0 | 190 | 41 | 87 | 62 | 35 | 46,429 |
| ZooKeys | 24 | 24 | 0 | 331 | 303 | 9 | 19 | 265 | 81,190 |
| MycoKeys | 12 | 12 | 0 | 95 | 93 | 1 | 1 | 84 | 20,350 |
| PhytoKeys | 12 | 12 | 0 | 115 | 106 | 1 | 8 | 103 | 32,424 |
| Journal of Fungi | 8 | 8 | 0 | 105 | 61 | 2 | 42 | 59 | 23,003 |
| PLOS One | 8 | 8 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| Scientific Reports | 7 | 7 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| PeerJ | 3 | 3 | 0 | 40 | 26 | 0 | 14 | 23 | 8,788 |

## Part 2 — Strictly Held-Out `gold_20` Accuracy Evaluation

> **Leak-Free Guarantee:** Both blind subagents finished annotating `gold_20` (`IAA F1 = 1.000`, 71/71 rows) **before** any `occsift` model prediction ran. Status: `dual_subagent_adjudicated_pending_human_signoff` (spot-check packet: `benchmarks/oa_corpus_100/gold_20/annotation/human_spotcheck_packet_20.xlsx`).

**Overall (`gold_20`, 20 papers, 71 GT):** TP=67, FP=1, FN=4, **Precision=0.985**, **Recall=0.944**, **F1=0.964**, MeanErr=0.0007 km, Grounding=1.0, Tokens=22,207

### By Stratum (`gold_20`)

| Stratum | Papers | GT | Pred | TP | FP | FN | Precision | Recall | F1 | MeanErr (km) | Grounding | Review | Tokens |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `01_plants` | 3 | 13 | 14 | 13 | 1 | 0 | 0.929 | 1.000 | 0.963 | 0.0035 | 1.000 | 1 | 3,658 |
| `02_fungi_lichens` | 4 | 22 | 22 | 22 | 0 | 0 | 1.000 | 1.000 | 1.000 | 0.0000 | 1.000 | 0 | 5,520 |
| `03_invertebrates` | 3 | 9 | 5 | 5 | 0 | 4 | 1.000 | 0.556 | 0.714 | 0.0000 | 1.000 | 1 | 4,058 |
| `04_vertebrates` | 3 | 19 | 19 | 19 | 0 | 0 | 1.000 | 1.000 | 1.000 | 0.0000 | 1.000 | 0 | 5,793 |
| `05_marine_ecological_surveys` | 3 | 8 | 8 | 8 | 0 | 0 | 1.000 | 1.000 | 1.000 | 0.0000 | 1.000 | 0 | 3,178 |
| `06_negative_controls` | 4 | 0 | 0 | 0 | 0 | 0 | 1.000 | 1.000 | 1.000 | — | — | 0 | 0 |

### By Journal / Publisher (`gold_20`)

| Journal | Papers | GT | Pred | TP | FP | FN | Precision | Recall | F1 | Review | Tokens |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Biodiversity Data Journal | 5 | 12 | 13 | 12 | 1 | 0 | 0.923 | 1.000 | 0.960 | 1 | 5,338 |
| Journal of Fungi | 2 | 12 | 12 | 12 | 0 | 0 | 1.000 | 1.000 | 1.000 | 0 | 2,776 |
| MycoKeys | 2 | 10 | 10 | 10 | 0 | 0 | 1.000 | 1.000 | 1.000 | 0 | 2,744 |
| PLOS One | 2 | 0 | 0 | 0 | 0 | 0 | 1.000 | 1.000 | 1.000 | 0 | 0 |
| PeerJ | 1 | 15 | 15 | 15 | 0 | 0 | 1.000 | 1.000 | 1.000 | 0 | 3,406 |
| PhytoKeys | 2 | 12 | 12 | 12 | 0 | 0 | 1.000 | 1.000 | 1.000 | 0 | 2,592 |
| Scientific Reports | 2 | 0 | 0 | 0 | 0 | 0 | 1.000 | 1.000 | 1.000 | 0 | 0 |
| ZooKeys | 4 | 10 | 6 | 6 | 0 | 4 | 1.000 | 0.600 | 0.750 | 1 | 5,351 |

### Per-Paper Held-Out Breakdown (`gold_20`)

| paper_id | stratum | journal | GT | Pred | TP | FP | FN | P | R | F1 | Review | Tokens | Error |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| `01_plants_pmc13717514_2026` | `01_plants` | PhytoKeys | 5 | 5 | 5 | 0 | 0 | 1.000 | 1.000 | 1.000 | 0 | 1,060 | — |
| `01_plants_pmc13782977_2026` | `01_plants` | Biodiversity Data Journal | 1 | 2 | 1 | 1 | 0 | 0.500 | 1.000 | 0.667 | 1 | 1,066 | — |
| `01_plants_pmc13871199_2026` | `01_plants` | PhytoKeys | 7 | 7 | 7 | 0 | 0 | 1.000 | 1.000 | 1.000 | 0 | 1,532 | — |
| `02_fungi_lichens_pmc13515007_2026` | `02_fungi_lichens` | Journal of Fungi | 4 | 4 | 4 | 0 | 0 | 1.000 | 1.000 | 1.000 | 0 | 1,176 | — |
| `02_fungi_lichens_pmc13804337_2026` | `02_fungi_lichens` | Journal of Fungi | 8 | 8 | 8 | 0 | 0 | 1.000 | 1.000 | 1.000 | 0 | 1,600 | — |
| `02_fungi_lichens_pmc13834930_2026` | `02_fungi_lichens` | MycoKeys | 7 | 7 | 7 | 0 | 0 | 1.000 | 1.000 | 1.000 | 0 | 1,508 | — |
| `02_fungi_lichens_pmc13839321_2026` | `02_fungi_lichens` | MycoKeys | 3 | 3 | 3 | 0 | 0 | 1.000 | 1.000 | 1.000 | 0 | 1,236 | — |
| `03_invertebrates_pmc13421426_2026` | `03_invertebrates` | Biodiversity Data Journal | 3 | 3 | 3 | 0 | 0 | 1.000 | 1.000 | 1.000 | 0 | 1,094 | — |
| `03_invertebrates_pmc13740958_2026` | `03_invertebrates` | ZooKeys | 4 | 0 | 0 | 0 | 4 | 0.000 | 0.000 | 0.000 | 1 | 1,966 | — |
| `03_invertebrates_pmc13875049_2026` | `03_invertebrates` | ZooKeys | 2 | 2 | 2 | 0 | 0 | 1.000 | 1.000 | 1.000 | 0 | 998 | — |
| `04_vertebrates_pmc13526328_2026` | `04_vertebrates` | PeerJ | 15 | 15 | 15 | 0 | 0 | 1.000 | 1.000 | 1.000 | 0 | 3,406 | — |
| `04_vertebrates_pmc13749064_2026` | `04_vertebrates` | ZooKeys | 1 | 1 | 1 | 0 | 0 | 1.000 | 1.000 | 1.000 | 0 | 1,254 | — |
| `04_vertebrates_pmc13755816_2026` | `04_vertebrates` | ZooKeys | 3 | 3 | 3 | 0 | 0 | 1.000 | 1.000 | 1.000 | 0 | 1,133 | — |
| `05_marine_ecological_surveys_pmc13202218_2026` | `05_marine_ecological_surveys` | Biodiversity Data Journal | 4 | 4 | 4 | 0 | 0 | 1.000 | 1.000 | 1.000 | 0 | 937 | — |
| `05_marine_ecological_surveys_pmc13397064_2026` | `05_marine_ecological_surveys` | Biodiversity Data Journal | 2 | 2 | 2 | 0 | 0 | 1.000 | 1.000 | 1.000 | 0 | 1,242 | — |
| `05_marine_ecological_surveys_pmc13782978_2026` | `05_marine_ecological_surveys` | Biodiversity Data Journal | 2 | 2 | 2 | 0 | 0 | 1.000 | 1.000 | 1.000 | 0 | 999 | — |
| `06_negative_controls_pmc13578241_2026` | `06_negative_controls` | Scientific Reports | 0 | 0 | 0 | 0 | 0 | 0.000 | 0.000 | 0.000 | 0 | 0 | — |
| `06_negative_controls_pmc13578756_2026` | `06_negative_controls` | Scientific Reports | 0 | 0 | 0 | 0 | 0 | 0.000 | 0.000 | 0.000 | 0 | 0 | — |
| `06_negative_controls_pmc13877117_2026` | `06_negative_controls` | PLOS One | 0 | 0 | 0 | 0 | 0 | 0.000 | 0.000 | 0.000 | 0 | 0 | — |
| `06_negative_controls_pmc13893143_2026` | `06_negative_controls` | PLOS One | 0 | 0 | 0 | 0 | 0 | 0.000 | 0.000 | 0.000 | 0 | 0 | — |

### Held-Out Error Taxonomy (`gold_20`)

- FN causes: `{'agent_excluded(historical)': 3, 'review(ambiguous)': 1}`
- Stress-test review reasons (100 papers): `{'unsupported_evidence': 68, 'ambiguous': 51, 'invalid_decision': 27}`

- **`01_plants_pmc13782977_2026`** (Biodiversity Data Journal):
  - FP: *Bryopsis nana* (36.80592, 2.90537)
- **`03_invertebrates_pmc13740958_2026`** (ZooKeys):
  - FN `agent_excluded(historical)`: *Paradiestrammena aquilina* (5.8752, 117.9417)
  - FN `agent_excluded(historical)`: *Paradiestrammena aquilina* (5.5758, 117.603)
  - FN `agent_excluded(historical)`: *Paradiestrammena aquilina* (5.4972, 117.5561)
  - FN `review(ambiguous)`: *Paradiestrammena sabahensis* (4.7027, 116.9021)
