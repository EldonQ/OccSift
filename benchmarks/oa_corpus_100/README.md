# Stratified Open-Access Cross-Kingdom Corpus (`oa_corpus_100`)

100 held-out, deduplicated **CC-BY** full-text JATS XML papers downloaded from Europe PMC.
Every file is verified for XML-level CC-BY license, SHA-256 integrity, zero overlap with `clean_final_v1` / `oa_expanded_v1`,
and deterministic local coordinate scanning (`--scan-only`, 0 LLM tokens).

## Corpus Summary

- **Total papers:** 100 (85 occurrence-bearing + 15 negative controls)
- **Unique journals:** 8
- **Total scanned coordinate mentions:** 876
- **Total tables:** 319
- **Total XML size:** 17.51 MB
- **Overlap with existing benchmarks:** DOI=0, PMCID=0

| Stratum | Papers | Unique Journals | Scanned Points | Tables | Size (MB) |
|---|---:|---:|---:|---:|---:|
| `01_plants` | 20 | 2 | 168 | 43 | 2.80 |
| `02_fungi_lichens` | 20 | 2 | 200 | 38 | 4.56 |
| `03_invertebrates` | 20 | 2 | 191 | 27 | 2.31 |
| `04_vertebrates` | 15 | 2 | 232 | 65 | 3.04 |
| `05_marine_ecological_surveys` | 10 | 1 | 85 | 33 | 1.10 |
| `06_negative_controls` | 15 | 2 | 0 | 113 | 3.70 |

## Journals

| Journal | Papers |
|---|---:|
| Biodiversity Data Journal | 26 |
| ZooKeys | 24 |
| PhytoKeys | 12 |
| MycoKeys | 12 |
| Journal of Fungi | 8 |
| PLOS One | 8 |
| Scientific Reports | 7 |
| PeerJ | 3 |

## Verification

```powershell
& ".\.venv\Scripts\python.exe" tools\corpus\build_oa_corpus_100.py --verify
```

## Full Paper Index

| # | paper_id | stratum | journal | year | pts | tables | DOI |
|---:|---|---|---|---:|---:|---:|---|
| 1 | `01_plants_pmc13871199_2026` | `01_plants` | PhytoKeys | 2026 | 8 | 3 | 10.3897/phytokeys.282.219567 |
| 2 | `01_plants_pmc13849088_2026` | `01_plants` | PhytoKeys | 2026 | 4 | 0 | 10.3897/phytokeys.282.207865 |
| 3 | `01_plants_pmc13834927_2026` | `01_plants` | PhytoKeys | 2026 | 31 | 2 | 10.3897/phytokeys.282.206533 |
| 4 | `01_plants_pmc13782979_2026` | `01_plants` | PhytoKeys | 2026 | 13 | 3 | 10.3897/phytokeys.281.209638 |
| 5 | `01_plants_pmc13768834_2026` | `01_plants` | PhytoKeys | 2026 | 12 | 2 | 10.3897/phytokeys.281.200979 |
| 6 | `01_plants_pmc13768863_2026` | `01_plants` | PhytoKeys | 2026 | 12 | 0 | 10.3897/phytokeys.281.211856 |
| 7 | `01_plants_pmc13755815_2026` | `01_plants` | PhytoKeys | 2026 | 5 | 1 | 10.3897/phytokeys.281.211013 |
| 8 | `01_plants_pmc13743984_2026` | `01_plants` | PhytoKeys | 2026 | 4 | 2 | 10.3897/phytokeys.281.211660 |
| 9 | `01_plants_pmc13740955_2026` | `01_plants` | PhytoKeys | 2026 | 2 | 2 | 10.3897/phytokeys.281.215554 |
| 10 | `01_plants_pmc13717518_2026` | `01_plants` | PhytoKeys | 2026 | 2 | 1 | 10.3897/phytokeys.280.199638 |
| 11 | `01_plants_pmc13717514_2026` | `01_plants` | PhytoKeys | 2026 | 5 | 3 | 10.3897/phytokeys.280.208592 |
| 12 | `01_plants_pmc13717488_2026` | `01_plants` | PhytoKeys | 2026 | 17 | 2 | 10.3897/phytokeys.280.206680 |
| 13 | `01_plants_pmc13782977_2026` | `01_plants` | Biodiversity Data Journal | 2026 | 4 | 2 | 10.3897/BDJ.14.e212482 |
| 14 | `01_plants_pmc13774950_2026` | `01_plants` | Biodiversity Data Journal | 2026 | 4 | 2 | 10.3897/BDJ.14.e209360 |
| 15 | `01_plants_pmc13732283_2026` | `01_plants` | Biodiversity Data Journal | 2026 | 7 | 4 | 10.3897/BDJ.14.e210298 |
| 16 | `01_plants_pmc13717478_2026` | `01_plants` | Biodiversity Data Journal | 2026 | 5 | 6 | 10.3897/BDJ.14.e209979 |
| 17 | `01_plants_pmc13635779_2026` | `01_plants` | Biodiversity Data Journal | 2026 | 2 | 0 | 10.3897/BDJ.14.e206796 |
| 18 | `01_plants_pmc13613079_2026` | `01_plants` | Biodiversity Data Journal | 2026 | 13 | 6 | 10.3897/BDJ.14.e203118 |
| 19 | `01_plants_pmc13531027_2026` | `01_plants` | Biodiversity Data Journal | 2026 | 2 | 1 | 10.3897/BDJ.14.e201540 |
| 20 | `01_plants_pmc13434369_2026` | `01_plants` | Biodiversity Data Journal | 2026 | 16 | 1 | 10.3897/BDJ.14.e196955 |
| 21 | `02_fungi_lichens_pmc13839321_2026` | `02_fungi_lichens` | MycoKeys | 2026 | 6 | 1 | 10.3897/mycokeys.144.214481 |
| 22 | `02_fungi_lichens_pmc13839291_2026` | `02_fungi_lichens` | MycoKeys | 2026 | 34 | 2 | 10.3897/mycokeys.144.212216 |
| 23 | `02_fungi_lichens_pmc13834930_2026` | `02_fungi_lichens` | MycoKeys | 2026 | 8 | 0 | 10.3897/mycokeys.143.214573 |
| 24 | `02_fungi_lichens_pmc13815777_2026` | `02_fungi_lichens` | MycoKeys | 2026 | 4 | 1 | 10.3897/mycokeys.143.195397 |
| 25 | `02_fungi_lichens_pmc13809968_2026` | `02_fungi_lichens` | MycoKeys | 2026 | 6 | 0 | 10.3897/mycokeys.143.219573 |
| 26 | `02_fungi_lichens_pmc13809982_2026` | `02_fungi_lichens` | MycoKeys | 2026 | 3 | 4 | 10.3897/mycokeys.143.209528 |
| 27 | `02_fungi_lichens_pmc13797744_2026` | `02_fungi_lichens` | MycoKeys | 2026 | 6 | 0 | 10.3897/mycokeys.143.215990 |
| 28 | `02_fungi_lichens_pmc13793903_2026` | `02_fungi_lichens` | MycoKeys | 2026 | 3 | 1 | 10.3897/mycokeys.143.215712 |
| 29 | `02_fungi_lichens_pmc13793904_2026` | `02_fungi_lichens` | MycoKeys | 2026 | 7 | 1 | 10.3897/mycokeys.143.206853 |
| 30 | `02_fungi_lichens_pmc13782982_2026` | `02_fungi_lichens` | MycoKeys | 2026 | 7 | 2 | 10.3897/mycokeys.143.214254 |
| 31 | `02_fungi_lichens_pmc13782974_2026` | `02_fungi_lichens` | MycoKeys | 2026 | 8 | 3 | 10.3897/mycokeys.143.211081 |
| 32 | `02_fungi_lichens_pmc13774972_2026` | `02_fungi_lichens` | MycoKeys | 2026 | 3 | 2 | 10.3897/mycokeys.143.209846 |
| 33 | `02_fungi_lichens_pmc13804337_2026` | `02_fungi_lichens` | Journal of Fungi | 2026 | 8 | 0 | 10.3390/jof12110838 |
| 34 | `02_fungi_lichens_pmc13804203_2026` | `02_fungi_lichens` | Journal of Fungi | 2026 | 24 | 3 | 10.3390/jof12110828 |
| 35 | `02_fungi_lichens_pmc13706351_2026` | `02_fungi_lichens` | Journal of Fungi | 2026 | 20 | 2 | 10.3390/jof12100748 |
| 36 | `02_fungi_lichens_pmc13514841_2026` | `02_fungi_lichens` | Journal of Fungi | 2026 | 16 | 1 | 10.3390/jof12080623 |
| 37 | `02_fungi_lichens_pmc13515007_2026` | `02_fungi_lichens` | Journal of Fungi | 2026 | 5 | 1 | 10.3390/jof12080618 |
| 38 | `02_fungi_lichens_pmc13514304_2026` | `02_fungi_lichens` | Journal of Fungi | 2026 | 22 | 1 | 10.3390/jof12080548 |
| 39 | `02_fungi_lichens_pmc13413331_2026` | `02_fungi_lichens` | Journal of Fungi | 2026 | 2 | 5 | 10.3390/jof12070517 |
| 40 | `02_fungi_lichens_pmc13413039_2026` | `02_fungi_lichens` | Journal of Fungi | 2026 | 8 | 8 | 10.3390/jof12070485 |
| 41 | `03_invertebrates_pmc13875049_2026` | `03_invertebrates` | ZooKeys | 2026 | 3 | 0 | 10.3897/zookeys.1299.219838 |
| 42 | `03_invertebrates_pmc13839319_2026` | `03_invertebrates` | ZooKeys | 2026 | 2 | 0 | 10.3897/zookeys.1298.208184 |
| 43 | `03_invertebrates_pmc13821180_2026` | `03_invertebrates` | ZooKeys | 2026 | 16 | 1 | 10.3897/zookeys.1298.212825 |
| 44 | `03_invertebrates_pmc13815776_2026` | `03_invertebrates` | ZooKeys | 2026 | 25 | 1 | 10.3897/zookeys.1298.215093 |
| 45 | `03_invertebrates_pmc13812795_2026` | `03_invertebrates` | ZooKeys | 2026 | 12 | 1 | 10.3897/zookeys.1298.182349 |
| 46 | `03_invertebrates_pmc13782980_2026` | `03_invertebrates` | ZooKeys | 2026 | 34 | 0 | 10.3897/zookeys.1297.207871 |
| 47 | `03_invertebrates_pmc13778678_2026` | `03_invertebrates` | ZooKeys | 2026 | 17 | 0 | 10.3897/zookeys.1297.212746 |
| 48 | `03_invertebrates_pmc13778582_2026` | `03_invertebrates` | ZooKeys | 2026 | 12 | 1 | 10.3897/zookeys.1291.195791 |
| 49 | `03_invertebrates_pmc13774968_2026` | `03_invertebrates` | ZooKeys | 2026 | 2 | 0 | 10.3897/zookeys.1297.205883 |
| 50 | `03_invertebrates_pmc13774952_2026` | `03_invertebrates` | ZooKeys | 2026 | 5 | 0 | 10.3897/zookeys.1297.204489 |
| 51 | `03_invertebrates_pmc13768862_2026` | `03_invertebrates` | ZooKeys | 2026 | 7 | 2 | 10.3897/zookeys.1296.201582 |
| 52 | `03_invertebrates_pmc13740958_2026` | `03_invertebrates` | ZooKeys | 2026 | 4 | 1 | 10.3897/zookeys.1296.213690 |
| 53 | `03_invertebrates_pmc13491012_2026` | `03_invertebrates` | Biodiversity Data Journal | 2026 | 2 | 0 | 10.3897/BDJ.14.e199742 |
| 54 | `03_invertebrates_pmc13421426_2026` | `03_invertebrates` | Biodiversity Data Journal | 2026 | 3 | 2 | 10.3897/BDJ.14.e191607 |
| 55 | `03_invertebrates_pmc13421427_2026` | `03_invertebrates` | Biodiversity Data Journal | 2026 | 11 | 2 | 10.3897/BDJ.14.e202544 |
| 56 | `03_invertebrates_pmc13324411_2026` | `03_invertebrates` | Biodiversity Data Journal | 2026 | 3 | 3 | 10.3897/BDJ.14.e189764 |
| 57 | `03_invertebrates_pmc13324419_2026` | `03_invertebrates` | Biodiversity Data Journal | 2026 | 3 | 5 | 10.3897/BDJ.14.e191347 |
| 58 | `03_invertebrates_pmc13153808_2026` | `03_invertebrates` | Biodiversity Data Journal | 2026 | 4 | 2 | 10.3897/BDJ.14.e189256 |
| 59 | `03_invertebrates_pmc13135201_2026` | `03_invertebrates` | Biodiversity Data Journal | 2026 | 17 | 4 | 10.3897/BDJ.14.e189085 |
| 60 | `03_invertebrates_pmc13109734_2026` | `03_invertebrates` | Biodiversity Data Journal | 2026 | 9 | 2 | 10.3897/BDJ.14.e177365 |
| 61 | `04_vertebrates_pmc13863001_2026` | `04_vertebrates` | ZooKeys | 2026 | 69 | 4 | 10.3897/zookeys.1299.200673 |
| 62 | `04_vertebrates_pmc13839316_2026` | `04_vertebrates` | ZooKeys | 2026 | 8 | 4 | 10.3897/zookeys.1298.213028 |
| 63 | `04_vertebrates_pmc13755813_2026` | `04_vertebrates` | ZooKeys | 2026 | 3 | 6 | 10.3897/zookeys.1296.211503 |
| 64 | `04_vertebrates_pmc13755816_2026` | `04_vertebrates` | ZooKeys | 2026 | 4 | 3 | 10.3897/zookeys.1296.198381 |
| 65 | `04_vertebrates_pmc13749064_2026` | `04_vertebrates` | ZooKeys | 2026 | 6 | 4 | 10.3897/zookeys.1296.206144 |
| 66 | `04_vertebrates_pmc13723010_2026` | `04_vertebrates` | ZooKeys | 2026 | 35 | 2 | 10.3897/zookeys.1295.204613 |
| 67 | `04_vertebrates_pmc13717490_2026` | `04_vertebrates` | ZooKeys | 2026 | 2 | 3 | 10.3897/zookeys.1295.206395 |
| 68 | `04_vertebrates_pmc13662635_2026` | `04_vertebrates` | ZooKeys | 2026 | 3 | 3 | 10.3897/zookeys.1294.201081 |
| 69 | `04_vertebrates_pmc13650591_2026` | `04_vertebrates` | ZooKeys | 2026 | 40 | 14 | 10.3897/zookeys.1293.202134 |
| 70 | `04_vertebrates_pmc13601919_2026` | `04_vertebrates` | ZooKeys | 2026 | 14 | 3 | 10.3897/zookeys.1292.200337 |
| 71 | `04_vertebrates_pmc13589301_2026` | `04_vertebrates` | ZooKeys | 2026 | 2 | 1 | 10.3897/zookeys.1291.200571 |
| 72 | `04_vertebrates_pmc13570258_2026` | `04_vertebrates` | ZooKeys | 2026 | 6 | 5 | 10.3897/zookeys.1291.195637 |
| 73 | `04_vertebrates_pmc13526328_2026` | `04_vertebrates` | PeerJ | 2026 | 16 | 1 | 10.7717/peerj.21618 |
| 74 | `04_vertebrates_pmc13283368_2026` | `04_vertebrates` | PeerJ | 2026 | 18 | 1 | 10.7717/peerj.21333 |
| 75 | `04_vertebrates_pmc13239490_2026` | `04_vertebrates` | PeerJ | 2026 | 6 | 11 | 10.7717/peerj.21332 |
| 76 | `05_marine_ecological_surveys_pmc13782978_2026` | `05_marine_ecological_surveys` | Biodiversity Data Journal | 2026 | 4 | 2 | 10.3897/BDJ.14.e216982 |
| 77 | `05_marine_ecological_surveys_pmc13749067_2026` | `05_marine_ecological_surveys` | Biodiversity Data Journal | 2026 | 2 | 0 | 10.3897/BDJ.14.e205769 |
| 78 | `05_marine_ecological_surveys_pmc13482321_2026` | `05_marine_ecological_surveys` | Biodiversity Data Journal | 2026 | 4 | 2 | 10.3897/BDJ.14.e197476 |
| 79 | `05_marine_ecological_surveys_pmc13397064_2026` | `05_marine_ecological_surveys` | Biodiversity Data Journal | 2026 | 10 | 2 | 10.3897/BDJ.14.e199166 |
| 80 | `05_marine_ecological_surveys_pmc13397057_2026` | `05_marine_ecological_surveys` | Biodiversity Data Journal | 2026 | 20 | 5 | 10.3897/BDJ.14.e190669 |
| 81 | `05_marine_ecological_surveys_pmc13379711_2026` | `05_marine_ecological_surveys` | Biodiversity Data Journal | 2026 | 34 | 5 | 10.3897/BDJ.14.e191556 |
| 82 | `05_marine_ecological_surveys_pmc13370154_2026` | `05_marine_ecological_surveys` | Biodiversity Data Journal | 2026 | 3 | 2 | 10.3897/BDJ.14.e199461 |
| 83 | `05_marine_ecological_surveys_pmc13332389_2026` | `05_marine_ecological_surveys` | Biodiversity Data Journal | 2026 | 2 | 4 | 10.3897/BDJ.14.e194216 |
| 84 | `05_marine_ecological_surveys_pmc13294930_2026` | `05_marine_ecological_surveys` | Biodiversity Data Journal | 2026 | 2 | 4 | 10.3897/BDJ.14.e186927 |
| 85 | `05_marine_ecological_surveys_pmc13202218_2026` | `05_marine_ecological_surveys` | Biodiversity Data Journal | 2026 | 4 | 7 | 10.3897/BDJ.14.e191989 |
| 86 | `06_negative_controls_pmc13893143_2026` | `06_negative_controls` | PLOS One | 2026 | 0 | 2 | 10.1371/journal.pone.0364631 |
| 87 | `06_negative_controls_pmc13885639_2026` | `06_negative_controls` | PLOS One | 2026 | 0 | 2 | 10.1371/journal.pone.0364369 |
| 88 | `06_negative_controls_pmc13885559_2026` | `06_negative_controls` | PLOS One | 2026 | 0 | 3 | 10.1371/journal.pone.0364003 |
| 89 | `06_negative_controls_pmc13880822_2026` | `06_negative_controls` | PLOS One | 2026 | 0 | 7 | 10.1371/journal.pone.0361140 |
| 90 | `06_negative_controls_pmc13877117_2026` | `06_negative_controls` | PLOS One | 2026 | 0 | 19 | 10.1371/journal.pone.0364405 |
| 91 | `06_negative_controls_pmc13872945_2026` | `06_negative_controls` | PLOS One | 2026 | 0 | 5 | 10.1371/journal.pone.0363603 |
| 92 | `06_negative_controls_pmc13851063_2026` | `06_negative_controls` | PLOS One | 2026 | 0 | 14 | 10.1371/journal.pone.0362515 |
| 93 | `06_negative_controls_pmc13847360_2026` | `06_negative_controls` | PLOS One | 2026 | 0 | 3 | 10.1371/journal.pone.0361963 |
| 94 | `06_negative_controls_pmc13578431_2026` | `06_negative_controls` | Scientific Reports | 2026 | 0 | 6 | 10.1038/s41598-026-69489-0 |
| 95 | `06_negative_controls_pmc13578247_2026` | `06_negative_controls` | Scientific Reports | 2026 | 0 | 1 | 10.1038/s41598-026-69315-7 |
| 96 | `06_negative_controls_pmc13578280_2026` | `06_negative_controls` | Scientific Reports | 2026 | 0 | 3 | 10.1038/s41598-026-69723-9 |
| 97 | `06_negative_controls_pmc13578241_2026` | `06_negative_controls` | Scientific Reports | 2026 | 0 | 17 | 10.1038/s41598-026-63529-5 |
| 98 | `06_negative_controls_pmc13578756_2026` | `06_negative_controls` | Scientific Reports | 2026 | 0 | 18 | 10.1038/s41598-026-61336-6 |
| 99 | `06_negative_controls_pmc13572422_2026` | `06_negative_controls` | Scientific Reports | 2026 | 0 | 5 | 10.1038/s41598-026-55882-2 |
| 100 | `06_negative_controls_pmc13569836_2026` | `06_negative_controls` | Scientific Reports | 2026 | 0 | 8 | 10.1038/s41598-026-67912-0 |
