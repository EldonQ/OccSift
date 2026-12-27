# Inter-Annotator Agreement (IAA) & Adjudication Report — `oa_expanded_v1`

- **Date:** 2026-12-25
- **Annotation Status:** `dual_subagent_adjudicated_pending_human_signoff`
- **Human Sign-Off Completed:** `false` (packet ready at `human_spotcheck_packet.xlsx`)

> **MEE Scientific Integrity Caveat:** Annotator A and Annotator B are independent, blind, read-only AI subagents that were isolated from each other and from `src/`, `benchmarks/runs/`, and `output/`. High inter-annotator agreement (`F1 = 1.000`, `Jaccard = 1.000`) confirms protocol clarity and deterministic XML grounding, **but does not replace independent human-expert verification**, because two agents from the same model family can share systematic blind spots. Before citing this benchmark as human-verified in a published *Methods in Ecology and Evolution* manuscript, complete spot-check sign-off in `human_spotcheck_packet.xlsx`.

## Provenance

| Role | Identifier | Blind To |
|---|---|---|
| Annotator A (Plants & Fungi) | `d4470ddf-1281-4cfb-bca2-fdf13058a6d7` | `src/`, `benchmarks/runs/`, `output/`, Annotator B |
| Annotator A (Vertebrates/Marine & Negatives) | `c6432f68-0ecf-4497-a617-5f99142c1ced` | `src/`, `benchmarks/runs/`, `output/`, Annotator B |
| Annotator B (Plants & Fungi) | `74069444-d0ce-426d-8430-fb9056383f35` | `src/`, `benchmarks/runs/`, `output/`, Annotator A |
| Annotator B (Vertebrates/Marine & Negatives) | `c8bce6c0-cbb7-47d9-8981-b5c411b7cd3b` | `src/`, `benchmarks/runs/`, `output/`, Annotator A |
| Adjudicator | Direct raw JATS XML verification | All predictions |

## Overall & Per-Kingdom IAA (Exact Species + Coordinate Match)

Matching key: `(paper_id, norm_species, round(decimalLatitude, 4), round(decimalLongitude, 4))`.

| Group | Papers | Annotator A | Annotator B | Exact Match (TP) | A-only | B-only | Precision | Recall | F1 | Jaccard |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| plants | 3 | 13 | 13 | 13 | 0 | 0 | 1.000 | 1.000 | 1.000 | 1.000 |
| fungi | 3 | 17 | 17 | 17 | 0 | 0 | 1.000 | 1.000 | 1.000 | 1.000 |
| vertebrates_marine | 3 | 8 | 8 | 8 | 0 | 0 | 1.000 | 1.000 | 1.000 | 1.000 |
| negative_controls | 3 | 0 | 0 | 0 | 0 | 0 | 1.000 | 1.000 | 1.000 | 1.000 |
| **Overall** | **12** | **38** | **38** | **38** | **0** | **0** | **1.000** | **1.000** | **1.000** | **1.000** |

## Per-Paper Summary

| Group | paper_id | PMCID | DOI | A | B | GT Included | Excluded Logged | Manifest `scanned_points` | A/B F1 |
|---|---|---|---|---:|---:|---:|---:|---:|---:|
| plants | `plants_pmc13883044_2026` | PMC13883044 | 10.3897/phytokeys.282.218821 | 2 | 2 | 2 | 2 | 3 | 1.000 |
| plants | `plants_pmc13887140_2026` | PMC13887140 | 10.3897/phytokeys.282.209791 | 10 | 10 | 10 | 0 | 9 | 1.000 |
| plants | `plants_pmc13887143_2026` | PMC13887143 | 10.3897/phytokeys.282.217528 | 1 | 1 | 1 | 1 | 2 | 1.000 |
| fungi | `fungi_pmc13839287_2026` | PMC13839287 | 10.3897/mycokeys.144.208962 | 2 | 2 | 2 | 4 | 2 | 1.000 |
| fungi | `fungi_pmc13839318_2026` | PMC13839318 | 10.3897/mycokeys.144.214572 | 10 | 10 | 10 | 12 | 8 | 1.000 |
| fungi | `fungi_pmc13883042_2026` | PMC13883042 | 10.3897/mycokeys.144.213684 | 5 | 5 | 5 | 2 | 5 | 1.000 |
| vertebrates_marine | `vertebrates_marine_pmc13831273_2026` | PMC13831273 | 10.3897/zookeys.1298.210643 | 1 | 1 | 1 | 9 | 10 | 1.000 |
| vertebrates_marine | `vertebrates_marine_pmc13809980_2026` | PMC13809980 | 10.3897/zookeys.1298.209980 | 2 | 2 | 2 | 0 | 2 | 1.000 |
| vertebrates_marine | `vertebrates_marine_pmc13797743_2026` | PMC13797743 | 10.3897/zookeys.1298.199841 | 5 | 5 | 5 | 1 | 6 | 1.000 |
| negative_controls | `negative_controls_pmc13895715_2026` | PMC13895715 | 10.1371/journal.pone.0364718 | 0 | 0 | 0 | 0 | 0 | 1.000 |
| negative_controls | `negative_controls_pmc13862287_2026` | PMC13862287 | 10.1371/journal.pone.0364201 | 0 | 0 | 0 | 0 | 0 | 1.000 |
| negative_controls | `negative_controls_pmc13855002_2026` | PMC13855002 | 10.1371/journal.pone.0343267 | 0 | 0 | 0 | 0 | 0 | 1.000 |

## Minor Non-Substantive Differences

1. **`verbatimLocality` phrasing differences (7 records):** Exact taxon and coordinates matched on all 38 records. Minor phrasing differences involved whether contextual country (`Haiti, `), sampling-site label (`(Sampling site 1/2)`), or marine station number (`station 383/362/356/381`) appeared in `verbatimLocality` versus `notes`. Adjudication retained Annotator A's canonical strings because they preserve explicit country, site, and station context.

| paper_id | scientificName | verbatimCoordinates | Annotator A | Annotator B |
|---|---|---|---|---|
| `plants_pmc13887140_2026` | *Rhytidophyllum petionii* | `18.330682°N, 72.272227°W` | Haiti, Département du Sud, Massif de la Selle, Parc National la Visite, ravine ouest de Rivière Blanche | Département du Sud, Massif de la Selle, Parc National la Visite, ravine ouest de Rivière Blanche |
| `vertebrates_marine_pmc13809980_2026` | *Hua chui* | `28°36'36"N, 104°17'23"E` | Yiliang County, Zhaotong City, Yunnan Province, China (Sampling site 2) | Yiliang County, Zhaotong City, Yunnan Province, China |
| `vertebrates_marine_pmc13809980_2026` | *Hua jinshaensis* | `27°49'11"N, 104°28'30"E` | Shaonüping Village, Shuifu City, Yunnan Province, China (Sampling site 1) | Shaonüping Village, Shuifu City, Yunnan Province, China |
| `vertebrates_marine_pmc13797743_2026` | *Lestidium serengeti* | `07°24'S, 40°01'E` | off Tanzania at Dar es Salaam, station 383 | off Tanzania at Dar es Salaam |
| `vertebrates_marine_pmc13797743_2026` | *Lestidium serengeti* | `08°40'S, 40°07'E` | southeast of Okuza Island, Tanzania, station 362 | southeast of Okuza Island, Tanzania |
| `vertebrates_marine_pmc13797743_2026` | *Lestidium serengeti* | `10°21'S, 40°26'E` | off Mbanja, Tanzania, station 356 | off Mbanja, Tanzania |
| `vertebrates_marine_pmc13797743_2026` | *Lestidium serengeti* | `07°29'S, 39°58'E` | off Samangila, Tanzania, station 381 | off Samangila, Tanzania |

2. **`excluded_coordinates` logging differences (10 entries):**

| paper_id | verbatimCoordinates | Reason A | Reason B | Adjudicated | Note |
|---|---|---|---|---|---|
| `plants_pmc13883044_2026` | `15°49'23"N, 107°57'58"E` | `(not logged separately)` | `duplicate` | `duplicate` | Logged only by Annotator B (duplicate); Annotator A noted collapsed duplicates inside included notes. |
| `fungi_pmc13839287_2026` | `25°31'10"–25°31'11"N, 103°44'48"–103°44'49"E` | `duplicate` | `distribution_only` | `distribution_only` | Label difference (A=duplicate, B=distribution_only); adjudicated as distribution_only (study-site coordinate range spanning exact specimen points). |
| `fungi_pmc13839287_2026` | `25°31'10"N, 103°44'48"E` | `(not logged separately)` | `duplicate` | `duplicate` | Logged only by Annotator B (duplicate); Annotator A noted collapsed duplicates inside included notes. |
| `fungi_pmc13839318_2026` | `30°42'N, 120°20'E` | `host_association` | `(not logged separately)` | `host_association` | Logged only by Annotator A (host_association). |
| `fungi_pmc13839318_2026` | `30°42'N, 120°20'E` | `missing_species` | `host_association` | `host_association` | Label difference (A=missing_species, B=host_association); adjudicated as host_association (associated fungal host Ophiocordyceps sp., also lacking species epithet). |
| `fungi_pmc13839318_2026` | `22°31'N, 100°02'E` | `(not logged separately)` | `duplicate` | `duplicate` | Logged only by Annotator B (duplicate); Annotator A noted collapsed duplicates inside included notes. |
| `fungi_pmc13839318_2026` | `30°40'N, 120°21'E` | `(not logged separately)` | `duplicate` | `duplicate` | Logged only by Annotator B (duplicate); Annotator A noted collapsed duplicates inside included notes. |
| `fungi_pmc13839318_2026` | `30°42'N, 120°20'E` | `(not logged separately)` | `duplicate` | `duplicate` | Logged only by Annotator B (duplicate); Annotator A noted collapsed duplicates inside included notes. |
| `fungi_pmc13883042_2026` | `27°40'35"N, 117°28'18"E` | `(not logged separately)` | `duplicate` | `duplicate` | Logged only by Annotator B (duplicate); Annotator A noted collapsed duplicates inside included notes. |
| `fungi_pmc13883042_2026` | `27°41'9.6"N, 117°55'53.8"E` | `(not logged separately)` | `duplicate` | `duplicate` | Logged only by Annotator B (duplicate); Annotator A noted collapsed duplicates inside included notes. |

## Boundary-Case Adjudications (Verified Against Raw JATS XML)

| paper_id | Taxon | Coordinates | Decision | Rationale |
|---|---|---|---|---|
| `plants_pmc13883044_2026` | Wenchengia alternifolia | `18°43'27.45"N, 110°04'51.00"E` | **exclude (comparative_material)** | Verified in XML under 'Additional specimens examined': 2018 Hainan herbarium voucher ZXX 18078 (KUN1437648!) of non-focal congener examined solely for morphological comparison with the new Vietnamese species W. oblongifolia. |
| `plants_pmc13887143_2026` | Breynia tsiangii | `22°56'23.19"N, 106°30'30.71"E` | **exclude (comparative_material)** | Verified in XML under 'Additional specimens examined': 2013 Guangxi voucher H. Z. Lü et al. 451025130315065LY (GXMG0104876) of comparative congener B. tsiangii; Jinping holotype (1959) of B. austroyunnanensis lacks printed coordinates and is omitted. |
| `fungi_pmc13839318_2026` | Ophiocordyceps sporangifera | `30°41'N, 120°20'E; 30°42'N, 120°20'E` | **include (co-occurring focal fungal taxon)** | Verified in XML: O. sporangifera is explicitly treated as a focal new Blattodea-host fungal taxon in this study with newly collected, morphologically examined, and DNA-sequenced vouchers (GMB 3220, GMB 3216, and DNA-confirmed stroma alongside P. sporangifericola holotype GMB 3221). Cockroach hosts (Margattea paratransversa, Margattea sp., Ectobiidae) and unidentified Ophiocordyceps sp. remain excluded. |
| `vertebrates_marine_pmc13831273_2026` | Trimeresurus spp. | `00°51'N, 112°06'E; 01°03'N, 113°02'E (Distribution repeat); 7 Appendix 1 vouchers` | **exclude (distribution_only / duplicate / comparative_material)** | Verified in XML: Lake Sentarum N.P. (00°51'N, 112°06'E) is speculative biogeographic discussion ('might well inhabit'); 01°03'N, 113°02'E in Distribution repeats the holotype type locality; 7 Appendix 1 coordinates belong to historical museum vouchers (among 332 preserved specimens) examined for morphological comparison (T. albolabris fario, T. hageni x3, T. sabahi sabahi, T. sumatranus x2). |

## Files Produced

- `benchmarks/oa_expanded_v1/annotation/annotator_a.json` (immutable raw Annotator A)
- `benchmarks/oa_expanded_v1/annotation/annotator_b.json` (immutable raw Annotator B)
- `benchmarks/oa_expanded_v1/annotation/adjudication.json` (adjudicated records + SHA-256 lock)
- `benchmarks/oa_expanded_v1/annotation/human_spotcheck_packet.xlsx` (ready for human sign-off)
- `benchmarks/oa_expanded_v1/ground_truth/<paper_id>.csv` (12 DwC CSVs; 38 rows total; 3 negative controls header-only)
