# `tools/` Index

Utility scripts are grouped by lifecycle stage. Run commands from the repository root using your project virtualenv Python (e.g. `.\.venv\Scripts\python.exe` on Windows).

| Directory | Purpose | Key Scripts |
|---|---|---|
| [`corpus/`](corpus/) | Corpus download, manifest/hash validation, blinded packet generation, and ground-truth construction | `build_oa_corpus_100.py`, `expand_oa_corpus.py`, `manage_benchmark_corpus.py`, `build_oa_ground_truth.py`, `build_gold_20.py`, `build_final_test_20.py`, `build_final_blind_20.py`, `build_final_blind_20_b.py`, `build_annotation_packet.py`, `compute_annotation_agreement.py` |
| [`verify/`](verify/) | Deterministic XML verification, 3rd-pass AI audit writing, and human sign-off ingestion | `verify_oa_ground_truth.py`, `verify_gold_20.py`, `verify_final_test_20.py`, `verify_final_blind_20.py`, `verify_final_blind_20_b.py`, `write_third_pass_audit.py`, `apply_human_signoff.py` |
| [`eval/`](eval/) | Benchmark evaluation, ablations, tabular testing, live GBIF ecological study, and multi-model matrix runner | `eval_mee_v2.py`, `eval_oa_corpus_100.py`, `eval_final_test_20.py`, `eval_final_blind_20.py`, `eval_final_blind_20_b.py`, `eval_model_matched_ablation.py`, `eval_tabular_benchmark.py`, `analyze_ecological_impact.py`, `run_multi_model_matrix.py`, `run_chunking_ablation.py` |
| [`baselines/`](baselines/) | Head-to-head `arete 0.2` runners, prompt-matched comparators, diagnostics, and relation-path replay | `run_arete_air_outer.R`, `run_arete_batch.py`, `compare_arete.py`, `compare_prompt_matched.py`, `run_prompt_matched_occsift.py`, `diagnose_benchmark_run.py`, `replay_relation_paths.py` |
| *(root)* | Reproducibility lock generator | `write_environment_lock.py` |

## Common Commands

```powershell
$p = ".\.venv\Scripts\python.exe"

# Verify corpus integrity & all 5 ground-truth suites
& $p tools\corpus\build_oa_corpus_100.py --verify
& $p tools\verify\verify_oa_ground_truth.py
& $p tools\verify\verify_gold_20.py
& $p tools\verify\verify_final_test_20.py
& $p tools\verify\verify_final_blind_20.py
& $p tools\verify\verify_final_blind_20_b.py

# Score runs (requires local benchmarks/runs/ outputs)
& $p tools\eval\eval_mee_v2.py --run-dir benchmarks\runs\mee_eval_v5
& $p tools\eval\eval_oa_corpus_100.py --run-dir benchmarks\runs\oa_corpus_100_step_v4
& $p tools\eval\eval_final_blind_20_b.py

# Ingest human reviewer sign-offs (dry-run by default; add --apply to upgrade to human_verified)
& $p tools\verify\apply_human_signoff.py benchmarks\oa_corpus_100\final_blind_20_b\annotation\human_spotcheck_packet_blind_20_b.xlsx --reviewer-type human
```
