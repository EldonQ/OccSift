# Blinded occurrence annotation guidelines

Annotate each row independently from the source PDF. Do not open the separate `annotation_key.csv` until both annotators have locked their sheets.

- `annotator_record_status`: `pass` if the row is supported as written; `correct` if a source-supported correction is needed; `uncertain` if the source is ambiguous; `reject` if the row is unsupported or duplicated.
- `annotator_relation_label`: `jointly_supported` only when the source jointly supports the taxon, locality, and coordinate for the same event; use `partially_supported`, `unsupported`, or `ambiguous` otherwise.
- `annotator_occurrence_role`: classify the evidence as `target_occurrence`, `comparative_material`, `distribution`, `background`, `host_association`, `associated_taxon`, `bibliography`, or `ambiguous`.
- `annotator_notes`: cite the PDF page and exact source wording for every correction, uncertainty, or rejection. Preserve source spelling and flag contradictions rather than silently resolving them.

After both sheets are locked, run `python tools/compute_annotation_agreement.py --workbook annotation_packet.xlsx`. Adjudication must be recorded separately and must not overwrite either annotator's original labels.
