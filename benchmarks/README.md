# Benchmark assets

Keep dataset identities and annotations separate from model runs. All paths below are relative to `benchmarks/`.

| Location | Contents |
| --- | --- |
| [datasets/oa_corpus_100](datasets/oa_corpus_100/) | 100 JATS papers, split definitions and 481 reference rows across four annotated splits |
| [datasets/oa_expanded](datasets/oa_expanded/) | 12 JATS papers and 38 reference rows |
| [datasets/multilingual_pdf](datasets/multilingual_pdf/) | Four English or Spanish PDFs and 57 reference rows |
| [datasets/negative_controls](datasets/negative_controls/) | Three PDFs with empty reference tables |
| `datasets/human_external/` | Local arete example, original labels and separately reviewed copy |
| [human_spotcheck](human_spotcheck/) | Archived 104-row workbook and sampling manifest |
| [results](results/) | Historical, machine-readable evaluation summaries |
| `runs/` | Ignored prediction directories and working reports |

The repository tracks manifests, annotations and audit metadata. Source files under `datasets/*/documents/` are local. PDF batches in [data/raw](../data/README.md) can overlap with these datasets. Count unique papers by identifiers before pooling them.

Use [the script guide](../scripts/README.md) for verification and scoring, and [evaluation notes](../docs/benchmarks.md) for the matching criteria, limitations and data sources.
