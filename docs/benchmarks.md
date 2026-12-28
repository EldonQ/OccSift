# Benchmarks & Verification

All primary LLM benchmarks below were evaluated on a single model (`step-canvas-internal` via `air-outer`) using `distance_threshold_km = 1.0` and deduplicated predictions. Machine-readable milestone summaries live under [`benchmarks/results/`](../benchmarks/results/).

## Dataset Inventory

120 unique peer-reviewed papers across 5 datasets under [`benchmarks/datasets/`](../benchmarks/datasets/):

| Dataset | Papers | Format | Ground Truth | Tracked in Git |
|---|---:|---|---:|---|
| `oa_corpus_100` | 100 | CC-BY 4.0 JATS XML (8 journals, 6 strata) | 481 across 4 splits (`val_20`: 67, `test_20`: 93, `blind_a_20`: 138, `blind_b_20`: 183) + 12 untouched | Metadata, GT CSVs, `adjudication.json`, `spotcheck_packet.xlsx` (`documents/` local) |
| `oa_expanded` | 12 | CC-BY 4.0 JATS XML (plants, fungi, vertebrates/marine, 3 negs) | 38 | Metadata, GT CSVs, `adjudication.json`, `spotcheck_packet.xlsx` (`documents/` local) |
| `multilingual_pdf` | 4 | EN/ES PDFs (bees, beetles, isopods, scorpions) | 57 | Metadata, `freeze.json`, GT CSVs (`documents/` local) |
| `negative_controls` | 3 | Non-occurrence PDFs (PLOS Comp. Biol.) | 0 | Metadata, `freeze.json`, header-only CSVs (`documents/` local) |
| `human_external` | 1 | External `arete` *Araneus holzapfelae* sample | 12 | Local only (gitignored) |

## Summary Results

### 1. Core 20-File Suite (`benchmarks/results/core_20_eval.json`)

| Suite | Papers | GT | Pred | TP | FP | FN | Precision | Recall | F1 | MeanErr (km) | Grounding | Tokens |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `oa_expanded` | 12 | 38 | 35 | 33 | 2 | 5 | 0.943 | 0.868 | 0.904 | 0.0000 | 1.000 | 12,662 |
| `multilingual_pdf` (EN + ES PDFs) | 4 | 57 | 57 | 57 | 0 | 0 | 1.000 | 1.000 | 1.000 | 0.0000 | 1.000 | 17,684 |
| `human_external` (raw GT) | 1 | 12 | 10 | 9 | 1 | 3 | 0.900 | 0.750 | 0.818 | 0.0000 | 1.000 | 3,445 |
| `human_external` (reviewed GT) | 1 | 12 | 10 | 10 | 0 | 2 | 1.000 | 0.833 | 0.909 | 0.0000 | 1.000 | 3,445 |
| Negative Controls (3 XML + 3 PDF) | 6 | 0 | 0 | 0 | 0 | 0 | 1.000 | 1.000 | 1.000 | — | — | 0 |
| **Overall (20 files)** | **20** | **107** | **102** | **99** | **3** | **8** | **0.971** | **0.925** | **0.947** | **0.0000** | **1.000** | **33,791** |

### 2. Cross-Journal Generalization (`oa_corpus_100`)

- **100-paper stress test** (`benchmarks/results/oa_corpus_100.json`): **100/100 completed**, `0` errors, `647` linked (`587` unique valid WGS84 records), `90` excluded, `140` routed to review (`15.96%`), **15/15 negative controls = `0` mentions / `0` tokens**, `237,888` total tokens.
- **`val_20`** (`67` GT): `P = 0.931`, `R = 1.000`, **`F1 = 0.964`**, MeanErr `0.0007 km`.
- **`test_20`** (`93` GT, `benchmarks/results/split_test_20.json`): frozen blind `0.700` → updated `v3` `0.979` / `v4` `0.952`.
- **`blind_a_20`** (`138` GT, `benchmarks/results/split_blind_a_20.json`): frozen blind `0.726` → updated `v4` **`0.895`** (`P = 0.966`, `R = 0.833`; `0.966` excluding coordinate-less pollinator matrix `pmc13531027`).
- **`blind_b_20`** (`183` GT, strictly leak-free blind test, `benchmarks/results/split_blind_b_20.json`): `P = 0.861`, `R = 0.743`, **`F1 = 0.798`**, MeanErr `0.0 km`, Grounding `1.000` (`pmc13650591` `39/39`, `pmc13782980` `22/22`, `pmc13812795` `12/12`, `pmc13839291` `33/35`, 3 negs `0/0/0/0`). Transparent failure modes: basionym/synonym naming in checklist `pmc13723010`, host-vs-parasite attribution in `pmc13570258`, conservative review gating in `pmc13797744`, and single-quote-for-seconds typos in `pmc13839291`.

### 3. Model-Matched Comparison (`benchmarks/results/model_matched_ablation.json`)

All systems ran on the exact same model (`step-canvas-internal`, points-only, `distance_threshold_km = 1.0`):

- **`PointAgent` full vs `--no-read` (20 files):** both `F1 = 0.967` (`31,578` vs `30,248` tokens).
- **`PointAgent` vs Standard Pipeline (8 shared PDF/TXT files incl. 3 negatives):** `PointAgent` **`F1 = 0.971`** (`20,095` tokens, `0` on negatives) vs Standard Pipeline `F1 = 0.825` (`420,725` tokens, `160,129` on negatives) — **`+0.146` F1 with `95.2%` fewer tokens**.
- **`PointAgent` vs `ARETE 0.2` (same model, `reasoning_effort=low`, `max_tokens=16000`):** across the 3 EN PDFs, `PointAgent` used **`77.2%` fewer tokens** (`14,492` vs `63,600`) and scored `1.000` on `megachilidae` (vs `ARETE` `0.000` / `0` rows). On Spanish `es_scorpions`, `PointAgent` scored `1.000` while `ARETE 0.2` returned `null_result`. On negative control `en_ensemble_ecosystem_2024`, `PointAgent` spent `0` tokens (`0` FP) while `ARETE 0.2` spent `35,713` tokens (`23` raw FP rows).

### 4. Tabular Surveys & Downstream Ecological Impact

- **Tabular survey benchmark** (`benchmarks/results/tabular_benchmark.json`): 4 real `.xls`/`.xlsx` ecological survey tables → **`3,877/3,877` valid WGS84 records**, **`0` LLM tokens**, DwC CSV + GeoJSON round-trip `PASS`.
- **Live GBIF Backbone & EOO fidelity** (`benchmarks/results/ecological_impact.json`): `689` occurrences (`260` unique names) → **`236/260` (`90.77%`)** resolved live (`0` API errors, `10` synonyms normalized); mean EOO ratio (Pred/GT) = **`1.0000`** on `oa_expanded`, `multilingual_pdf`, `val_20`, and `blind_b_20` (`0.8597` on `test_20`, `0.9069` on `blind_a_20`); **`84.04%`** automated resolution on `oa_corpus_100`.

## Ground-Truth Provenance & 3rd-Pass Audit

All 5 XML spot-check packets (**92 papers, 519 kept GT rows, 229 verified excluded coordinates**) carry honest status **`triple_ai_audited_no_human_signoff`** (`human_signoff_completed: false`; `human_signoff` / `human_comment` columns remain **0% populated** for future domain expert review):

| Packet | Papers | Audited | Kept GT | Rejected | Excluded Verified | Verifier |
|---|---:|---:|---:|---:|---:|---|
| `oa_expanded` | 12 | 38 | 38 | 0 | 31/31 | PASS (`38/38`) |
| `oa_corpus_100/val_20` | 20 | 71 | 67 | 4 | 29/29 | PASS (`67/67`) |
| `oa_corpus_100/test_20` | 20 | 94 | 93 | 1 | 15/15 | PASS (`93/93`) |
| `oa_corpus_100/blind_a_20` | 20 | 138 | 138 | 0 | 34/34 | PASS (`138/138`) |
| `oa_corpus_100/blind_b_20` | 20 | 184 | 183 | 1 | 120/120 | PASS (`181/183`*) |
| **Total** | **92** | **525** | **519** | **6** | **229/229** | **5/5 PASS** |

*\*Two diagnostic misses in `pmc13839291` stem from single quotes `'` printed for arc-seconds in the published XML (`28°48'31'N, 110°15'43'E` and `28°39'43'N, 110°4'26''E`).*

**Six rejected rows (verified directly against raw JATS XML):**
- `val_20` (`pmc13202218`, 4 rows): island-level study-area centroids for Graciosa, Terceira, Pico, and Faial (*Calonectris borealis*), not nest/colony point occurrences.
- `test_20` (`pmc13514841`, 1 row): contradictory author copy-paste pairing Huludao (`Liaoning`) locality with Qingdao (`Shandong`) coordinates (`36.06, 120.34`).
- `blind_b_20` (`pmc13782979`, 1 row): historical 1993 holotype (*Poa akmanii*, `38.08, 30.45`), not newly collected in this study.

Future domain experts can sign off directly inside any `spotcheck_packet.xlsx` and upgrade provenance via:

```bash
python scripts/apply_human_signoff.py path/to/spotcheck_packet.xlsx --reviewer-type human --apply
```

## Reproducing Checks

```bash
python scripts/build_oa_corpus.py --verify
python scripts/verify_benchmarks.py

# Re-score local runs (requires gitignored benchmarks/runs/)
python scripts/eval_core.py --run-dir benchmarks/runs/mee_eval_v5 --out-dir output/core_eval
python scripts/eval_corpus_100.py --run-dir benchmarks/runs/oa_corpus_100_step_v4 --out-dir output/corpus_100
python scripts/eval_splits.py --split all --out-root output/splits
python scripts/eval_ablation.py --out-dir output/ablation
python scripts/eval_tabular.py --out-dir output/tabular
python scripts/run_matrix.py --dry-run
```

## Third-Party Attribution

OccSift source code is licensed under the [MIT License](../LICENSE). Benchmark source papers, supplementary spreadsheets, and external baseline packages retain their own licenses (CC-BY-4.0 for Europe PMC and ZooKeys/EJT/PLOS datasets; GPL-3 for external [`arete`](https://cran.r-project.org/web/packages/arete/index.html) 0.2 invoked separately via R for baseline comparisons).
