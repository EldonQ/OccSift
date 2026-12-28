# Seed corpus · clean_final_v1

Four sources with 57 AI-assisted reference records. All four have been used.

## Prespecified occurrence scope

- Unit: unique species–locality–coordinate occurrence in a target-study collection event.
- Include records with an explicit printed coordinate pair.
- Collapse vouchers/specimens that share species, locality and coordinates; retain distinct printed coordinate pairs even when the locality name is the same.
- Exclude historical or published comparative records, distribution-only statements, host/associated organisms, bibliography entries and records that lack an explicit coordinate pair.
- Preserve source spelling and coordinate precision; convert DMS to signed decimal degrees; do not infer coordinates from maps or ranges.

## Sources

| paper_id | taxon | language | pages | DOI | license |
|---|---|---|---:|---|---|
| en_insects_megachilidae_nakhchivan_2025 | bees (Hymenoptera) | en | 20 | 10.3897/zookeys.1262.173271 | CC-BY-4.0 |
| en_insects_melandryidae_leigong_2025 | beetles (Coleoptera) | en | 17 | 10.3897/zookeys.1261.172411 | CC-BY-4.0 |
| en_isopods_brazil_caves_2024 | isopods (Isopoda) | en | 20 | 10.5852/ejt.2024.921.2421 | CC-BY-4.0 |
| es_scorpions_centruroides_2025 | scorpions (Arachnida) | es | 60 | 10.25085/resa.840409 | CC-BY-4.0 (journal level) |

The two ZooKeys articles are from the same journal. The Centruroides article's licence is documented at journal level (DOAJ) because the article XML has no explicit licence element.

## Labels and history

The 24 / 21 / 6 / 6 labels were audited from sources, checked by a second AI annotator and adjudicated by AI. No independent human annotation was performed. See [adjudication](annotation/ai_adjudication.md) and [audit notes](source_only_audit_notes.md).

The original manifest and freeze record the collection state in December 2026. The later [split](split.json) assigned Megachilidae to development and the other three papers to a pilot comparison. Section headings were inspected during rule development. Historical pilot baselines were superseded by [model_matched_ablation_v1](../reports/model_matched_ablation_v1/README.md) and [mee_eval_v5](../reports/mee_eval_v5/README.md).

- `documents/` contains the four PDFs. `source_data/` includes the two ZooKeys XML files and acquisition evidence.
- `ground_truth/` contains one CSV per source. `annotation/` contains review packets, guidelines, locks and decisions.
- `freeze.json` retains original input hashes and engine settings. Use [the corpus validator](../../tools/corpus/manage_benchmark_corpus.py) to verify the PDF and CSV hashes.
