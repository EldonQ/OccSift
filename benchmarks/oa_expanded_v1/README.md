# Expanded Open-Access Cross-Kingdom Corpus (`oa_expanded_v1`)

Downloaded from Europe PMC full-text JATS XML (`OPEN_ACCESS:y`, verified CC-BY license inside XML).
All entries are scanned locally (`--scan-only`, 0 LLM tokens) to record baseline table and explicit coordinate counts.
Ground truth (38 included rows, 31 excluded rows verified) carries status `triple_ai_audited_no_human_signoff` (`human_signoff_completed: false`; see [THIRD_PASS_AUDIT_SUMMARY.md](../THIRD_PASS_AUDIT_SUMMARY.md)).

| paper_id | group | journal | year | pts | tables | DOI |
| :--- | :--- | :--- | :---: | :---: | :---: | :--- |
| plants_pmc13883044_2026 | plants |  | 2026 | 3 | 1 | 10.3897/phytokeys.282.218821 |
| plants_pmc13887140_2026 | plants |  | 2026 | 9 | 0 | 10.3897/phytokeys.282.209791 |
| plants_pmc13887143_2026 | plants |  | 2026 | 2 | 3 | 10.3897/phytokeys.282.217528 |
| fungi_pmc13839287_2026 | fungi |  | 2026 | 2 | 1 | 10.3897/mycokeys.144.208962 |
| fungi_pmc13839318_2026 | fungi |  | 2026 | 8 | 2 | 10.3897/mycokeys.144.214572 |
| fungi_pmc13883042_2026 | fungi |  | 2026 | 5 | 1 | 10.3897/mycokeys.144.213684 |
| vertebrates_marine_pmc13831273_2026 | vertebrates_marine | Zookeys | 2026 | 10 | 2 | 10.3897/zookeys.1298.210643 |
| vertebrates_marine_pmc13809980_2026 | vertebrates_marine | Zookeys | 2026 | 2 | 2 | 10.3897/zookeys.1298.209980 |
| vertebrates_marine_pmc13797743_2026 | vertebrates_marine | Zookeys | 2026 | 6 | 4 | 10.3897/zookeys.1298.199841 |
| negative_controls_pmc13895715_2026 | negative_controls | PLoS One | 2026 | 0 | 9 | 10.1371/journal.pone.0364718 |
| negative_controls_pmc13862287_2026 | negative_controls | PLoS One | 2026 | 0 | 4 | 10.1371/journal.pone.0364201 |
| negative_controls_pmc13855002_2026 | negative_controls | PLoS One | 2026 | 0 | 6 | 10.1371/journal.pone.0343267 |
