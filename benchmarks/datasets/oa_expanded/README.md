# `oa_expanded`

12 CC-BY 4.0 full-text JATS XML papers from Europe PMC across plants (3), fungi (3), vertebrates/marine (3), and negative controls (3), with **38** ground-truth records (`triple_ai_audited_no_human_signoff`; `human_signoff_completed: false`).

- `manifest.csv`: paper metadata, SHA-256 hashes, DOIs, and scanned point/table counts.
- `ground_truth/`: 12 CSV files (3 negative controls are header-only).
- `adjudication.json` & `spotcheck_packet.xlsx`: audit ledger and blank human sign-off packet.
- `documents/`: raw XML files (local-only, gitignored).

```bash
python scripts/verify_benchmarks.py --target oa_expanded
```
