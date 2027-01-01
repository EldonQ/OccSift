# Working with the data

Run commands from the repository root in an activated Python environment. Use `occsift points` for ordinary extraction. The scripts here support specific batches and benchmarks.

## Check local inputs

```sh
python scripts/build_oa_corpus.py --verify
python scripts/verify_benchmarks.py
```

These checks need the [local benchmark documents](../benchmarks/README.md). Running `build_oa_corpus.py` without `--verify` builds or resumes the XML corpus. `fetch_oa_pdfs.py` and `fetch_zh_oa_pdfs.py` download PDFs and write manifests. `batch_extract_papers.py` runs a resumable MinerU and PointAgent batch. Use an explicit `--input-dir` and a fresh `--out-dir` for a new batch.

## Replay saved predictions

To test coordinate errors on copies of the saved predictions, follow the [spatial replay](../docs/spatial.md) and run `python scripts/eval/spatial.py` with the same input directories. It requires the optional spatial dependencies and cached reference layers.

The following commands run offline with the corresponding local inputs. They do not need LLM credentials.

```sh
python scripts/eval/arete_20.py --summarize-only --out output/arete_20.json
python scripts/eval/core.py --out-dir output/core
python scripts/eval/corpus_100.py --out-dir output/corpus_100
python scripts/eval/splits.py --split all --out-root output/splits
python scripts/eval/ablation.py --out-dir output/ablation
python scripts/eval/tabular.py --out-dir output/tabular
```

- The arete comparison reads `data/outputs/arete_20_eval/` and `data/outputs/pdf_corpus_eval/mineru_full/` for the same 20 PDFs. `baselines/compare_arete.py` compares a single pair of outputs.
- Core, corpus, split and ablation scoring read saved `benchmarks/runs/` directories. The historical `mee_eval_v3` and `mee_eval_v5` names identify input data.
- Tabular scoring reads `examples/sample_raw/tables/` and checks exports. The tables are local.
- `eval/pdf_corpus.py`, `eval/scanned_ocr.py`, `eval/zh_corpus.py` and `eval/matrix.py` support fresh runs that can call external services. Inspect `--help` before running them. Keep [historical summaries](../benchmarks/results/) separate from working outputs.

To run the R baseline, install CRAN arete, make `Rscript` available on PATH or set `RSCRIPT`, and configure `ARETE_VENV` (default `.cache/arete_venv`). `baselines/run_arete.R` reads `AIR_OUTER_API_KEY` and `AIR_OUTER_MODEL` from `.env`. The cohort runner supplies `ARETE_INPUT` and `ARETE_OUT_DIR` for each document. Omitting `--summarize-only` can submit uncached inputs to the configured service.

## Review annotations

```sh
python scripts/review/build_spotcheck.py
python scripts/review/score_spotcheck.py --reviewer-name "Reviewer initials"
```

The builder writes a **blank** workbook to `output/spotcheck/` and refuses to overwrite it. Fill in the review columns before scoring. Supply `--xlsx` when scoring another copy. The archived workbook under `benchmarks/human_spotcheck/` retains its original instructions. Use the current commands above.

For a full dataset packet, preview the sign-off with `python scripts/review/apply_signoff.py path/to/spotcheck_packet.xlsx`. Adding `--apply` updates the corresponding labels and adjudication file when the packet is complete.
