# Benchmarks & Evaluation Index

Total curated corpus across the repository: **120 unique papers** (`100` held-out CC-BY 4.0 XMLs in `oa_corpus_100` + `12` in `oa_expanded_v1` + `4` PDFs in `clean_final_v1` + `1` external human GT + `3` negative-control PDFs).

## Corpora

| Directory | Papers | Contents & Provenance |
|---|---:|---|
| [oa_corpus_100](oa_corpus_100/README.md) | 100 | **Stratified CC-BY 4.0 JATS XML corpus** across 6 strata (`01_plants` 20, `02_fungi_lichens` 20, `03_invertebrates` 20, `04_vertebrates` 15, `05_marine_ecological_surveys` 10, `06_negative_controls` 15) spanning 8 peer-reviewed journals (`877` coordinate mentions, `319` tables, `17.51 MB`, **0 overlap** with existing benchmarks). All 4 splits are **triple-AI audited** (`triple_ai_audited_no_human_signoff`, `human_signoff_completed: false`; [THIRD_PASS_AUDIT_SUMMARY.md](THIRD_PASS_AUDIT_SUMMARY.md)): `gold_20/` (`val_20`, **67** GT rows, 4 island centroids rejected), `final_test_20/` (**93** GT rows, 1 copy-paste rejected), `final_blind_20/` (**138** GT rows, blind at `5bf5736`), strictly frozen `final_blind_20_b/` (**183** GT rows, pre-registered at `1f06ed5`, frozen at `af827cb`, raw IAA `F1 = 0.967`, 1 historical holotype rejected), and **`12` untouched papers** in `remaining_pool` ([splits.json](oa_corpus_100/splits.json)). |
| [oa_expanded_v1](oa_expanded_v1/README.md) | 12 | Annotated CC-BY 4.0 JATS XML evaluation set (Plants 3, Fungi 3, Vertebrates/Marine 3, Negative Controls 3; **38** GT rows, triple-AI audited `triple_ai_audited_no_human_signoff`, `38/38` + `31/31` accepted). |
| [clean_final_v1](clean_final_v1/README.md) | 4 | Multilingual PDF benchmark (EN/ES, 57 explicit coordinate records; AI-assisted source audit). |
| `human_external_v1` *(local-only, gitignored)* | 1 | External `arete` `holzapfelae` ground-truth sample (12 rows + reviewed copy + raw source text). |
| [negative_papers_v1](negative_papers_v1/README.md) | 3 | Negative-control PDFs (header-only GT CSVs). |
| `literature_candidates/supplements` | — | Two lightweight fixture files (`ptychtolaemus_2025.xml`, `ptychtolaemus_2025_s2.xlsx`) required by `tests/test_study_agent.py`. |

## Curated Benchmark Reports (`benchmarks/reports/`, tracked in Git)

Raw per-paper run directories live locally under `benchmarks/runs/` (gitignored). Compact milestone summaries (`README.md` / `summary.json`) are published under `benchmarks/reports/`:

| Directory | Description |
|---|---|
| [final_blind_20_b_eval](reports/final_blind_20_b_eval/README.md) | **Strictly leak-free blind test #3** (`183` audited GT, 20 XMLs, pre-registered at `1f06ed5`, engine frozen at `af827cb`): `v1` `0.764` → `v2` `0.821` → `v3` `0.770` → frozen `v4` `P=0.861, R=0.743, F1=0.798`, MeanErr `0.0 km`, Grounding `1.0` (`pmc13650591` `39/39`, `pmc13782980` `22/22`, `pmc13812795` `12/12`, `pmc13839291` `33/35`, 3 negs `0/0/0/0`; failure modes: basionyms in `pmc13723010`, host-vs-parasite in `pmc13570258`, conservative review in `pmc13797744`). |
| [oa_corpus_100_step_v4](reports/oa_corpus_100_step_v4/README.md) | **Phase 2c 100-paper stress test** (frozen `af827cb`, `step-canvas-internal`): `100/100` ok, `0` errors, `647` linked (`587` unique), `90` excluded, `140` review (`15.96%`), `15` neg `0/0/0/0`, `val_20` (67 GT) `P=0.931, R=1.000, F1=0.964`. |
| [mee_eval_v5](reports/mee_eval_v5/README.md) | **Phase 2c unified 20-file evaluation** (frozen `af827cb`, `step-canvas-internal`): `oa_expanded_v1` `0.904`, `clean_final_v1` `1.000`, `holzapfelae` raw `0.818` / rev `0.909`, 6 negs `0/0/0/0`, overall `0.947`, `79.5%` fewer tokens than historical `arete 0.2`. |
| [final_blind_20_eval](reports/final_blind_20_eval/README.md) | **Blind test #2** (`138` audited GT, pre-registered at `53d7ca5`): `v1` `0.719` → `v2` `0.734` → frozen blind `v3` (`5bf5736`) `0.726` → Phase 2c diagnostic `v4` (`af827cb`) **`P=0.966, R=0.833, F1=0.895`**, MeanErr `0.0 km` (`0.966` excluding scope-boundary `pmc13531027`). |
| [final_test_20_eval](reports/final_test_20_eval/README.md) | **Final test progression** (`93` audited GT): `v1` `0.721` → strictly blind frozen `v2` (`4d0f210`) `0.700` → `v3` (`5bf5736`) `0.978` → `v4` (`af827cb`) `0.952`. |
| [oa_corpus_100_step_v3](reports/oa_corpus_100_step_v3/README.md) | Phase 2b 100-paper stress test (`5bf5736`): `100/100` ok, `0` errors, `669` linked (`605` unique), `137` review (`15.62%`), 15 neg `0/0/0/0`. |
| [mee_eval_v4](reports/mee_eval_v4/README.md) | Phase 2b (`5bf5736`) unified 20-file evaluation (`oa_expanded_v1`: `0.933`, `clean_final_v1`: `1.000`, `holzapfelae`: raw `0.818` / rev `0.909`, 6 negs `0/0/0/0`, overall `0.957`). |
| [model_matched_ablation_v1](reports/model_matched_ablation_v1/README.md) | Same-model (`step-canvas-internal`) ablation & head-to-head: `PointAgent` full vs `--no-read` (both `F1=0.967`), `PointAgent` vs `Standard Pipeline` (8 shared PDF/TXT: `0.971` / `20,095` tok vs `0.825` / `420,725` tok), and `ARETE 0.2` (incl. Spanish crash, `megachilidae` `0` rows, `23` raw FP rows on neg control, default 8k reasoning exhaustion). |
| [tabular_benchmark_v1](reports/tabular_benchmark_v1/README.md) | 4 real Chinese ecological survey `.xls`/`.xlsx` tables (`3,877/3,877` valid WGS84, `0` LLM tokens, `4.905 s`, DwC CSV & GeoJSON roundtrip PASS). |
| [ecological_impact_v1](reports/ecological_impact_v1/README.md) | Live GBIF Backbone resolution (`236/260` = `90.77%`, `689` records, `0` API errors), 6-suite EOO fidelity (`1.0000` on `oa_expanded_v1`/`clean_final_v1`/`val_20`/`final_blind_20_b`, `0.8597` on `final_test_20`, `0.9069` on `final_blind_20`), and HITL automation (`84.04%` on `oa_corpus_100_step_v4`). |
| [oa_corpus_100_step_v2](reports/oa_corpus_100_step_v2/README.md) | Post-Phase-1 100-paper stress test (`100/100` ok, `0` errors, `16.67%` review, 15 neg `0/0/0/0`). |
| [oa_corpus_100_step_v1](reports/oa_corpus_100_step_v1/README.md) | **Zero-touch pre-fix held-out baseline** (`96/100` ok, `4` `KeyError`, `29.79%` review). |
| [mee_eval_v3](reports/mee_eval_v3/README.md) | Post-Phase-1 unified 20-file evaluation (`oa_expanded_v1`: `F1=0.960`, `clean_final_v1`: `F1=1.000`, `holzapfelae`: raw `0.818` / rev `0.909`, overall `F1=0.967`). |
| `mee_eval_v2`, `point_agent_step_v1`, `oa_expanded_step_v1`, `holdout_eval_v1`, `arete_dev_v1` *(local-only)* | Earlier pilot and development runs retained locally under gitignored `benchmarks/runs/`. |

## Verification Commands

Run from `F:\OccSift` using the project virtualenv Python:

```powershell
& ".\.venv\Scripts\python.exe" tools\corpus\build_oa_corpus_100.py --verify
& ".\.venv\Scripts\python.exe" tools\verify\verify_gold_20.py
& ".\.venv\Scripts\python.exe" tools\verify\verify_final_test_20.py
& ".\.venv\Scripts\python.exe" tools\verify\verify_final_blind_20.py
& ".\.venv\Scripts\python.exe" tools\verify\verify_final_blind_20_b.py
& ".\.venv\Scripts\python.exe" tools\verify\verify_oa_ground_truth.py
& ".\.venv\Scripts\python.exe" tools\eval\eval_mee_v2.py --run-dir benchmarks\runs\mee_eval_v5
& ".\.venv\Scripts\python.exe" tools\eval\eval_oa_corpus_100.py --run-dir benchmarks\runs\oa_corpus_100_step_v4
& ".\.venv\Scripts\python.exe" tools\eval\eval_final_test_20.py --v3-dir benchmarks\runs\oa_corpus_100_step_v4
& ".\.venv\Scripts\python.exe" tools\eval\eval_final_blind_20.py --v4-dir benchmarks\runs\oa_corpus_100_step_v4
& ".\.venv\Scripts\python.exe" tools\eval\eval_final_blind_20_b.py
& ".\.venv\Scripts\python.exe" tools\eval\eval_model_matched_ablation.py
& ".\.venv\Scripts\python.exe" tools\eval\eval_tabular_benchmark.py
& ".\.venv\Scripts\python.exe" tools\eval\analyze_ecological_impact.py
& ".\.venv\Scripts\python.exe" tools\eval\run_multi_model_matrix.py --dry-run
& ".\.venv\Scripts\python.exe" tools\corpus\manage_benchmark_corpus.py --corpus benchmarks\clean_final_v1 validate
& ".\.venv\Scripts\python.exe" tools\corpus\manage_benchmark_corpus.py --corpus benchmarks\negative_papers_v1 validate
```

## Notes

- **MinerU cloud comparison:** Retrying `occsift points --mineru` on `en_isopods_brazil_caves_2024.pdf` hit `ConnectError: [SSL: UNEXPECTED_EOF_WHILE_READING]` downloading the parsed zip from `cdn-mineru.openxlab.org.cn` (two attempts; not retried further).
- **Single-model framing & optional multi-model template:** Primary benchmarks run on `step-canvas-internal` (`air-outer`). [multi_model_mee.yaml](matrices/multi_model_mee.yaml) is retained as an optional 6-provider community replication template.
- **Provenance & human sign-off CLI:** All 5 spot-check packets (`oa_expanded_v1`, `gold_20`/`val_20`, `final_test_20`, `final_blind_20`, `final_blind_20_b` — 92 papers, 519 kept GT rows) carry `triple_ai_audited_no_human_signoff` (`human_signoff` blank, `human_signoff_completed: false`; see [THIRD_PASS_AUDIT_SUMMARY.md](THIRD_PASS_AUDIT_SUMMARY.md)). Future human reviewers can upgrade any packet via `tools\verify\apply_human_signoff.py --reviewer-type human --apply`.
