from __future__ import annotations

from pathlib import Path

import pymupdf

from occsift.parsers.document import parse_document
from occsift.pipeline.evidence_graph import EvidenceGraphBuilder
from occsift.schemas import RawExtractedRecord
from occsift.pipeline.table_extract import _HOLOTYPE_COORDINATE_RE, _species_heading, extract_checklist_pdf, extract_gbif_csv, extract_holotype_localities_pdf, extract_material_examined_pdf, extract_pdf_occurrence_tables, extract_presence_absence_pdf, merge_holotype_localities


def _pdf(path: Path) -> None:
    with pymupdf.open() as doc:
        page = doc.new_page(width=612, height=792)
        page.insert_text((50, 100), "No.")
        page.insert_text((100, 100), "Scientific")
        page.insert_text((160, 100), "Name")
        page.insert_text((240, 100), "Upstream")
        page.insert_text((340, 100), "Midstream")
        page.insert_text((440, 100), "Daying")
        page.insert_text((50, 150), "1")
        page.insert_text((100, 150), "Danio interrupta")
        page.insert_text((250, 150), "+")
        page.insert_text((350, 150), "+")
        page.insert_text((50, 180), "2")
        page.insert_text((100, 180), "Schizothorax grahami")
        page.insert_text((250, 180), "+")
        page.insert_text((450, 180), "+")
        doc.save(path)


def test_pdf_occurrence_table_emits_row_and_cell_provenance(tmp_path: Path) -> None:
    pdf = tmp_path / "occurrence_table.pdf"
    with pymupdf.open() as doc:
        page = doc.new_page(width=612, height=792)
        xs = [72, 220, 420]
        ys = [72, 100, 128, 156]
        for y in ys:
            page.draw_line((xs[0], y), (xs[-1], y))
        for x in xs:
            page.draw_line((x, ys[0]), (x, ys[-1]))
        rows = [
            ["Species", "Locality", "Latitude"],
            ["Ginkgo biloba", "Site A", "30.0"],
            ["Pinus massoniana", "Site B", "31.0"],
        ]
        for row_index, values in enumerate(rows):
            for column_index, value in enumerate(values):
                page.insert_text((xs[column_index] + 4, ys[row_index] + 18), value, fontsize=9)
        doc.save(pdf)

    builder = EvidenceGraphBuilder("doc")
    records = extract_pdf_occurrence_tables(pdf, graph_builder=builder)
    assert len(records) == 2
    graph = builder.build()
    assert any(node.node_id == records[0].record_id and node.node_type == "record" for node in graph.nodes)
    assert any(edge.edge_type == "anchored_to" for edge in graph.edges)
    assert records[0].table_id is not None
    assert records[0].row_id is not None
    assert records[0].field_cell_ids["scientific_name"].endswith("_r2_c1")
    assert records[0].field_cell_ids["verbatim_locality"].endswith("_r2_c2")

    parsed = parse_document(pdf)
    table_block = next(block for block in parsed.blocks if block.block_type == "table")
    assert table_block.table_id == records[0].table_id
    assert len(table_block.rows) == 3
    assert table_block.rows[1].cells[0].text == "Ginkgo biloba"


def test_pdf_presence_table_extracts_marked_cells_only(tmp_path: Path) -> None:
    pdf = tmp_path / "table.pdf"
    _pdf(pdf)
    records = extract_presence_absence_pdf(pdf)
    pairs = {(record.scientific_name, record.verbatim_locality) for record in records}
    assert pairs == {
        ("Danio interrupta", "Upstream"),
        ("Danio interrupta", "Midstream"),
        ("Schizothorax grahami", "Upstream"),
        ("Schizothorax grahami", "Daying"),
    }


def test_non_table_pdf_returns_no_deterministic_records(tmp_path: Path) -> None:
    pdf = tmp_path / "text.pdf"
    with pymupdf.open() as doc:
        page = doc.new_page()
        page.insert_text((72, 72), "Ginkgo biloba was recorded at Mount Tianmu.")
        doc.save(pdf)
    assert extract_presence_absence_pdf(pdf) == []


def test_gbif_csv_deduplicates_and_cleans_names(tmp_path: Path) -> None:
    path = tmp_path / "occurrences.csv"
    path.write_text(
        "occurrenceID,scientificName,locality,decimalLatitude,decimalLongitude,eventDate\n"
        "1,Ginkgo biloba L.,Mount Tianmu,30.3,119.4,2020-01-01\n"
        "2,Ginkgo biloba L.,Mount Tianmu,30.3,119.4,2020-01-01\n"
        "3,Panthera pardus,Gutianshan,29.2,118.1,2021-01-01\n",
        encoding="utf-8-sig",
    )
    records = extract_gbif_csv(path)
    assert len(records) == 2
    assert records[0].scientific_name == "Ginkgo biloba"
    assert records[0].decimal_latitude == 30.3


def test_dense_chinese_checklist_uses_study_area(tmp_path: Path) -> None:
    pdf = tmp_path / "checklist.pdf"
    with pymupdf.open() as doc:
        page = doc.new_page()
        page.insert_text((72, 72), "雾灵山自然保护区真菌名录", fontname="china-s")
        names = [
            "Echinoderma asperum", "Leucoagaricus rubrotinctus", "Coprinus comatus",
            "Lepiota alba", "Lepiota cristata", "Lepiota magnispora", "Agaricus subrufescens",
            "Agaricus sylvicola", "Agaricus sylvaticus", "Agaricus gemellatus",
        ]
        for index, name in enumerate(names):
            page.insert_text((72, 120 + index * 20), f"真菌{name}", fontname="china-s")
        doc.save(pdf)
    records = extract_checklist_pdf(pdf)
    assert len(records) == 10
    assert {record.verbatim_locality for record in records} == {"雾灵山自然保护区"}


def test_pdf_material_examined_crosses_page_and_skips_figure_caption(tmp_path: Path) -> None:
    pdf = tmp_path / "material.pdf"
    with pymupdf.open() as doc:
        first = doc.new_page()
        first_lines = [
            "Trichocladium cavernicola X.F. Liu, sp. nov.",
            "Index Fungorum: IF905025",
            "Fig. 23",
            "Material examined. CHINA - Yunnan Province, Sample Cave, 25.388333°N,",
            "Figure 23. Caption first line",
        ]
        for index, line in enumerate(first_lines):
            first.insert_text((72, 72 + index * 20), line)
        second = doc.new_page()
        second_lines = [
            "Figure 23. Caption second line",
            "102.537778°E, elev. 100 m, 7 May 2021.",
            "Notes. This is a note.",
        ]
        for index, line in enumerate(second_lines):
            second.insert_text((72, 72 + index * 20), line)
        doc.save(pdf)

    records = extract_material_examined_pdf(pdf)
    assert len(records) == 1
    record = records[0]
    assert record.scientific_name == "Trichocladium cavernicola"
    assert record.verbatim_locality == "Yunnan Province, Sample Cave"
    assert record.decimal_latitude == 25.388333
    assert record.decimal_longitude == 102.537778
    assert record.page_start == 1
    assert record.page_end == 2


def test_pdf_type_locality_without_degree_symbols(tmp_path: Path) -> None:
    pdf = tmp_path / "type_locality.pdf"
    with pymupdf.open() as doc:
        page = doc.new_page()
        lines = [
            "Megamelus delticus Remes Lenicov & Mariani, sp. nov.",
            "Figs 1-3",
            "Type locality. Argentina, Buenos Aires: Otamendi, 34.1818S, 58.8706W.",
        ]
        for index, line in enumerate(lines):
            page.insert_text((72, 72 + index * 20), line)
        doc.save(pdf)

    records = extract_material_examined_pdf(pdf)
    assert len(records) == 1
    assert records[0].scientific_name == "Megamelus delticus"
    assert records[0].verbatim_locality == "Argentina, Buenos Aires: Otamendi"
    assert records[0].decimal_latitude == -34.1818
    assert records[0].decimal_longitude == -58.8706


def test_pdf_material_parser_defers_when_coordinate_coverage_is_partial(tmp_path: Path) -> None:
    pdf = tmp_path / "partial.pdf"
    with pymupdf.open() as doc:
        page = doc.new_page()
        lines = [
            "Megamelus delticus Remes Lenicov & Mariani, sp. nov.",
            "Figs 1-3",
            "Type locality. Argentina, Buenos Aires: Otamendi, 34.1818S, 58.8706W.",
            "Other locality 30.0N, 120.0E.",
            "Another locality 31.0N, 121.0E.",
            "Third locality 32.0N, 122.0E.",
        ]
        for index, line in enumerate(lines):
            page.insert_text((72, 72 + index * 20), line)
        doc.save(pdf)

    assert extract_material_examined_pdf(pdf) == []


def test_pdf_material_parser_defers_when_one_coordinate_is_missed(tmp_path: Path) -> None:
    pdf = tmp_path / "one_missing.pdf"
    with pymupdf.open() as doc:
        page = doc.new_page()
        lines = [
            "Megamelus delticus Remes Lenicov & Mariani, sp. nov.",
            "Figs 1-3",
            "Type locality. Argentina, Buenos Aires: Otamendi, 34.1818S, 58.8706W.",
            "Other locality 30.0N, 120.0E.",
        ]
        for index, line in enumerate(lines):
            page.insert_text((72, 72 + index * 20), line)
        doc.save(pdf)

    assert extract_material_examined_pdf(pdf) == []


def test_pdf_type_section_with_subgenus_and_dms(tmp_path: Path) -> None:
    pdf = tmp_path / "subgenus.pdf"
    with pymupdf.open() as doc:
        page = doc.new_page()
        lines = [
            "Hypselotriton (Cynotriton) qianshan (Fei, Ye & Jiang, 2012), stat. nov.",
            "Type. Holotype [not seen], adult male from Qianshan City",
            "(30°37'N, 116°34'E; altitude 600 m), Anhui Province, China.",
            "Material examined. China - Anhui. 2 females; Jinzhai.",
        ]
        for index, line in enumerate(lines):
            page.insert_text((72, 72 + index * 20), line)
        doc.save(pdf)

    records = extract_material_examined_pdf(pdf)
    assert len(records) == 1
    assert records[0].scientific_name == "Hypselotriton qianshan"
    assert records[0].verbatim_locality == "Qianshan City"
    assert records[0].decimal_latitude == 30.616667
    assert records[0].decimal_longitude == 116.566667


def test_pdf_holotype_parser_handles_decimal_degrees_and_ignores_paratypes(tmp_path: Path) -> None:
    pdf = tmp_path / "holotype_dd.pdf"
    with pymupdf.open() as doc:
        page = doc.new_page()
        lines = [
            "Laena costata sp. nov.",
            "Type material. Holotype: China * male;",
            "Sichuan Province, Wangcang County,",
            "Micangshan Nature Reserve, Jinchangba;",
            "32.4985°N, 106.6234°E, elev. 1880 m;",
            "Paratypes: China – Sichuan Province * female;",
            "Wangcang County, Micangshan Nature Reserve, Shiziba;",
            "32.6554°N, 106.5581°E, elev. 1750 m;",
        ]
        for index, line in enumerate(lines):
            page.insert_text((72, 72 + index * 20), line, fontname="china-s")
        doc.save(pdf)

    records = extract_holotype_localities_pdf(pdf)
    assert len(records) == 1
    assert records[0].scientific_name == "Laena costata"
    assert records[0].verbatim_locality == "Sichuan Province, Wangcang County, Micangshan Nature Reserve, Jinchangba, China"
    assert records[0].decimal_latitude == 32.4985
    assert records[0].decimal_longitude == 106.6234
    assert records[0].page_start == 1


def test_pdf_holotype_parser_handles_chinese_longitude_first_dms(tmp_path: Path) -> None:
    pdf = tmp_path / "holotype_zh.pdf"
    with pymupdf.open() as doc:
        page = doc.new_page()
        lines = [
            "墨脱纹胸鮡Glyptothorax medogensis Chen & He sp.",
            "nov. (图 1)",
            "正模(Holotype) IHB15035193, 222.0 mm SL,",
            "采自西藏自治区墨脱县背崩乡亚让村雅鲁藏布江干流",
            "(95°16′59″ E, 29°17′58″ N); 海拔: 705 m;",
            "副模(Paratypes) 1尾(IHB2010152),",
            "采自西藏自治区墨脱县西让村泸公河口",
            "(94°59′0.83″ E, 29°10′22.59″ N), 海拔605 m;",
        ]
        for index, line in enumerate(lines):
            page.insert_text((72, 72 + index * 20), line, fontname="china-s")
        doc.save(pdf)

    records = extract_holotype_localities_pdf(pdf)
    assert len(records) == 1
    assert records[0].scientific_name == "Glyptothorax medogensis"
    assert records[0].verbatim_locality == "西藏自治区墨脱县背崩乡亚让村雅鲁藏布江干流"
    assert records[0].decimal_latitude == 29.299444
    assert records[0].decimal_longitude == 95.283056
    assert records[0].page_start == 1


def test_pdf_holotype_parser_handles_same_line_paratype(tmp_path: Path) -> None:
    pdf = tmp_path / "holotype_same_line.pdf"
    with pymupdf.open() as doc:
        page = doc.new_page()
        lines = [
            "Serangium xinpingensis Huang & Wang, sp. nov.",
            "Type materials. Holotype: 1 male, China, Yunnan: Musha Township, Yuxi,",
            "23.8507°N, 101.7782°E, ca 475 m elev. Paratypes (15): same data as holotype.",
        ]
        for index, line in enumerate(lines):
            page.insert_text((72, 72 + index * 20), line)
        doc.save(pdf)

    records = extract_holotype_localities_pdf(pdf)
    assert len(records) == 1
    assert records[0].scientific_name == "Serangium xinpingensis"
    assert records[0].verbatim_locality == "China, Yunnan: Musha Township, Yuxi"
    assert records[0].decimal_latitude == 23.8507
    assert records[0].decimal_longitude == 101.7782


def test_pdf_holotype_parser_uses_locality_after_coordinate(tmp_path: Path) -> None:
    pdf = tmp_path / "holotype_suffix.pdf"
    with pymupdf.open() as doc:
        page = doc.new_page()
        lines = [
            "Phyllophichthus diandrus sp. nov.",
            "Type material. Holotype: NMMB-P28224, 270 mm TL, ca 22°26'N, 120°24'E,",
            "Dong-gang, Pingtung, southwestern Taiwan, northern South China Sea,",
            "mid-water trawl, 6 Jan. 2017, collected by H.-C. Ho.",
        ]
        for index, line in enumerate(lines):
            page.insert_text((72, 72 + index * 20), line)
        doc.save(pdf)

    records = extract_holotype_localities_pdf(pdf)
    assert len(records) == 1
    assert records[0].scientific_name == "Phyllophichthus diandrus"
    assert records[0].verbatim_locality == "Dong-gang, Pingtung, southwestern Taiwan, northern South China Sea"
    assert records[0].decimal_latitude == 22.433333
    assert records[0].decimal_longitude == 120.4


def test_pdf_holotype_parser_normalizes_nbsp_and_prebullet_admin_locality(tmp_path: Path) -> None:
    pdf = tmp_path / "holotype_nbsp.pdf"
    with pymupdf.open() as doc:
        page = doc.new_page()
        lines = [
            "Circoniscus mendesi Lopez-Orozco, Campos-Filho & Bichuette sp.\u00a0nov.",
            "Holotype",
            "Brazil - Para, Paraupebas * male; CAV-N1-0174;",
            "6°01'27.20\" S, 50°17'54.73\" W; 649 m a.s.l.;",
        ]
        for index, line in enumerate(lines):
            page.insert_text((72, 72 + index * 20), line)
        doc.save(pdf)

    records = extract_holotype_localities_pdf(pdf)
    assert len(records) == 1
    assert records[0].scientific_name == "Circoniscus mendesi"
    assert records[0].verbatim_locality == "Para, Paraupebas, Brazil"
    assert records[0].decimal_latitude == -6.024222
    assert records[0].decimal_longitude == -50.298536


def test_pdf_holotype_parser_handles_bare_decimal_degree_pair(tmp_path: Path) -> None:
    pdf = tmp_path / "holotype_bare_dd.pdf"
    with pymupdf.open() as doc:
        page = doc.new_page()
        lines = [
            "Lomechusoides umbrosus sp. nov.",
            "Material examined. Holotype: Sweden * 1 male; Hammarskog, Uppland;",
            "59.774586, 17.578827; 20.IX.2023; leg. H. Kjaerby; NHMD.",
            "Paratypes: Belarus; 55.5168, 28.6318.",
        ]
        for index, line in enumerate(lines):
            page.insert_text((72, 72 + index * 20), line)
        doc.save(pdf)

    records = extract_holotype_localities_pdf(pdf)
    assert len(records) == 1
    assert records[0].scientific_name == "Lomechusoides umbrosus"
    assert records[0].verbatim_locality == "Hammarskog, Uppland, Sweden"
    assert records[0].decimal_latitude == 59.774586
    assert records[0].decimal_longitude == 17.578827


def test_pdf_holotype_parser_extracts_from_locality_without_specimen_metadata(tmp_path: Path) -> None:
    pdf = tmp_path / "holotype_from.pdf"
    with pymupdf.open() as doc:
        page = doc.new_page()
        lines = [
            "Pristimantis vrazi sp. nov.",
            "Type material. Holotype. MUSM 41581, GenBank PQ330255; adult female;",
            "from buffer zone of the Pui Pui Protected Forest",
            "(11°05'44.2\"S, 75°13'39.8\"W), 1550 m a.s.l., Peru.",
        ]
        for index, line in enumerate(lines):
            page.insert_text((72, 72 + index * 20), line)
        doc.save(pdf)

    records = extract_holotype_localities_pdf(pdf)
    assert len(records) == 1
    assert records[0].verbatim_locality == "buffer zone of the Pui Pui Protected Forest"
    assert records[0].decimal_latitude == -11.095611
    assert records[0].decimal_longitude == -75.227722


def test_merge_holotype_localities_only_enriches_contained_locality() -> None:
    generic = RawExtractedRecord(
        scientific_name="Gracixalus huaping",
        verbatim_locality="Huaping National Natural Reserve",
        decimal_latitude=25.612222,
        decimal_longitude=109.938611,
    )
    holotype = RawExtractedRecord(
        scientific_name="Gracixalus huaping",
        verbatim_locality="Huaping National Natural Reserve, Longsheng, Guangxi, China",
        decimal_latitude=25.612222,
        decimal_longitude=109.938611,
    )
    unrelated = RawExtractedRecord(
        scientific_name="Other species",
        verbatim_locality="Unrelated",
        decimal_latitude=1.0,
        decimal_longitude=2.0,
    )
    merged = merge_holotype_localities([generic, unrelated], [holotype])
    assert merged[0].verbatim_locality == holotype.verbatim_locality
    assert merged[1].verbatim_locality == "Unrelated"


def test_pdf_material_parser_uses_matched_coordinate_not_other_number_pairs(tmp_path: Path) -> None:
    pdf = tmp_path / "material_number_pairs.pdf"
    with pymupdf.open() as doc:
        page = doc.new_page()
        lines = [
            "Gracixalus huaping sp. nov.",
            "Material examined. Holotype: 1.0, 2.0;",
            "Huaping National Natural Reserve, 25.612222°N, 109.938611°E.",
        ]
        for index, line in enumerate(lines):
            page.insert_text((72, 72 + index * 20), line)
        doc.save(pdf)

    records = extract_material_examined_pdf(pdf)
    assert len(records) == 1
    assert records[0].decimal_latitude == 25.612222
    assert records[0].decimal_longitude == 109.938611


def test_pdf_holotype_parser_extracts_no_coordinate_label_locality(tmp_path: Path) -> None:
    pdf = tmp_path / "holotype_label_no_coords.pdf"
    with pymupdf.open() as doc:
        page = doc.new_page()
        lines = [
            "Cicinnus albarenicolus sp. nov.",
            "Type material. Holotype.",
            "United States of America - Florida:",
            "Lake Co.: male,",
            "\"Cicinnus melsheimeri [sic] FL, Lake Co.,",
            "Rt 455, nr Alexander Springs,",
            "Ocala National Forest,",
            "64F, 25w light trap. 6-IV-2023.\"",
            "Paratypes: same locality.",
        ]
        for index, line in enumerate(lines):
            page.insert_text((72, 72 + index * 20), line, fontname="china-s")
        doc.save(pdf)

    records = extract_holotype_localities_pdf(pdf)
    assert len(records) == 1
    assert records[0].scientific_name == "Cicinnus albarenicolus"
    assert records[0].decimal_latitude is None
    assert records[0].decimal_longitude is None
    assert "Rt 455" in records[0].verbatim_locality
    assert "Ocala National Forest" in records[0].verbatim_locality


def test_pdf_holotype_parser_rejects_institution_only_no_coordinate_text(tmp_path: Path) -> None:
    pdf = tmp_path / "holotype_institution_no_coords.pdf"
    with pymupdf.open() as doc:
        page = doc.new_page()
        lines = [
            "Trochus nanhai sp. nov.",
            "Holotype: LINE-SCSLH-20240601005, deposited in the Laboratory of",
            "Intertidal Ecophysiology, Ocean University of China (OUC), Qingdao, China.",
            "Description. Shell.",
        ]
        for index, line in enumerate(lines):
            page.insert_text((72, 72 + index * 20), line)
        doc.save(pdf)

    assert extract_holotype_localities_pdf(pdf) == []


def test_species_heading_accepts_fossil_dagger_prefix() -> None:
    assert _species_heading(["†Palaeopsole spinosa sp.\u00a0nov."], 0) == "Palaeopsole spinosa"


def test_species_heading_rejects_prose_before_wrapped_novelty_line() -> None:
    assert _species_heading(["Ginkgo biloba occurs in China.", "sp. nov. is discussed below."], 0) is None


def test_species_heading_rejects_locality_line_with_year() -> None:
    assert _species_heading(["Macieira da Maia; 41.3408° N, 8.6926° W; 3 Jul. 2022; LPS432b"], 0) is None


def test_pdf_holotype_parser_extracts_amber_locality_without_coordinates(tmp_path: Path) -> None:
    pdf = tmp_path / "holotype_amber_no_coords.pdf"
    with pymupdf.open() as doc:
        page = doc.new_page()
        lines = [
            "†Palaeopsole spinosa sp. nov.",
            "Holotype",
            "LITHUANIA * male;",
            "Lithuanian amber, Eocene,",
            "Bartonian to Priabonian,",
            "ca 34-38 Ma; beach collected;",
            "CZT-PLE-BA6, ICJUST.",
            "Description",
            "Male. Body slender.",
        ]
        for index, line in enumerate(lines):
            page.insert_text((72, 72 + index * 20), line, fontname="china-s")
        doc.save(pdf)

    records = extract_holotype_localities_pdf(pdf)
    assert len(records) == 1
    assert records[0].scientific_name == "Palaeopsole spinosa"
    assert records[0].decimal_latitude is None
    assert records[0].decimal_longitude is None
    assert records[0].verbatim_locality == "Lithuanian amber, Eocene, Bartonian to Priabonian, ca 34-38 Ma, beach collected, Lithuania"
    assert records[0].page_end == 1


def test_pdf_holotype_parser_accepts_country_plus_specific_place_without_coordinates(tmp_path: Path) -> None:
    pdf = tmp_path / "holotype_place_no_coords.pdf"
    with pymupdf.open() as doc:
        page = doc.new_page()
        lines = [
            "†Balticoniscus walterludwigi gen. et sp. nov.",
            "Holotype",
            "POLAND * female; Jantar; 1960s; W. Ludwig leg.;",
            "GPIT, GPIT-PV-108383.",
            "Description",
            "HABITUS. Body.",
        ]
        for index, line in enumerate(lines):
            page.insert_text((72, 72 + index * 20), line, fontname="china-s")
        doc.save(pdf)

    records = extract_holotype_localities_pdf(pdf)
    assert len(records) == 1
    assert records[0].scientific_name == "Balticoniscus walterludwigi"
    assert records[0].decimal_latitude is None
    assert records[0].decimal_longitude is None
    assert records[0].verbatim_locality == "Jantar, Poland"


def test_pdf_holotype_parser_filters_age_and_voucher_from_locality(tmp_path: Path) -> None:
    pdf = tmp_path / "holotype_age_voucher.pdf"
    with pymupdf.open() as doc:
        page = doc.new_page()
        lines = [
            "†Thaumastoptera burmanica sp. nov.",
            "Holotype",
            "MYANMAR * male;",
            "Kachin State, Myitkyina District,",
            "Hukawng Valley; mid-Cretaceous, late Albian to early Cenomanian;",
            "AQNU, AQNU-DIP-2026005.",
            "Description",
            "Measurements.",
        ]
        for index, line in enumerate(lines):
            page.insert_text((72, 72 + index * 20), line, fontname="china-s")
        doc.save(pdf)

    records = extract_holotype_localities_pdf(pdf)
    assert len(records) == 1
    assert records[0].scientific_name == "Thaumastoptera burmanica"
    assert records[0].verbatim_locality == "Kachin State, Myitkyina District, Hukawng Valley, Myanmar"


def test_pdf_material_parser_enumerates_bullet_events(tmp_path: Path) -> None:
    pdf = tmp_path / "material_events.pdf"
    with pymupdf.open() as doc:
        page = doc.new_page(width=1200, height=800)
        lines = [
            "Trichoniscoides lusitanus Vandel, 1946: 165, figs 2-6.",
            "Material examined",
            "PORTUGAL - Leiria * 1 female; A-da-Gorda; 39.3482° N, 9.1587° W; 13 Apr. 2022; LPS262",
            "* 1 female; Alvaiazere; 39.8264° N, 8.4135° W; 15 Mar. 2022; LPS172.",
        ]
        for index, line in enumerate(lines):
            page.insert_text((72, 72 + index * 20), line, fontname="china-s")
        doc.save(pdf)

    records = extract_material_examined_pdf(pdf)
    assert len(records) == 2
    assert {record.verbatim_locality for record in records} == {"A-da-Gorda", "Alvaiazere"}
    assert {(round(record.decimal_latitude, 4), round(record.decimal_longitude, 4)) for record in records} == {(39.3482, -9.1587), (39.8264, -8.4135)}


def test_pdf_material_parser_resumes_after_figure_caption(tmp_path: Path) -> None:
    pdf = tmp_path / "material_caption_resume.pdf"
    with pymupdf.open() as doc:
        page = doc.new_page(width=1200, height=800)
        lines = [
            "Trichoniscoides lusitanus Vandel, 1946: 165, figs 2-6.",
            "Material examined",
            "PORTUGAL - Leiria * 1 female; A-da-Gorda; 39.3482° N, 9.1587° W; LPS262",
            "Figure 5. Distribution map caption.",
            "Another caption line without event data.",
            "* 1 female; Alvaiazere; 39.8264° N, 8.4135° W; LPS172.",
        ]
        for index, line in enumerate(lines):
            page.insert_text((72, 72 + index * 20), line)
        doc.save(pdf)

    records = extract_material_examined_pdf(pdf)
    assert len(records) == 2
    assert {record.verbatim_locality for record in records} == {"A-da-Gorda", "Alvaiazere"}


def test_pdf_material_parser_keeps_vouchered_coordinate_less_locality(tmp_path: Path) -> None:
    pdf = tmp_path / "material_no_coordinates.pdf"
    with pymupdf.open() as doc:
        page = doc.new_page(width=1200, height=800)
        lines = [
            "Trichoniscoides broteroi Vandel, 1946.",
            "Material examined",
            "PORTUGAL - Aveiro · 1 male; Gruta Maior da Fujaca, Pampilhosa do Botao; 26 Feb. 1987; A. Serra leg.; CRBA-86807.",
        ]
        for index, line in enumerate(lines):
            page.insert_text((72, 72 + index * 20), line, fontname="china-s")
        doc.save(pdf)

    records = extract_material_examined_pdf(pdf)
    assert len(records) == 1
    assert records[0].verbatim_locality == "Gruta Maior da Fujaca, Pampilhosa do Botao"
    assert records[0].decimal_latitude is None and records[0].decimal_longitude is None


def test_pdf_material_parser_ignores_coordinate_only_figure_caption(tmp_path: Path) -> None:
    pdf = tmp_path / "material_caption_coordinate.pdf"
    with pymupdf.open() as doc:
        page = doc.new_page(width=1200, height=800)
        lines = [
            "Alpha alpha Smith, 2020.",
            "Material examined",
            "* 1 female; Site A; 30.0°N, 120.0°E; CRBA-1.",
            "Figure 5. Caption coordinate 31.0°N, 121.0°E; CRBA-1.",
        ]
        for index, line in enumerate(lines):
            page.insert_text((72, 72 + index * 20), line)
        doc.save(pdf)

    records = extract_material_examined_pdf(pdf)
    assert len(records) == 1
    assert records[0].decimal_latitude == 30.0 and records[0].decimal_longitude == 120.0


def test_pdf_material_parser_rejects_collector_only_locality(tmp_path: Path) -> None:
    pdf = tmp_path / "material_collector_only.pdf"
    with pymupdf.open() as doc:
        page = doc.new_page(width=1200, height=800)
        lines = [
            "Alpha alpha Smith, 2020.",
            "Material examined. 1 male; A. Serra leg.; CRBA-86807.",
        ]
        for index, line in enumerate(lines):
            page.insert_text((72, 72 + index * 20), line)
        doc.save(pdf)

    assert extract_material_examined_pdf(pdf) == []


def test_pipeline_keeps_unique_coordinate_less_holotype_for_known_species(tmp_path: Path) -> None:
    pdf = tmp_path / "material_and_coordinate_less_holotype.pdf"
    with pymupdf.open() as doc:
        page = doc.new_page(width=1200, height=800)
        lines = [
            "Alpha alpha Smith, 2020.",
            "Material examined. * 1 female; Site A; 30.0°N, 120.0°E.",
            "Holotype: China, Site B.",
        ]
        for index, line in enumerate(lines):
            page.insert_text((72, 72 + index * 20), line)
        doc.save(pdf)

    from occsift.config import LLMConfig, OccSiftConfig
    from occsift.pipeline.runner import ExtractionPipeline

    config = OccSiftConfig(llm=LLMConfig(provider="mock"))
    config.qc.census_fallback = False
    records = ExtractionPipeline(config).extract_file(pdf, doc_id="mixed")
    assert len(records) == 2
    assert {record.verbatim_locality for record in records} == {"Site A", "China, Site B."}


def test_pdf_material_parser_preserves_trawl_range_without_endpoint(tmp_path: Path) -> None:
    pdf = tmp_path / "material_range.pdf"
    with pymupdf.open() as doc:
        page = doc.new_page(width=1200, height=800)
        lines = [
            "Harpiniopsis pedro Smith, 2020.",
            "Material examined. Holotype: Pacific Ocean * 1 female; Clarion-Clipperton Zone;",
            "11°47.862'N, 117°30.639'W - 11°47.152'N, 117°29.490'W; depth 4359-4356 m;",
            "R/V Kilo Moana, Station Ma 16-95, SMF 63354.",
        ]
        for index, line in enumerate(lines):
            page.insert_text((72, 72 + index * 20), line, fontname="china-s")
        doc.save(pdf)

    records = extract_material_examined_pdf(pdf)
    assert len(records) == 1
    assert records[0].decimal_latitude is None and records[0].decimal_longitude is None
    assert "117°29.490'W" in records[0].verbatim_coordinates
    assert "Station Ma 16-95" in records[0].verbatim_locality

    from occsift.config import LLMConfig, OccSiftConfig
    from occsift.pipeline.runner import ExtractionPipeline

    config = OccSiftConfig(llm=LLMConfig(provider="mock"))
    config.qc.census_fallback = False
    normalized = ExtractionPipeline(config).extract_file(pdf, doc_id="range")
    range_records = [record for record in normalized if record.verbatim_coordinates and "117°29.490'W" in record.verbatim_coordinates]
    assert range_records
    assert all(record.decimal_latitude is None and record.decimal_longitude is None for record in range_records)
    holotype_ranges = [record for record in extract_holotype_localities_pdf(pdf) if record.coordinate_is_range]
    assert holotype_ranges
    assert all(record.decimal_latitude is None and record.decimal_longitude is None for record in holotype_ranges)


def test_pdf_material_parser_enumerates_paratype_after_parenthetical(tmp_path: Path) -> None:
    pdf = tmp_path / "material_paratype.pdf"
    with pymupdf.open() as doc:
        page = doc.new_page(width=1200, height=800)
        lines = [
            "Pristimantis etsa sp. nov.",
            "Type material. Holotype: Rio Blanco, 3°54'17\"S, 78°30'27\"W.",
            "Paratype (Fig. 5): near the type locality, 3°54'59\"S, 78°29'31\"W.",
        ]
        for index, line in enumerate(lines):
            page.insert_text((72, 72 + index * 20), line)
        doc.save(pdf)

    records = extract_material_examined_pdf(pdf)
    assert len(records) == 2
    assert {(round(record.decimal_latitude, 6), round(record.decimal_longitude, 6)) for record in records} == {(-3.904722, -78.5075), (-3.916389, -78.491944)}


def test_pipeline_keeps_holotype_species_missing_from_material_section(tmp_path: Path) -> None:
    pdf = tmp_path / "material_plus_holotype.pdf"
    with pymupdf.open() as doc:
        page = doc.new_page(width=1200, height=800)
        lines = [
            "Alpha alpha Smith, 2020.",
            "Material examined. * 1 female; Site A; 30.0°N, 120.0°E.",
            "Beta beta sp. nov.",
            "Holotype: Site B; 31.0°N, 121.0°E.",
        ]
        for index, line in enumerate(lines):
            page.insert_text((72, 72 + index * 20), line)
        doc.save(pdf)

    from occsift.config import LLMConfig, OccSiftConfig
    from occsift.pipeline.runner import ExtractionPipeline

    config = OccSiftConfig(llm=LLMConfig(provider="mock"))
    config.qc.census_fallback = False
    records = ExtractionPipeline(config).extract_file(pdf, doc_id="mixed")
    assert {record.scientific_name for record in records} == {"Alpha alpha", "Beta beta"}


def test_holotype_coordinate_regex_accepts_ordinal_degree_and_curly_seconds() -> None:
    match = _HOLOTYPE_COORDINATE_RE.search("20º53’17”S, 42º31’43”W")
    assert match is not None
    assert match.group(0) == "20º53’17”S, 42º31’43”W"
