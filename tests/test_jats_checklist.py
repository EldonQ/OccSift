from __future__ import annotations

from pathlib import Path

from occsift.pipeline.evidence_graph import EvidenceGraphBuilder
from occsift.pipeline.table_extract import extract_jats_checklist, extract_jats_material_examined, extract_jats_taxon_treatments


def test_jats_species_checklist_extracts_names_and_study_area(tmp_path: Path) -> None:
    names = [
        "Echinoderma", "Leucoagaricus", "Coprinus", "Lepiota", "Agaricus",
        "Amanita", "Cortinarius", "Laccaria", "Hygrophorus", "Hebeloma",
    ]
    rows = "\n".join(
        f"<tr><td>Chlorophyta</td><td><italic><italic>{genus}</italic><italic>species</italic></italic></td><td>1</td></tr>"
        for genus in names
    )
    xml = f"""<article>
      <front><article-meta><title-group><article-title>Marine algal flora of Faial Island, Azores</article-title></title-group></article-meta></front>
      <body><table-wrap><label>Table 1</label><table>
        <tr><th>Phyllum</th><th>Species (Accepted Name)</th><th>Number of records</th></tr>
        {rows}
      </table></table-wrap></body>
    </article>"""
    path = tmp_path / "article.jats.xml"
    path.write_text(xml, encoding="utf-8")
    builder = EvidenceGraphBuilder("doc")
    records = extract_jats_checklist(path, graph_builder=builder, doc_id="doc")
    assert len(records) == 10
    graph = builder.build()
    assert any(node.node_id == records[0].record_id and node.node_type == "record" for node in graph.nodes)
    assert any(edge.edge_type == "supports" for edge in graph.edges)
    assert {record.verbatim_locality for record in records} == {"Faial Island, Azores"}
    assert records[0].scientific_name == "Echinoderma species"
    assert records[0].table_id is not None and records[0].table_id.startswith("doc_")
    assert records[0].row_id is not None and records[0].row_id.startswith("doc_")
    assert records[0].field_cell_ids["scientific_name"].endswith("_r2_c2")


def test_jats_checklist_preserves_qualified_identifiers(tmp_path: Path) -> None:
    rows = "\n".join(
        f"<tr><td>Tribe</td><td>Centrotypus sp. {index}</td><td></td></tr>"
        for index in range(1, 11)
    )
    xml = f"""<article>
      <front><article-meta><title-group><article-title>Treehoppers of Singapore: a checklist</article-title></title-group></article-meta></front>
      <body><table-wrap><table>
        <tr><th>Tribe</th><th>Species</th><th>Type locality SG</th></tr>
        {rows}
      </table></table-wrap></body>
    </article>"""
    path = tmp_path / "insects.jats.xml"
    path.write_text(xml, encoding="utf-8")
    records = extract_jats_checklist(path)
    assert len(records) == 10
    assert records[0].scientific_name == "Centrotypus sp. 1"
    assert records[0].verbatim_locality == "Singapore"


def test_jats_material_examined_extracts_locality_and_coordinates(tmp_path: Path) -> None:
    xml = """<article><body><sec><title>Aspergillus baeticus</title>
      <p>Material examined. CHINA • Yunnan Province, Lushui City, Walaya Cave, rock surface, 26.080743°N, 98.848391°E.</p>
      <p>Notes. Additional discussion.</p>
    </sec></body></article>"""
    path = tmp_path / "fungi.jats.xml"
    path.write_text(xml, encoding="utf-8")
    records = extract_jats_material_examined(path)
    assert len(records) == 1
    assert records[0].scientific_name == "Aspergillus baeticus"
    assert records[0].verbatim_locality == "Yunnan Province, Lushui City, Walaya Cave"
    assert records[0].decimal_latitude == 26.080743
    assert records[0].decimal_longitude == 98.848391


def test_jats_unbulleted_type_material_separates_specimens(tmp_path: Path) -> None:
    xml = """<article><body><tp:taxon-treatment xmlns:tp="urn:tp">
      <tp:nomenclature><tp:taxon-name><tp:taxon-name-part taxon-name-part-type="genus">Ginkgo</tp:taxon-name-part><tp:taxon-name-part taxon-name-part-type="species">biloba</tp:taxon-name-part></tp:taxon-name></tp:nomenclature>
      <tp:treatment-sec sec-type="Type material"><title>Type material.</title>
        <p>Holotype: male, CHINA, Site A, 30°00'00"N, 120°00'00"E, 1 January 2020 (SDNU). Paratypes: female, CHINA, Site B, 31°00'00"N, 121°00'00"E, 2 January 2020 (SDNU).</p>
      </tp:treatment-sec>
    </tp:taxon-treatment></body></article>"""
    path = tmp_path / "unbulleted.jats.xml"
    path.write_text(xml, encoding="utf-8")
    records = extract_jats_taxon_treatments(path)
    assert len(records) == 2
    assert records[0].verbatim_locality == "Site A"
    assert records[1].verbatim_locality == "Site B"
    assert "Paratypes" not in records[0].verbatim_quote
    assert "Holotype" not in records[1].verbatim_quote


def test_jats_checklist_skips_higher_rank_author_rows(tmp_path: Path) -> None:
    names = [
        "Echinoderma", "Leucoagaricus", "Coprinus", "Lepiota", "Agaricus",
        "Amanita", "Cortinarius", "Laccaria", "Hygrophorus", "Hebeloma",
    ]
    rows = "\n".join(
        f"<tr><td>genus</td><td>{genus} Author, 1900</td></tr><tr><td>species</td><td>{genus} species</td></tr>"
        for genus in names
    )
    xml = f"""<article><front><article-meta><title-group><article-title>Fungi of Terra Nova Bay</article-title></title-group></article-meta></front>
      <body><table-wrap><table><tr><th>Rank</th><th>Scientific Name</th></tr>{rows}</table></table-wrap></body></article>"""
    path = tmp_path / "ranked.jats.xml"
    path.write_text(xml, encoding="utf-8")
    records = extract_jats_checklist(path)
    assert len(records) == 10
    assert all(record.scientific_name.endswith("species") for record in records)


def test_jats_checklist_filters_rarity_table(tmp_path: Path) -> None:
    names = [
        "Echinoderma", "Leucoagaricus", "Coprinus", "Lepiota", "Agaricus",
        "Amanita", "Cortinarius", "Laccaria", "Hygrophorus", "Hebeloma",
    ]
    rows = "\n".join(
        f"<tr><td>{genus} species</td><td>F1 (1)</td><td>+</td></tr>" for genus in names
    )
    xml = f"""<article><front><article-meta><title-group><article-title>Checklist of mayflies in Slovakia</article-title></title-group></article-meta></front>
      <body><table-wrap><table><tr><th>Taxa</th><th>Species rarity</th><th>Last record</th></tr>{rows}</table></table-wrap></body></article>"""
    path = tmp_path / "rarity.jats.xml"
    path.write_text(xml, encoding="utf-8")
    records = extract_jats_checklist(path)
    assert len(records) == 10
    assert records[0].verbatim_locality == "Slovakia"


def test_jats_taxon_treatment_extracts_multiple_dms_specimens(tmp_path: Path) -> None:
    xml = """<article><body><tp:taxon-treatment xmlns:tp="urn:tp">
      <tp:nomenclature><tp:taxon-name>
        <tp:taxon-name-part taxon-name-part-type="genus">Marasmius</tp:taxon-name-part>
        <tp:taxon-name-part taxon-name-part-type="species">jilinensis</tp:taxon-name-part>
      </tp:taxon-name></tp:nomenclature>
      <tp:treatment-sec sec-type="Additional materials examined"><title>Additional materials examined.</title>
        <p>CHINA • Jilin Province, Changchun City, Jingyuetan, alt. 48.6 m, 7 July 2024, 43°48'18"N, 125°29'02"E. Jilin Province, Changchun City, Jingyuetan, on leaves, 7 July 2024, 43°48'05"N, 125°28'48"E.</p>
      </tp:treatment-sec>
    </tp:taxon-treatment></body></article>"""
    path = tmp_path / "treatment.jats.xml"
    path.write_text(xml, encoding="utf-8")
    records = extract_jats_taxon_treatments(path)
    assert len(records) == 2
    assert records[0].scientific_name == "Marasmius jilinensis"
    assert records[0].verbatim_locality == "Jilin Province, Changchun City, Jingyuetan"
    assert records[0].decimal_latitude == 43.805
