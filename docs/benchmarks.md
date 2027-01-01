# Interpreting the benchmarks

[Datasets and labels](../benchmarks/README.md) · [Verification and scoring commands](../scripts/README.md)

## What counts as a match

The saved point benchmarks deduplicate predictions per paper and use a 1 km tolerance for a matching species. The general `occsift evaluate` command defaults to 50 km. For comparison with the point benchmarks, pass `--threshold-km 1 --deduplicate-predictions`. Keep locality-only predictions separate. Micro F1 pools counts across papers, so a single checklist can strongly influence the result.

## Results that can be replayed

The following values describe **saved runs**. Rescoring the same files tests the evaluation code. A fresh extraction may produce different predictions.

| Run | Reference | TP | FP | FN | Micro F1 |
| --- | ---: | ---: | ---: | ---: | ---: |
| [20 PDFs, OccSift with MinerU](../benchmarks/results/arete_20_eval.json) | 149 | 125 | 1 | 24 | 0.909 |
| [Same PDFs, arete 0.2](../benchmarks/results/arete_20_eval.json) | 149 | 86 | 4 | 63 | 0.720 |
| [XML, blind_b_20, v4](../benchmarks/results/split_blind_b_20.json) | 183 | 136 | 22 | 47 | 0.798 |

The PDF comparison includes 16 positive papers and four negative controls. One arete run returned no result and contributes zero predictions. The workflows use different PDF processing. The archived OccSift metadata lacks the model identifier, so model equivalence cannot be verified. Saved token counts exclude OCR costs.

The [20-document core suite](../benchmarks/results/core_20_eval.json) and [read ablation](../benchmarks/results/model_matched_ablation.json) use different inputs or runs. Compare methods within the same experiment.

## Checks worth investigating

- **Attribution.** In `blind_b_20`, 35 of 47 missed labels had a linked coordinate within 1 km. This diagnostic includes wrong species, incomplete lists and name variants. Inspect the source before assigning a cause. In `pmc13570258`, predictions name the host fish while the reference lists two parasite taxa.
- **Coordinate precision.** Two strings in `pmc13839291` use single primes for both minutes and seconds. The parser now preserves both components, with regressions in `tests/test_coords.py`. Archived model outputs are unchanged.
- **External labels.** The original `holzapfelae` labels and the separately reviewed copy disagree on one taxon. The saved run scores 0.818 and 0.909 F1 respectively. Raw precision of 0.90 misses the original G5 requirement of 1.00. Both versions are retained.
- **Chinese PDFs.** The [saved batch](../benchmarks/results/zh_corpus_100_eval.json) completed 104 of 105 papers. Review and completion counts do not establish extraction accuracy without independent labels.

## Provenance

The five XML annotation packets cover 92 papers. Their 519 included rows have status `triple_ai_audited_no_human_signoff`. The [104-row spot check](../benchmarks/human_spotcheck/sampling_manifest.json) includes 20 targeted cases and 84 stratified samples. Its [agreement report](../benchmarks/results/human_spotcheck_iaa.json) applies only to the sampled rows. Keep the original annotation status until reviewers sign off on the full packets.

## Third-party attribution

The [MIT license](../LICENSE) covers OccSift code. Source papers and supplementary data retain their respective licenses. Consult each dataset's manifest before redistributing materials. [arete 0.2](https://cran.r-project.org/web/packages/arete/index.html) is a GPL-3 R package invoked separately for baseline runs.
