# 100-Paper Production Stress Test & 20-Paper Benchmark (`oa_corpus_100_step_v3`)

- **Engine:** `occsift points` (`PointAgent`, **zero `src/occsift/` changes** before/during run)
- **Provider / Model:** `air-outer` / `step-canvas-internal` (`--max-calls 8 --max-tokens 1024 --max-retries 1 --max-reads 2`)

## Part 1 — Full 100-Paper Stress Test

- **Completion:** **100/100** clean completions (`errors=0`, types={})
- **Coordinates & Decisions:** `877` mentions → `669` linked (`605` unique records), `71` excluded, `137` review (**15.62%** review rate)
- **Cost:** `149` API calls, `231,467` total tokens (**2723.1 tokens / positive paper**)
- **WGS84 Validity:** `0` invalid coordinates
- **15 Negative Controls (113 tables):** `mentions=0`, `records=0`, `calls=0`, `tokens=0`

| Stratum | Papers | OK | Err | Mentions | Linked | Excluded | Review | Records | Calls | Tokens |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `01_plants` | 20 | 20 | 0 | 168 | 117 | 12 | 39 | 112 | 34 | 50,177 |
| `02_fungi_lichens` | 20 | 20 | 0 | 200 | 165 | 3 | 32 | 151 | 35 | 57,762 |
| `03_invertebrates` | 20 | 20 | 0 | 192 | 150 | 8 | 34 | 121 | 36 | 50,639 |
| `04_vertebrates` | 15 | 15 | 0 | 232 | 216 | 6 | 10 | 200 | 30 | 54,231 |
| `05_marine_ecological_surveys` | 10 | 10 | 0 | 85 | 21 | 42 | 22 | 21 | 14 | 18,658 |
| `06_negative_controls` | 15 | 15 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |

### By Journal / Publisher (All 100 Papers)

| Journal | Papers | OK | Err | Mentions | Linked | Excluded | Review | Records | Tokens |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Biodiversity Data Journal | 26 | 26 | 0 | 191 | 42 | 62 | 87 | 37 | 55,679 |
| ZooKeys | 24 | 24 | 0 | 331 | 314 | 6 | 11 | 275 | 79,551 |
| MycoKeys | 12 | 12 | 0 | 95 | 87 | 1 | 7 | 79 | 22,754 |
| PhytoKeys | 12 | 12 | 0 | 115 | 108 | 0 | 7 | 105 | 28,823 |
| Journal of Fungi | 8 | 8 | 0 | 105 | 78 | 2 | 25 | 72 | 35,008 |
| PLOS One | 8 | 8 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| Scientific Reports | 7 | 7 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| PeerJ | 3 | 3 | 0 | 40 | 40 | 0 | 0 | 37 | 9,652 |

## Part 2 — Strictly Held-Out `gold_20` Accuracy Evaluation

> **Leak-Free Guarantee:** Both blind subagents finished annotating `gold_20` (`IAA F1 = 1.000`, 71/71 rows) **before** any `occsift` model prediction ran. Status: `dual_subagent_adjudicated_pending_human_signoff` (spot-check packet: `benchmarks/oa_corpus_100/gold_20/annotation/human_spotcheck_packet_20.xlsx`).

**Overall (`gold_20`, 20 papers, 71 GT):** TP=71, FP=1, FN=0, **Precision=0.986**, **Recall=1.000**, **F1=0.993**, MeanErr=0.0006 km, Grounding=1.0, Tokens=22,328

### By Stratum (`gold_20`)

| Stratum | Papers | GT | Pred | TP | FP | FN | Precision | Recall | F1 | MeanErr (km) | Grounding | Review | Tokens |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `01_plants` | 3 | 13 | 14 | 13 | 1 | 0 | 0.929 | 1.000 | 0.963 | 0.0035 | 1.000 | 1 | 3,787 |
| `02_fungi_lichens` | 4 | 22 | 22 | 22 | 0 | 0 | 1.000 | 1.000 | 1.000 | 0.0000 | 1.000 | 0 | 5,684 |
| `03_invertebrates` | 3 | 9 | 9 | 9 | 0 | 0 | 1.000 | 1.000 | 1.000 | 0.0000 | 1.000 | 0 | 3,375 |
| `04_vertebrates` | 3 | 19 | 19 | 19 | 0 | 0 | 1.000 | 1.000 | 1.000 | 0.0000 | 1.000 | 0 | 5,965 |
| `05_marine_ecological_surveys` | 3 | 8 | 8 | 8 | 0 | 0 | 1.000 | 1.000 | 1.000 | 0.0000 | 1.000 | 0 | 3,517 |
| `06_negative_controls` | 4 | 0 | 0 | 0 | 0 | 0 | 1.000 | 1.000 | 1.000 | — | — | 0 | 0 |

### By Journal / Publisher (`gold_20`)

| Journal | Papers | GT | Pred | TP | FP | FN | Precision | Recall | F1 | Review | Tokens |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Biodiversity Data Journal | 5 | 12 | 13 | 12 | 1 | 0 | 0.923 | 1.000 | 0.960 | 1 | 5,763 |
| Journal of Fungi | 2 | 12 | 12 | 12 | 0 | 0 | 1.000 | 1.000 | 1.000 | 0 | 2,862 |
| MycoKeys | 2 | 10 | 10 | 10 | 0 | 0 | 1.000 | 1.000 | 1.000 | 0 | 2,822 |
| PLOS One | 2 | 0 | 0 | 0 | 0 | 0 | 1.000 | 1.000 | 1.000 | 0 | 0 |
| PeerJ | 1 | 15 | 15 | 15 | 0 | 0 | 1.000 | 1.000 | 1.000 | 0 | 3,492 |
| PhytoKeys | 2 | 12 | 12 | 12 | 0 | 0 | 1.000 | 1.000 | 1.000 | 0 | 2,678 |
| Scientific Reports | 2 | 0 | 0 | 0 | 0 | 0 | 1.000 | 1.000 | 1.000 | 0 | 0 |
| ZooKeys | 4 | 10 | 10 | 10 | 0 | 0 | 1.000 | 1.000 | 1.000 | 0 | 4,711 |

### Per-Paper Held-Out Breakdown (`gold_20`)

| paper_id | stratum | journal | GT | Pred | TP | FP | FN | P | R | F1 | Review | Tokens | Error |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| `01_plants_pmc13717514_2026` | `01_plants` | PhytoKeys | 5 | 5 | 5 | 0 | 0 | 1.000 | 1.000 | 1.000 | 0 | 1,103 | — |
| `01_plants_pmc13782977_2026` | `01_plants` | Biodiversity Data Journal | 1 | 2 | 1 | 1 | 0 | 0.500 | 1.000 | 0.667 | 1 | 1,109 | — |
| `01_plants_pmc13871199_2026` | `01_plants` | PhytoKeys | 7 | 7 | 7 | 0 | 0 | 1.000 | 1.000 | 1.000 | 0 | 1,575 | — |
| `02_fungi_lichens_pmc13515007_2026` | `02_fungi_lichens` | Journal of Fungi | 4 | 4 | 4 | 0 | 0 | 1.000 | 1.000 | 1.000 | 0 | 1,219 | — |
| `02_fungi_lichens_pmc13804337_2026` | `02_fungi_lichens` | Journal of Fungi | 8 | 8 | 8 | 0 | 0 | 1.000 | 1.000 | 1.000 | 0 | 1,643 | — |
| `02_fungi_lichens_pmc13834930_2026` | `02_fungi_lichens` | MycoKeys | 7 | 7 | 7 | 0 | 0 | 1.000 | 1.000 | 1.000 | 0 | 1,551 | — |
| `02_fungi_lichens_pmc13839321_2026` | `02_fungi_lichens` | MycoKeys | 3 | 3 | 3 | 0 | 0 | 1.000 | 1.000 | 1.000 | 0 | 1,271 | — |
| `03_invertebrates_pmc13421426_2026` | `03_invertebrates` | Biodiversity Data Journal | 3 | 3 | 3 | 0 | 0 | 1.000 | 1.000 | 1.000 | 0 | 1,137 | — |
| `03_invertebrates_pmc13740958_2026` | `03_invertebrates` | ZooKeys | 4 | 4 | 4 | 0 | 0 | 1.000 | 1.000 | 1.000 | 0 | 1,197 | — |
| `03_invertebrates_pmc13875049_2026` | `03_invertebrates` | ZooKeys | 2 | 2 | 2 | 0 | 0 | 1.000 | 1.000 | 1.000 | 0 | 1,041 | — |
| `04_vertebrates_pmc13526328_2026` | `04_vertebrates` | PeerJ | 15 | 15 | 15 | 0 | 0 | 1.000 | 1.000 | 1.000 | 0 | 3,492 | — |
| `04_vertebrates_pmc13749064_2026` | `04_vertebrates` | ZooKeys | 1 | 1 | 1 | 0 | 0 | 1.000 | 1.000 | 1.000 | 0 | 1,297 | — |
| `04_vertebrates_pmc13755816_2026` | `04_vertebrates` | ZooKeys | 3 | 3 | 3 | 0 | 0 | 1.000 | 1.000 | 1.000 | 0 | 1,176 | — |
| `05_marine_ecological_surveys_pmc13202218_2026` | `05_marine_ecological_surveys` | Biodiversity Data Journal | 4 | 4 | 4 | 0 | 0 | 1.000 | 1.000 | 1.000 | 0 | 1,025 | — |
| `05_marine_ecological_surveys_pmc13397064_2026` | `05_marine_ecological_surveys` | Biodiversity Data Journal | 2 | 2 | 2 | 0 | 0 | 1.000 | 1.000 | 1.000 | 0 | 1,418 | — |
| `05_marine_ecological_surveys_pmc13782978_2026` | `05_marine_ecological_surveys` | Biodiversity Data Journal | 2 | 2 | 2 | 0 | 0 | 1.000 | 1.000 | 1.000 | 0 | 1,074 | — |
| `06_negative_controls_pmc13578241_2026` | `06_negative_controls` | Scientific Reports | 0 | 0 | 0 | 0 | 0 | 0.000 | 0.000 | 0.000 | 0 | 0 | — |
| `06_negative_controls_pmc13578756_2026` | `06_negative_controls` | Scientific Reports | 0 | 0 | 0 | 0 | 0 | 0.000 | 0.000 | 0.000 | 0 | 0 | — |
| `06_negative_controls_pmc13877117_2026` | `06_negative_controls` | PLOS One | 0 | 0 | 0 | 0 | 0 | 0.000 | 0.000 | 0.000 | 0 | 0 | — |
| `06_negative_controls_pmc13893143_2026` | `06_negative_controls` | PLOS One | 0 | 0 | 0 | 0 | 0 | 0.000 | 0.000 | 0.000 | 0 | 0 | — |

### Held-Out Error Taxonomy (`gold_20`)

- FN causes: `{}`
- Stress-test review reasons (100 papers): `{'unsupported_evidence': 37, 'ambiguous': 42, 'invalid_decision': 48, 'read_limit': 10}`

- **`01_plants_pmc13782977_2026`** (Biodiversity Data Journal):
  - FP: *Bryopsis nana* (36.80592, 2.90537)
