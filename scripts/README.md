# `scripts/`

Reproducibility, corpus management, verification, and evaluation scripts for OccSift benchmarks. Run commands from the repository root using your virtualenv Python (e.g., `.venv/bin/python` or `.\.venv\Scripts\python.exe`).

| Script | Purpose |
|---|---|
| `build_oa_corpus.py` | Download or `--verify` the 100-paper CC-BY 4.0 JATS XML corpus (`benchmarks/datasets/oa_corpus_100/`) |
| `verify_benchmarks.py` | Unified deterministic verifier for `oa_expanded`, all 4 `oa_corpus_100` splits, `multilingual_pdf`, and `negative_controls` |
| `apply_human_signoff.py` | Ingest human reviewer sign-offs from `spotcheck_packet.xlsx` and upgrade provenance to `human_verified` |
| `eval_core.py` | Score the 20-file core evaluation suite (`oa_expanded` + `multilingual_pdf` + `human_external` + `negative_controls`) |
| `eval_corpus_100.py` | Score the 100-paper cross-journal stress test and `val_20` split |
| `eval_splits.py` | Score the `test_20`, `blind_a_20`, and `blind_b_20` splits across `v1`–`v4` runs |
| `eval_ablation.py` | Model-matched ablation (`PointAgent` full vs `--no-read` vs Standard Pipeline vs `ARETE 0.2`) |
| `eval_tabular.py` | Offline benchmark of heterogeneous ecological survey spreadsheets (`examples/sample_raw/tables/`) |
| `analyze_ecology.py` | Live GBIF Backbone taxonomic resolution, EOO fidelity, and HITL automation analysis |
| `run_matrix.py` | Run the optional multi-provider matrix defined in `configs/benchmark_matrix.yaml` |
| `baselines/` | External `arete 0.2` runner (`run_arete.R`) and output comparator (`compare_arete.py`) |

## Common Commands

```bash
python scripts/build_oa_corpus.py --verify
python scripts/verify_benchmarks.py

python scripts/eval_core.py --run-dir benchmarks/runs/mee_eval_v5 --out-dir output/core_eval
python scripts/eval_corpus_100.py --run-dir benchmarks/runs/oa_corpus_100_step_v4 --out-dir output/corpus_100
python scripts/eval_splits.py --split all --out-root output/splits
python scripts/eval_ablation.py --out-dir output/ablation
python scripts/eval_tabular.py --out-dir output/tabular
python scripts/run_matrix.py --dry-run
```
