# Independent 3rd-Pass XML Source Audit Summary (All 5 Packets, 92 Papers)

> **Scientific Integrity & Provenance Notice:** Every spot-check packet below has undergone **two independent blind AI annotations** (adjudicated strictly against raw JATS XML) plus a **third independent read-only AI source-audit pass** verifying `scientificName`, `verbatimCoordinates`, coordinate conversion (`< 0.005 km`), `verbatimLocality`, and exclusion justifications directly against the raw JATS XML (with **zero access** to `benchmarks/runs/` model predictions).
>
> **No human sign-off has been completed or falsified.** Across all 5 Excel packets, `human_signoff` and `human_comment` remain **0% populated (blank)**, and every `adjudication.json` records:
> - `annotation_status`: `"triple_ai_audited_no_human_signoff"`
> - `provenance.human_signoff_completed`: `false`
> - `provenance.third_pass_ai_audit_completed`: `true`
>
> Audit verdicts are stored in dedicated `ai_3rd_pass_audit` and `ai_3rd_pass_comment` columns. Future domain experts can still sign off directly in the blank `human_signoff` / `human_comment` columns and upgrade provenance via `tools/verify/apply_human_signoff.py --reviewer-type human --apply`.

## Summary Across All 5 Audited Packets

- **Total papers audited:** **92** (`12 + 20 + 20 + 20 + 20`)
- **Total included rows audited:** **525** (`519` accepted + **`6` rejected**)
- **Total excluded audit rows verified:** **229/229** accepted (`100%`)
- **Deterministic XML verifier pass rate:** **5/5 PASS** (`517/519` parsed within 5 m by `occsift.geo.coords.parse_coordinate_pair`; 2 misses are genuine single-quote-for-seconds typos in `pmc13839291` — see below)

| Packet | Papers | Audited Inc | Kept GT | Rejected | Audited Exc (Accept) | Reviewer-vs-AI IAA (`P / R / F1 / Jaccard`) | Human Cols | Verifier |
|---|---:|---:|---:|---:|---:|---|---|---|
| [`oa_expanded_v1`](oa_expanded_v1/annotation/third_pass_audit_report.md) | 12 | 38 | **38** | 0 | 31/31 | `1.0000 / 1.0000 / 1.0000 / 1.0000` | Blank (0%) | PASS (`38/38`) |
| [`gold_20` (`val_20`)](oa_corpus_100/gold_20/annotation/third_pass_audit_report.md) | 20 | 71 | **67** | **4** | 29/29 | `0.9437 / 1.0000 / 0.9710 / 0.9437` | Blank (0%) | PASS (`67/67`) |
| [`final_test_20`](oa_corpus_100/final_test_20/annotation/third_pass_audit_report.md) | 20 | 94 | **93** | **1** | 15/15 | `0.9894 / 1.0000 / 0.9947 / 0.9894` | Blank (0%) | PASS (`93/93`) |
| [`final_blind_20`](oa_corpus_100/final_blind_20/annotation/third_pass_audit_report.md) | 20 | 138 | **138** | 0 | 34/34 | `1.0000 / 1.0000 / 1.0000 / 1.0000` | Blank (0%) | PASS (`138/138`) |
| [`final_blind_20_b`](oa_corpus_100/final_blind_20_b/annotation/third_pass_audit_report.md) | 20 | 184 | **183** | **1** | 120/120 | `0.9946 / 1.0000 / 0.9973 / 0.9946` | Blank (0%) | PASS (`181/183`*) |
| **Total** | **92** | **525** | **519** | **6** | **229/229** | — | **Blank (0%)** | **5/5 PASS** |

*\*Both diagnostic misses are in `02_fungi_lichens_pmc13839291_2026` where the published XML prints single quotes `'` for arc-seconds.*

## All 6 Rejected Ground-Truth Rows (Confirmed Directly Against Raw JATS XML)

Every rejection proposed by the 3rd-pass auditors was independently cross-checked verbatim against the raw source XML before applying via `tools/verify/apply_human_signoff.py --reviewer-type ai_third_pass --apply`. No `edit` patches were required.

| Packet | `paper_id` | `scientificName` | Coordinates (`lat, lon`) | Verified Raw-XML Rationale |
|---|---|---|---|---|
| `gold_20` | `05_marine_ecological_surveys_pmc13202218_2026` | *Calonectris borealis* | `39.051389, -28.014167` | Island-level study-area centroid for **Graciosa** in `Study area description` (actual 421 nest occurrences live in the external GBIF dataset, not the XML). |
| `gold_20` | `05_marine_ecological_surveys_pmc13202218_2026` | *Calonectris borealis* | `38.727778, -27.213333` | Island-level study-area centroid for **Terceira** in `Study area description` (not a nest/colony point occurrence). |
| `gold_20` | `05_marine_ecological_surveys_pmc13202218_2026` | *Calonectris borealis* | `38.465833, -28.333333` | Island-level study-area centroid for **Pico** in `Study area description`; `38.4658°N` falls **south of the dataset bounding box** (`38.492–39.058°N`). |
| `gold_20` | `05_marine_ecological_surveys_pmc13202218_2026` | *Calonectris borealis* | `38.5825, -28.704722` | Island-level study-area centroid for **Faial** in `Study area description` (not a nest/colony point occurrence). |
| `final_test_20` | `02_fungi_lichens_pmc13514841_2026` | *Paraconiothyrium ellipsosporum* | `36.06, 120.34` | Contradictory author copy-paste under `Other examined isolates` (`WL06131`/`WL06137`): `ibid.` follows `Liaoning Province, Huludao city (120.79° E, 40.60° N)`, while printed `(120.34° E, 36.06° N)` is Qingdao, Shandong (~506 km away, matching other Qingdao isolates in the same paper). |
| `final_blind_20_b` | `01_plants_pmc13782979_2026` | *Poa akmanii* | `38.08, 30.45` | Historical **1993 holotype** (`Willdenowia 27: 196–197, 1997`, `Soreng et al. 4140`), not newly collected or sequenced in Appendix 1 (topotype `Soreng 8248` was used). |

## Source-Paper Anomalies Noted & Preserved Verbatim

- **`final_blind_20` — `03_invertebrates_pmc13815776_2026` (row 124, *Ummidia zilchi*):** `Material examined` (`BME101782`/`BME105235`) prints `17.0516; -88.565` (matching Toucan Ridge elsewhere in the same paper) alongside La Democracia / Tropical Education Center (`17.36; -88.537` elsewhere). Preserved verbatim from XML as printed.
- **`final_blind_20_b` — `04_vertebrates_pmc13723010_2026` (row 169, *Tricentrus cf. albomaculatus*):** Palawan Beach Sentosa prints `1.2477°N, 103.6241°E` (likely author digit typo for `~103.82°E`). Preserved verbatim from XML.
- **`final_blind_20_b` — `02_fungi_lichens_pmc13839291_2026` (rows 25 & 28):** Source XML prints single-quote `'` instead of `"` for arc-seconds (`28°48'31'N, 110°15'43'E` and `28°39'43'N, 110°4'26''E`). Ground-truth decimals match the intended printed seconds faithfully; `occsift.geo.coords.parse_coordinate_pair` currently truncates these 2 strings to arc-minutes (documented as a future parser hardening item; `src/` remained frozen at `af827cb`).
- **`final_blind_20_b` — `01_plants_pmc13782979_2026` (row 8):** Source XML omits trailing `E` on `38°55'22"N, 42°51'29.30"`; confirmed East hemisphere from adjacent *Poa bactriana subsp. drobovii* record (`42°51'54"E`).
- **`final_blind_20_b` — `03_invertebrates_pmc13778582_2026` (*Isyndus reticulatus*) & `04_vertebrates_pmc13570258_2026` (*Clavella adunca*):** `pmc13778582` pasted Baoshan, Yunnan coordinates (`24°21'19"N, 99°2'6"E`) into Zhangzhou, Fujian `Material examined` (excluded the bad pair and kept the printed Zhangzhou survey site `23°55'20"N, 117°25'6"E`). `pmc13570258` contains a publisher XML substitution artifact inserting *Neoclavella holotrachia*'s type locality inside the Introduction citation of *Clavella adunca* (`1762`), properly excluded.

## Reproducibility

- Tooling: [write_third_pass_audit.py](../tools/verify/write_third_pass_audit.py), [apply_human_signoff.py](../tools/verify/apply_human_signoff.py) (`--reviewer-type ai_third_pass`), and unit test `test_apply_third_pass_ai_audit_keeps_human_signoff_false` in [test_human_signoff.py](../tests/test_human_signoff.py).
- Remaining untouched pool: **`12` papers** in `benchmarks/oa_corpus_100/splits.json["remaining_pool"]`.
