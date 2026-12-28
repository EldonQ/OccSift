# Benchmarks

OccSift includes a curated **120-paper benchmark suite** under `benchmarks/datasets/`, archived milestone summaries under `benchmarks/results/`, and local raw run outputs under `benchmarks/runs/` (gitignored).

For complete evaluation tables, ablation comparisons, provenance details, and reproduction commands, see [docs/benchmarks.md](../docs/benchmarks.md).

## Layout

```text
benchmarks/
├── datasets/
│   ├── oa_corpus_100/        # 100 CC-BY 4.0 JATS XMLs (8 journals, 6 strata) + 4 splits
│   ├── oa_expanded/          # 12 CC-BY 4.0 JATS XMLs (38 GT rows)
│   ├── multilingual_pdf/     # 4 EN/ES PDFs (57 GT rows)
│   ├── negative_controls/    # 3 non-occurrence PDFs (0 GT rows)
│   └── human_external/       # External ARETE holzapfelae sample (local-only, gitignored)
├── results/                  # Tracked milestone JSON summaries (8 files)
└── runs/                     # Local raw prediction outputs (gitignored)
```

## Quick Verification

```bash
python scripts/build_oa_corpus.py --verify
python scripts/verify_benchmarks.py
```
