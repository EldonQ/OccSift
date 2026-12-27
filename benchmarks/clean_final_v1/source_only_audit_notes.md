# Source-only audit notes — OccSift final_eval_v1

**Audit date:** 2026-12-15  
**Status:** draft reference annotation for subsequent independent verification; every row is marked `ai_assisted_source_audit`.

## Scope

Source-only draft ground truth. The record unit is a unique species–locality–coordinate occurrence in a target-study collection event with an explicitly printed latitude–longitude pair. Included are target-study material examined / material revisado / material tipo / type material records that print an explicit pair. Multiple specimens, vouchers, traps, and dates sharing the same species, locality, and coordinate pair are collapsed. Distinct printed pairs remain separate even at the same locality. Historical/comparative records, distribution-only statements, hosts/associated organisms, bibliographic entries, and records without an explicit pair are excluded. Coordinates were not inferred from maps, ranges, midpoints, or other records. Lots with an explicit "same collection data as for holotype/preceding" reference were accepted as coordinate reuse only when a printed pair was reachable; they collapse into the referenced record.

## Method and conventions

- Source PDFs were extracted page-by-page with PyMuPDF 1.26.7. Page numbers in the CSVs are 1-based physical PDF pages.
- The two supplied ZooKeys JATS XMLs were used only as cross-checks. Their species–coordinate sets matched the CSVs exactly: 24 unique pairs for Megachilidae and 21 for Melandryidae.
- The scorpion Table I is a raster image. A rendered-page check showed that it has no coordinate column (despite the data-availability wording), so its sequence rows were not used as coordinate records.
- No OccSift extraction engine, LLM extraction API, existing prediction, prior benchmark label, or model-run reference was read or used.
- DMS/DDM were converted to signed decimal degrees; south and west are negative. Conversions are written to 6 decimal places, with source forms retained in notes. The scorpion coordinates were already decimal and keep their printed 4 decimal places.
- `scientificName` removes subgenus and authority; new-species markers such as "sp. nov." are omitted. The infraspecific epithet in *Osmia clypearis acuta* is retained.
- Locality strings preserve source wording. Country/state context and cave names from the same paper were included where needed; e.g. the scorpion material lines print "León, Guanajuato", while the locality field adds "México".
- Each notes field records the printed coordinate form and conversion (or that no conversion was needed), plus voucher/date/collector details and any collapsed or excluded lots.
- Counts below are lot/line counts before collapsing, except `records`, which is the final number of CSV rows. Non-event checklist and distribution paragraphs, and the comparative sequence rows in scorpion Table I, were not counted as events; this is stated per paper.

## Counts

| paper_id | records (CSV rows) | source events | coordinate-bearing events | collapsed events | excluded: no coordinate | excluded: historical/comparative/distribution | excluded: ambiguous coordinate |
|---|---:|---:|---:|---:|---:|---:|---:|
| en_insects_megachilidae_nakhchivan_2025 | 24 | 29 | 24 | 0 | 5 | 0 | 0 |
| en_insects_melandryidae_leigong_2025 | 21 | 28 | 27 | 6 | 1 | 1 | 0 |
| en_isopods_brazil_caves_2024 | 6 | 12 | 10 | 4 | 2 | 0 | 0 |
| es_scorpions_centruroides_2025 | 6 | 11 | 9 | 3 | 2 | 0 | 0 |
| **Total** | **57** | **80** | **70** | **13** | **10** | **1** | **0** |

One additional comparative lot was screened outside the target-study events (Melandryidae, *Phloiotrya rugicollis*). The arithmetic reconciles: 70 coordinate-bearing events − 13 collapsed = 57 rows; 57 rows + 10 no-coordinate events = 67 target events, plus 13 collapsed events = 80 source events.

## Per-paper summaries

### en_insects_megachilidae_nakhchivan_2025

- **Source:** `documents/en/insects/en_insects_megachilidae_nakhchivan_2025.pdf`, 20 pages.
- **Records:** 24; **source events:** 29; **excluded no-coordinate:** 5; **historical/comparative:** 0; **ambiguous:** 0.
- **By species (rows):** *Chelostoma foveolatum* 1; *Heriades punctulifera* 2; *Hoplitis brachypogon* 1; *H. campanularis* 1; *H. mocsaryi* 1; *Osmia breviata* 1; *O. clypearis acuta* 2; *O. scheherazade* 1; *O. rhodoensis* 1; *Protosmia magnicapitis* 1; *Anthidium akanthurum* 2; *Pseudoanthidium astafurovae* 1; *P. rhombiferum* 2; *P. syriacum* 1; *Coelioxys argenteus* 1; *C. obtusus* 1; *C. quadridentatus* 1; *Megachile anatolica* 2; *M. genalis* 1.
- **Excluded no-coordinate lots:** *Metadioxys graeca* (1 lot) and four "ibid." lots: *Osmia rhodoensis* (1), *Anthidium akanthurum* (1), *Pseudoanthidium rhombiferum* (2).
- **Non-event exclusions:** Table 1 (species checklist with literature records), Distribution paragraphs, and other bibliographic material. Full specimen label data are in Suppl. material 1, which was not supplied and is outside this PDF audit.
- **Uncertainty:** Species names were normalized from source headings that include subgenera (e.g. *Chelostoma (Foveosmia) foveolatum*); the CSV keeps the binomial. No coordinate ambiguity was found.

### en_insects_melandryidae_leigong_2025

- **Source:** `documents/en/insects/en_insects_melandryidae_leigong_2025.pdf`, 17 pages.
- **Records:** 21; **source events:** 28; **excluded no-coordinate:** 1; **historical/comparative:** 1; **ambiguous:** 0.
- **By species (rows):** *Dircaeomorpha elegans* 2; *Phloiotrya similis* 3; *Melandrya bifasciata* 5; *Sallumia davidis* 9; *Mikadonius gracilis* 1; *Phloeotrinus elongatus* 1.
- **Excluded no-coordinate lot:** *Sallumia davidis* 1♀ LS19-0993, printed as "same data as for the holotype"; no holotype exists for this species and no pair is printed.
- **Historical/comparative exclusion:** *Phloiotrya rugicollis* "Note" from Russia (1♂, MSCI), outside the Mount Leigong target study.
- **Non-event exclusions:** the 38-species checklist, Distribution paragraphs, and the empty "Additional material examined." fragment at the end of the *Phloiotrya similis* treatment. No label data follow that fragment.
- **Uncertainty:** One printed locality omits "Leishan" ("China, Guizhou Province, County, Queniao Village"); it is preserved verbatim. "Flight Intercept Trap 150#2" is retained as printed. The placement/intent of the empty "Additional material examined." fragment is unclear, but there is no data to annotate.

### en_isopods_brazil_caves_2024

- **Source:** `documents/en/isopods/en_isopods_brazil_caves_2024.pdf`, 20 pages.
- **Records:** 6; **source events:** 12; **excluded no-coordinate:** 2; **historical/comparative:** 0; **ambiguous:** 0.
- **By species (rows):** *Benthanoides tarzan* 1; *Circoniscus mendesi* 1; *C. xikrin* 2; *Ctenorillo ferrarai* 2.
- **Excluded no-coordinate lots:** *Circoniscus mendesi* paratypes LES 0028770 ("same locality as for holotype"; 12 Feb. 2022) and LES 0028771 ("same collection data as for preceding", where the preceding lot itself did not print a pair).
- **Collapsed lots:** *C. mendesi* paratype lots LES 0028768 and LES 0028769 explicitly reuse the holotype data; *Ctenorillo ferrarai* lots LES 0028776 and LES 0028777 explicitly reuse the preceding collection data. These are treated as coordinate reuse and collapse into the referenced rows.
- **Non-event exclusions:** Distribution, taxonomic remarks, and references; no comparative material-examined lots.
- **Uncertainty:** LES 0028771 is a chained "same collection data" reference to a lot that lacked a printed pair; it was not used to create a point. This affects only the excluded-lot count, not the six rows. DMS source precision is 0.1 or 0.01 arcsecond.

### es_scorpions_centruroides_2025

- **Source:** `documents/es/arachnids/es_scorpions_centruroides_2025.pdf`, 60 pages.
- **Records:** 6; **source events:** 11; **excluded no-coordinate:** 2; **historical/comparative:** 0; **ambiguous:** 0.
- **By species (rows):** *Centruroides infamatus* 4; *C. rommeli* 2.
- **Excluded no-coordinate lots:** *C. rommeli* paratype lot CAFBUM-SB (1♂ + 1♀) and *C. rommeli* paratype 1♀ CNAN SC773 (Jalpa, Zacatecas, 1982).
- **Collapsed lots:** *C. infamatus* León lots CAFBUM (5♂, 7♀) and CNAN:SC772 (9♂, 1 juvenile, 6♀) share the same pair; *C. rommeli* holotype + CNAN-T01622 (5♀) share a pair, and CNAN-T01623 (3♂) + CNAN-T01624 (13♀) share another.
- **Table I:** rendered and inspected because it is raster. It lists locality but no coordinate column; its target-species sequence rows correspond to already represented localities and were not counted separately. Comparative species sequence rows were also not counted.
- **Uncertainty:** p.47 restates the *C. rommeli* type-locality pair 21.6601N, -102.9710W and gives 1,420 msnm, versus 1,427 msnm on p.32. The duplicate pair is not a new occurrence. The CAFBUM-SB lot is probably part of the same 5 km type series, but it prints no coordinates and was not used to infer a point. Country/state context ("México", "Guanajuato", "Zacatecas") was added from the paper's headings where it was not repeated in the material line.

## Validation performed

- All four CSVs parse with Python's `csv` module and have the exact required header.
- Row counts: 24 + 21 + 6 + 6 = 57.
- No duplicate species + locality + coordinate rows; no zero-coordinate values; latitude is within −90..90 and longitude within −180..180.
- All page numbers are within the manifest/PDF page counts (20, 17, 20, 60).
- Every `annotation_status` is `ai_assisted_source_audit`.
- For every row, the printed coordinate pair quoted in `notes` was found on the recorded PDF page (page mapping and conversion checked).
- The four PDF SHA-256 values still match the manifest.
- JATS cross-checks: 24 unique species–coordinate pairs (24 coordinate events) for Megachilidae and 21 unique pairs (27 coordinate events) for Melandryidae matched the CSV sets.
- A full-text regex scan for printed latitude–longitude pairs found 24 pair occurrences in Megachilidae, 27 in Melandryidae, 6 in Isopoda and 10 in Scorpion. All are accounted for; the scorpion ten include repeated pairs in the material lists and the p.47 type-locality restatement.
