# OccSift

Taxon-agnostic Python toolkit for extracting, grounding, geocoding, taxonomically resolving, QC-ing, and exporting species occurrence records (Darwin Core CSV / JSON / GeoJSON) from scientific literature (PDF / JATS XML / DOCX / Markdown / TXT) and heterogeneous ecological survey spreadsheets.

> **Core design principle (First-Principles):** Coordinate extraction is deterministic geometry/parsing; species-to-coordinate attribution and role filtering (*focal occurrence* vs *host*, *comparative museum material*, *distribution range*, *reference*) is contextual language reasoning. The flagship **`PointAgent`** (`occsift points`) anchors deterministically on every printed coordinate pair first, injects ancestor heading breadcrumbs, and spends LLM tokens strictly on verifiable, span-grounded linking decisions.

## Quickstart

From `F:\OccSift` using the project virtualenv Python (never global Python):

```powershell
$p = ".\.venv\Scripts\python.exe"

# 1. Offline regression tests
& $p -m pytest -q

# 2. Zero-cost local coordinate scan (no API key, no upload)
& $p -m occsift.cli points benchmarks/oa_expanded_v1/documents/fungi/fungi_pmc13883042_2026.xml --scan-only

# 3. Extract occurrences with any configured cloud or local LLM
& $p -m occsift.cli points benchmarks/oa_expanded_v1/documents --provider air-outer --max-calls 8 --max-tokens 1024 --max-retries 1 --max-reads 2 -o output/points

# 4. Extract from ecological spreadsheets / offline demo
& $p -m occsift.cli extract examples/sample_paper_en.txt examples/sample_paper_zh.txt --provider mock -o output

# 5. Optional Streamlit HITL review workbench
& $p -m occsift.cli ui
```

## Multi-Provider LLM Configuration

Copy `.env.example` to `.env` and fill in your provider credentials (never commit `.env`):

```dotenv
AIR_OUTER_API_KEY=
AIR_OUTER_MODEL=step-canvas-internal
# Optional: MINERU_API_KEY=   (only needed for --mineru cloud PDF OCR)
```

Supported provider presets (`occsift providers`): `air-outer`, `openai`, `deepseek`, `qwen`, `qianwenai`, `qianwenai-plan`, `gemini`, `openrouter`, `anthropic`, `ollama`, `vllm`, `lmstudio`, `custom`, and `mock`. Check connectivity with `occsift doctor --provider <name>`.

## Verified Cross-Kingdom Benchmarks (Single-Model: `step-canvas-internal`)

*Single-model evaluation framing:* All primary benchmark evaluations below were executed on `step-canvas-internal` (`air-outer`, the sole API endpoint available in this workspace). The multi-provider matrix ([multi_model_mee.yaml](benchmarks/matrices/multi_model_mee.yaml) + [run_multi_model_matrix.py](tools/eval/run_multi_model_matrix.py)) is retained as an optional community replication template.

Evaluated with `distance_threshold_km = 1.0`, `deduplicate_predictions = True` (details in [mee_eval_v5/README.md](benchmarks/reports/mee_eval_v5/README.md), [THIRD_PASS_AUDIT_SUMMARY.md](benchmarks/THIRD_PASS_AUDIT_SUMMARY.md), and [benchmarks/README.md](benchmarks/README.md)):

### 1. Core Benchmark Suite (`mee_eval_v3` → `mee_eval_v5`, 20 files, `--max-calls 8`)

| Suite | Papers | GT | Pred | TP | FP | FN | Precision | Recall | F1 | MeanErr (km) | Grounding | Tokens |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `oa_expanded_v1` (before v1) | 12 | 38 | 8 | 7 | 1 | 31 | 0.875 | 0.184 | 0.304 | 0.0000 | 1.000 | 8,192 |
| `oa_expanded_v1` (v3, `4d0f210`) | 12 | 38 | 37 | 36 | 1 | 2 | 0.973 | 0.947 | 0.960 | 0.0000 | 1.000 | 11,483 |
| `oa_expanded_v1` (v4, `5bf5736`) | 12 | 38 | 37 | 35 | 2 | 3 | 0.946 | 0.921 | 0.933 | 0.0000 | 1.000 | 17,404 |
| **`oa_expanded_v1` (v5, `af827cb`)** | **12** | **38** | **35** | **33** | **2** | **5** | **0.943** | **0.868** | **0.904** | **0.0000** | **1.000** | **12,662** |
| **`clean_final_v1` (v5, EN+ES PDFs)** | **4** | **57** | **57** | **57** | **0** | **0** | **1.000** | **1.000** | **1.000** | **0.0000** | **1.000** | **17,684** |
| `holzapfelae` (external human GT, raw) | 1 | 12 | 10 | 9 | 1 | 3 | 0.900 | 0.750 | 0.818 | 0.0000 | 1.000 | 3,445 |
| `holzapfelae` (reviewed GT) | 1 | 12 | 10 | 10 | 0 | 2 | 1.000 | 0.833 | 0.909 | 0.0000 | 1.000 | 3,445 |
| **All 6 Negative Controls (3 XML + 3 PDF)** | **6** | **0** | **0** | **0** | **0** | **0** | **1.000** | **1.000** | **1.000** | — | — | **0** |
| **Overall (20 files, v3 / v4 / v5)** | **20** | **107** | **104 / 104 / 102** | **102 / 101 / 99** | **2 / 3 / 3** | **5 / 6 / 8** | **0.981 / 0.971 / 0.971** | **0.953 / 0.944 / 0.925** | **0.967 / 0.957 / 0.947** | **0.0000** | **1.000** | **31,578 / 37,866 / 33,791** |

*Note:* `mee_eval_v5` (frozen Phase 2c `af827cb`) preserved `clean_final_v1 = 1.000`, `plants = 1.000`, `vertebrates_marine = 1.000`, `holzapfelae` (raw `0.818` / rev `0.909`), and all 6 negative controls (`0/0/0/0`), with single-call LLM variance on `fungi_pmc13839318_2026` (basionym *Cordyceps blattae* chosen for 2 *Ophiocordyceps blattae* rows and 2 co-occurring *O. sporangifera* rows omitted). Token reduction vs historical `arete 0.2` (`74,214` on 3 EN PDFs): **`79.5%`** (`15,194`) on `v5` / **`80.2%`** (`14,728`) on `v4` / **`80.5%`** (`14,492`) on `v3`.

### 2. Cross-Journal Generalization (`oa_corpus_100`: 100 papers, 8 journals, 6 strata)

All four 20-paper splits below use **triple-AI audited ground truth** (`triple_ai_audited_no_human_signoff`, `human_signoff_completed: false`; apples-to-apples re-scored across `v1`–`v4`; see [THIRD_PASS_AUDIT_SUMMARY.md](benchmarks/THIRD_PASS_AUDIT_SUMMARY.md)):

- **Full 100-paper stress test progression** (`oa_corpus_100_step_v1` → `v2` → `v3` → `v4`):
  - `v1` (pre-fix, `--max-calls 8`): `96/100` completed (`4` `KeyError`), `500` linked / `115` excluded / `261` review (`29.79%`), `15` negs = `0/0/0/0`.
  - `v2` (Phase 1 `4d0f210`, `--max-calls 12`): `100/100` completed (`errors=0`), `630` linked (`569` unique) / `100` excluded / `146` review (`16.67%`), `212,184` tokens, `15` negs = `0/0/0/0`.
  - `v3` (Phase 2b `5bf5736`, `--max-calls 12`): `100/100` completed (`errors=0`), `669` linked (`605` unique) / `71` excluded / `137` review (`15.62%`), `231,467` tokens, `15` negs = `0/0/0/0`.
  - **`v4` (frozen Phase 2c `af827cb`, `--max-calls 12`)**: **`100/100` completed (`errors=0`)**, **`647` linked (`587` unique)** / `90` excluded / **`140` review (`15.96%`)**, `0` invalid WGS84, `237,888` tokens, `15` negs = **`0/0/0/0`** ([oa_corpus_100_step_v4/README.md](benchmarks/reports/oa_corpus_100_step_v4/README.md)).
- **`val_20` (formerly `gold_20`, 67 audited GT after rejecting 4 `pmc13202218` island centroids)**: `v1` **`0.759`** → `v2` **`0.933`** → `v3` **`0.964`** → **`v4` `0.964`** (`TP=67, FP=5, FN=0, P=0.931, R=1.000`, MeanErr `0.0007 km`).
- **`final_test_20` (93 audited GT after rejecting 1 contradictory `pmc13514841` Huludao/Qingdao copy-paste; [final_test_20_eval/README.md](benchmarks/reports/final_test_20_eval/README.md))**:
  - `v1` (`0.721`) → **`v2` (strictly blind frozen `4d0f210`): `0.700`** (`TP=56, FP=11, FN=37`) → `v3` (`5bf5736`): **`0.978`** (`TP=91, FP=2, FN=2`) → **`v4` (`af827cb`): `0.952`** (`TP=89, FP=5, FN=4, MeanErr=0.0 km`).
- **`final_blind_20` (138 audited GT; pre-registered at `53d7ca5`, frozen at `5bf5736`, diagnostic at `af827cb`, [final_blind_20_eval/README.md](benchmarks/reports/final_blind_20_eval/README.md))**:
  - `v1` (`0.719`) → `v2` (`0.734`) → **`v3` (strictly blind frozen `5bf5736`): `0.726`** (`TP=94, FP=27, FN=44, MeanErr=0.000 km, Grounding=1.000`; `04_vertebrates` `1.000`, `MycoKeys` `1.000`, `ZooKeys` `0.970`).
  - **`v4` (Phase 2c `af827cb`, diagnostic):** **`0.895`** (`TP=115, FP=4, FN=23, P=0.966, R=0.833, MeanErr=0.000 km, Grounding=1.000`; `pmc13514304` `0.136 → 0.909`, `pmc13413039` `0.571 → 1.000`, `pmc13717488` `0.857 → 1.000`, `02_fungi_lichens` `0.605 → 0.967`). Excluding the explicit architectural scope boundary `pmc13531027` (coordinate-less pollinator community matrix, `18` of `23` remaining FNs): **`F1=0.966`** (`TP=113, FP=3, FN=5`).
- **Strictly leak-free blind test #3: `final_blind_20_b` (183 audited GT; pre-registered at `1f06ed5`, engine strictly frozen at `af827cb`, [final_blind_20_b_eval/README.md](benchmarks/reports/final_blind_20_b_eval/README.md))**:
  - Dual blind AI subagent raw IAA: `A=184, B=180, TP=176`, **`F1=0.967`, `Jaccard=0.936`** (4 paper disagreements adjudicated strictly against raw XML; 3rd-pass XML audit rejected 1 historical 1993 holotype in `pmc13782979` → `183` verified rows, `120/120` excluded verified).
  - `v1` (`0.764`) → `v2` (`0.821`) → `v3` (`0.770`) → **`v4` (strictly frozen blind `af827cb`): `0.798`** (`TP=136, FP=22, FN=47, P=0.861, R=0.743, MeanErr=0.0 km, Grounding=1.0, rev=55, tok=65,834`). `04_vertebrates_pmc13650591` **`39/39 = 1.000`**, `pmc13782980` **`22/22 = 1.000`**, `pmc13812795` **`12/12 = 1.000`**, `pmc13839291` **`33/35 = 0.971`**, `3/3` negs **`0/0/0/0`**.
  - **Transparent blind failure taxonomy (no `src/` edits made after scoring):** (1) basionym/synonym names in taxonomic checklist `pmc13723010` (`13` FP / `25` FN), (2) host-vs-parasite attribution in `pmc13570258` (`0/5`, predicted host fish *Macrourus holotrachys*), (3) conservative review gating in `pmc13797744` (`0` FP / `5` `review(invalid_decision)`), (4) `1` Table 1 NER-guideline example FP in `pmc13109734`, and (5) `2` single-quote-for-seconds typos in `pmc13839291` (`28°48'31'N`) truncated to minutes by `parse_coordinate_pair`. **`12` papers** remain strictly untouched in `splits.json["remaining_pool"]`.

### 3. Model-Matched Ablation & Head-to-Head (`step-canvas-internal`, `model_matched_ablation_v1`)

All systems below ran on the **exact same LLM** (`step-canvas-internal` via `air-outer`), scored with `distance_threshold_km = 1.0`, points-only ([README.md](benchmarks/reports/model_matched_ablation_v1/README.md)):

- **`PointAgent` (full) vs `PointAgent` (`--no-read`) on 20 `mee_eval` files**: Both achieved **`F1=0.967`** (`TP=102, FP=2, FN=5, P=0.981, R=0.953, Review=0, Calls=19`); `full` used `31,578` tokens vs `--no-read` `30,248` tokens (`+1,330` tokens). On clean layouts with heading breadcrumbs + `Title:` injection, most initial snippets suffice; read tools provide bounded safety on sparse/complex layouts.
- **`PointAgent` vs `Standard Pipeline` (`occsift extract`) on 8 shared PDF/TXT files (incl. 3 negatives)**:
  - **`PointAgent` (flagship)**: `TP=66, FP=1, FN=3, P=0.985, R=0.957`, **`F1=0.971`**, **`20,095` tokens** (`67` total records; `0` tokens on 3 negatives).
  - `Standard Pipeline`: `TP=59, FP=15, FN=10, P=0.797, R=0.855`, `F1=0.825`, `420,725` tokens (`204` total records; `160,129` tokens on 3 negatives) — **`PointAgent` delivers `+0.146` F1 with `95.2%` fewer tokens (`93.4%` fewer on the 4 `clean_final_v1` PDFs: `16,872` vs `254,200`)**.
- **`PointAgent` vs `ARETE 0.2` (same model `step-canvas-internal`, `ARETE_REASONING_EFFORT=low`, `ARETE_MAX_TOKENS=16000`)**:
  - `megachilidae` (24 GT): `PointAgent` **`1.000` (`5,488` tok)** vs `ARETE 0.2` **`0.000` (`27,277` tok, `0` rows)**; `melandryidae`: `1.000` (`7,006`) vs `1.000` (`16,664`, `69` rows); `isopods`: `1.000` (`1,998`) vs `1.000` (`19,659`, `8` rows) — **`77.2%` fewer tokens** across the 3 EN PDFs (`14,492` vs `63,600`; `80.5%` fewer vs historical `qwen` `74,214`).
  - `es_scorpions`: `PointAgent` **`1.000` (`2,380` tok)** vs `ARETE 0.2` **FAILED** (`null_result`, non-English rejected).
  - `en_ensemble_ecosystem_2024` (neg control): `PointAgent` **`0` FP (`0` tok)** vs `ARETE 0.2` **`0` georef / `23` raw FP rows (`35,713` tok)**.
  - `holzapfelae` (raw / reviewed GT): `PointAgent` `0.818 / 0.909` (`3,223` tok), `Standard Pipeline` `0.833 / 0.917` (`6,396` tok), `ARETE 0.2` `0.917 / 1.000` (`3,685` tok, `22` raw rows). Under default `ARETE 0.2` budget (`max_tokens=8192`, `reasoning_effort=None`), `holzapfelae` crashed with `null_result` after exhausting all `8,192` completion tokens on `reasoning_tokens` (`completion_characters=0`, `total_tokens=11,314`).
- **MinerU Cloud vs PyMuPDF**: Two attempts on `en_isopods_brazil_caves_2024.pdf` failed downloading the parsed zip from `cdn-mineru.openxlab.org.cn` with `ConnectError: [SSL: UNEXPECTED_EOF_WHILE_READING]`.

### 4. Tabular Survey Benchmark, Live GBIF Backbone & Ecological Impact

- **Heterogeneous Chinese tabular benchmark (`tabular_benchmark_v1`, [eval_tabular_benchmark.py](tools/eval/eval_tabular_benchmark.py))**: 4 real `.xls`/`.xlsx` field survey tables (`examples/sample_raw/tables/`) → **`3,877/3,877` valid WGS84 records**, **`0` LLM tokens**, **`4.905 s`**, DwC CSV & GeoJSON roundtrip PASS.
- **Live GBIF Backbone & EOO fidelity (`ecological_impact_v1`, [analyze_ecological_impact.py](tools/eval/analyze_ecological_impact.py))**: `689` extracted occurrences (`587` from `oa_corpus_100_step_v4` + `102` from `mee_eval_v5`; `260` unique canonical names) → **`236/260` (`90.77%`)** resolved live (`Animalia: 132, Fungi: 71, Plantae: 33`; `0` API errors; `10` synonyms normalized). Mean EOO fidelity ratio (Pred / GT): `oa_expanded_v1` = **`1.0000`** (`4/4`), `clean_final_v1` = **`1.0000`** (`4/4`), `val_20` = **`1.0000`** (`8/8`), `final_test_20` = **`0.8597`** (`11/12`), `final_blind_20` = **`0.9069`** (`12/12`, down from `7.4010` after eliminating comparative FPs in `pmc13717488`), and `final_blind_20_b` = **`1.0000`** (`22/26`). HITL automation on `oa_corpus_100_step_v4`: **`84.04%`** auto-resolved (`647` linked + `90` excluded / `877` mentions; `140` routed to review; `587/587` valid WGS84; `15` negs = `0` mentions / `0` tokens).

### 5. HITL Review Queue, Sign-Off CLI & Multi-Model Ready-Pack

- **Streamlit `points.json` Review Queue** ([app.py](src/occsift/ui/app.py)): Tab 2 accepts uploaded `points.json` ledgers, provides editable approval controls (`st.data_editor`), and merges approved review points directly into export records.
- **Human Sign-Off Ingestion CLI** ([apply_human_signoff.py](tools/verify/apply_human_signoff.py)): dry-run / `--apply` ingestion supporting `--reviewer-type human` (`→ human_verified`) and `--reviewer-type ai_third_pass` (`→ triple_ai_audited_no_human_signoff`, keeping `human_signoff_completed: false`).
- **Multi-Model Matrix Template** ([multi_model_mee.yaml](benchmarks/matrices/multi_model_mee.yaml) + [run_multi_model_matrix.py](tools/eval/run_multi_model_matrix.py)): optional 6-provider community replication template (not executed here; only `step-canvas-internal` API is configured in this workspace).

*Scientific integrity note:* All **5 spot-check packets (92 papers, 519 kept GT rows)** carry honest status **`triple_ai_audited_no_human_signoff`** (`human_signoff_completed: false`; `human_signoff`/`human_comment` columns remain **0% populated** for future human domain expert sign-off). See [THIRD_PASS_AUDIT_SUMMARY.md](benchmarks/THIRD_PASS_AUDIT_SUMMARY.md) for all 6 raw-XML-verified rejections and preserved source anomalies. `oa_expanded_v1` (`38` rows), `gold_20`/`val_20` (`67` rows), `final_test_20` (`93` rows, blind at `4d0f210`), `final_blind_20` (`138` rows, blind at `5bf5736`), and `final_blind_20_b` (`183` rows, strictly blind frozen at `af827cb`).

## Key Modules

| Path | Role |
|---|---|
| [point_agent.py](src/occsift/point_agent.py) | **Flagship literature engine** (`occsift points`): coordinate-anchored, ancestor-heading breadcrumbs, bounded read-only tools (`previous`/`next`/`heading`/`material`/`search`), JSON self-repair, verbatim span verification |
| [ingest.py](src/occsift/ingest.py) | PDF (PyMuPDF / optional MinerU OCR), JATS XML, DOCX, Markdown/TXT parsing & heading hierarchy |
| [geo/coords.py](src/occsift/geo/coords.py) | Deterministic DMS / DDM / DD / Unicode-minus / Chinese coordinate parsing & scanning |
| [tabular.py](src/occsift/tabular.py) | Heterogeneous ecological survey Excel/CSV extraction |
| [llm/clients.py](src/occsift/llm/clients.py) · [config.py](src/occsift/config.py) | Unified multi-provider cloud & local LLM layer |
| [taxonomy.py](src/occsift/taxonomy.py) · [qc.py](src/occsift/qc.py) · [export.py](src/occsift/export.py) | GBIF backbone resolution, quality checks, Darwin Core CSV / JSON / GeoJSON export |
| [ui/app.py](src/occsift/ui/app.py) | Optional lightweight Streamlit HITL review workbench |
| [benchmarks/](benchmarks/README.md) | 120-paper organized benchmark suite (`oa_corpus_100` 100-paper CC-BY XML corpus, `oa_expanded_v1`, `clean_final_v1`, `human_external_v1`, `negative_papers_v1`) |

## Project Structure

```text
occsift/
├── src/occsift/                 # Core Python package (flagship PointAgent + tabular + LLM/Geo/QC/Export + optional UI)
├── tests/                        # 270 offline regression tests
├── tools/                        # Organized CLI scripts (see tools/README.md)
│   ├── corpus/                   # Corpus builders, hash validation & annotation packets
│   ├── verify/                   # Deterministic XML verifiers, 3rd-pass audit & human sign-off
│   ├── eval/                     # Evaluators, ablations, tabular, GBIF ecology & matrix runner
│   ├── baselines/                # ARETE 0.2 runners, comparators & run diagnostics
│   └── write_environment_lock.py # Reproducibility lock generator
├── examples/                     # Minimal EN/ZH sample papers (& local-only sample_raw/tables/)
├── references/                   # Local baseline references (gitignored)
└── benchmarks/
    ├── README.md                 # Master index (120 papers across 5 corpora)
    ├── THIRD_PASS_AUDIT_SUMMARY.md # 5-packet (92-paper) independent 3rd-pass XML audit report
    ├── matrices/                 # Optional multi-provider replication matrix template
    ├── reports/                  # Tracked compact benchmark reports (README.md & summary.json)
    ├── oa_corpus_100/            # 100 CC-BY 4.0 XMLs across 6 strata & 8 journals
    │   ├── documents/            # 01_plants .. 06_negative_controls (gitignored)
    │   ├── gold_20/              # val_20 (67 audited GT rows) + IAA + spot-check xlsx
    │   ├── final_test_20/        # 93 audited GT rows (blind at 4d0f210) + spot-check xlsx
    │   ├── final_blind_20/       # 138 audited GT rows (blind at 5bf5736) + spot-check xlsx
    │   ├── final_blind_20_b/     # 183 audited GT rows (strictly blind frozen af827cb) + xlsx
    │   ├── splits.json           # Pre-registered splits + 12 untouched papers in remaining_pool
    │   ├── manifest.csv          # SHA-256, DOI, PMCID, license, scanned_points, tables
    │   └── corpus_stats.json     # Stratification & diversity summary
    ├── oa_expanded_v1/           # 12 annotated CC-BY XMLs (38 audited GT rows + spot-check xlsx)
    ├── clean_final_v1/           # 4 EN/ES PDFs (57 GT rows)
    ├── human_external_v1/        # Local-only external human GT (holzapfelae; gitignored)
    ├── negative_papers_v1/       # 3 negative-control PDFs
    └── runs/                     # Local raw evaluation outputs (gitignored)
```

## Installation & License

```powershell
python -m pip install -e ".[dev]"      # core + tests
python -m pip install -e ".[dev,ui]"   # with optional Streamlit workbench
```

Use `.venv/` for the Python environment (`python -m venv .venv && .\.venv\Scripts\python.exe -m pip install -r requirements.lock && .\.venv\Scripts\python.exe -m pip install -e . --no-deps`). Optional `.tools/arete/` is only needed when running local R `arete 0.2` head-to-head baseline scripts. See [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md) and [LICENSE](LICENSE) (MIT).
