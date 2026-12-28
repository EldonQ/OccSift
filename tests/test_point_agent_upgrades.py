"""Tests for PointAgent upgrades: table scanning, nomenclature, search tool, and multi-provider CLI/benchmark."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from typer.testing import CliRunner

from occsift.evaluation.benchmark import BenchmarkRunSpec, run_benchmark
from occsift.cli import app
from occsift.config import OccSiftConfig
from occsift.agents.point_agent import run_point_agent
from occsift.schemas import DocumentBlock, ParsedDocument, TableCell, TableRow


class _ScriptedClient:
    def __init__(self, *replies: object) -> None:
        self.prompts: list[dict] = []
        self._replies = iter(replies)
        self.last_usage = {"prompt_tokens": 50, "completion_tokens": 15, "total_tokens": 65}

    def complete_json(self, system: str, user: str) -> str:
        self.prompts.append(json.loads(user))
        reply = next(self._replies)
        if isinstance(reply, str):
            return reply
        return json.dumps({"d": reply}, ensure_ascii=False)


def test_structured_table_separate_lat_lon_scanning() -> None:
    header = TableRow(
        row_id="r0",
        cells=[
            TableCell(cell_id="c0_0", row_id="r0", column_id="col0", text="Species"),
            TableCell(cell_id="c0_1", row_id="r0", column_id="col1", text="Station"),
            TableCell(cell_id="c0_2", row_id="r0", column_id="col2", text="Latitude"),
            TableCell(cell_id="c0_3", row_id="r0", column_id="col3", text="Longitude"),
        ],
    )
    row1 = TableRow(
        row_id="r1",
        cells=[
            TableCell(cell_id="c1_0", row_id="r1", column_id="col0", text="Eunotia arcus var. uncinata"),
            TableCell(cell_id="c1_1", row_id="r1", column_id="col1", text="Site A"),
            TableCell(cell_id="c1_2", row_id="r1", column_id="col2", text="30.2560"),
            TableCell(cell_id="c1_3", row_id="r1", column_id="col3", text="119.4450"),
        ],
    )
    table_block = DocumentBlock(
        block_id="t1",
        page_start=2,
        page_end=2,
        block_type="table",
        table_id="tbl_1",
        text="Species | Station | Latitude | Longitude\nEunotia arcus var. uncinata | Site A | 30.2560 | 119.4450",
        rows=[header, row1],
    )
    doc = ParsedDocument(doc_id="tbl_doc", source_path="tbl.pdf", title="Table Demo", pages=[], blocks=[table_block])

    # Include <think> block and markdown fence to verify robust parsing
    client = _ScriptedClient(
        '<think>Linking row 1 station A</think>\n```json\n{"d": [[1, "link", ["Eunotia arcus var. uncinata"], "Site A"]]}\n```'
    )
    records, report = run_point_agent(doc, client)
    assert len(records) == 1
    rec = records[0]
    assert rec.scientific_name == "Eunotia arcus var. uncinata"
    assert rec.decimal_latitude == pytest.approx(30.256, abs=1e-4)
    assert rec.decimal_longitude == pytest.approx(119.445, abs=1e-4)
    coord_span = next(s for s in rec.evidence_spans if s.role == "coordinate")
    assert coord_span.table_id == "tbl_1"
    assert coord_span.row_id == "r1"
    assert coord_span.cell_id == "c1_2"
    assert report["calls"] == 1


def test_infraspecific_subgenus_and_genus_sp_nomenclature() -> None:
    blocks = [
        DocumentBlock(block_id="b1", page_start=1, page_end=1, text="Bombus (Thoracobombus) pascuorum at 50.10°N, 8.68°E."),
        DocumentBlock(block_id="b2", page_start=2, page_end=2, text="Einfeldia sp. sampled at 31.75°N, 111.78°E."),
        DocumentBlock(block_id="b3", page_start=3, page_end=3, text="Quercus ilex subsp. ballota at 40.41°N, 3.70°W."),
    ]
    doc = ParsedDocument(doc_id="nom", source_path="nom.txt", title="Nomenclature", pages=[], blocks=blocks)
    client = _ScriptedClient(
        [
            [1, "link", ["Bombus (Thoracobombus) pascuorum"], ""],
            [2, "link", ["Einfeldia sp."], ""],
            [3, "link", ["Quercus ilex subsp. ballota"], ""],
        ]
    )
    records, _ = run_point_agent(doc, client)
    assert [r.scientific_name for r in records] == [
        "Bombus (Thoracobombus) pascuorum",
        "Einfeldia sp.",
        "Quercus ilex subsp. ballota",
    ]


def test_bounded_search_tool_links_station_across_sections() -> None:
    blocks = [
        DocumentBlock(block_id="b1", page_start=1, page_end=1, text="Station S14 is located at 28.4500°N, 117.9200°E."),
        DocumentBlock(block_id="b2", page_start=2, page_end=2, text="Unrelated discussion about climate."),
        DocumentBlock(block_id="b3", page_start=5, page_end=5, text="During summer, Procladius sp. dominated at Station S14."),
    ]
    doc = ParsedDocument(doc_id="srch", source_path="srch.pdf", title="Search Demo", pages=[], blocks=blocks)
    client = _ScriptedClient(
        [[1, "search", "S14"]],
        [[1, "link", ["Procladius sp."], "Station S14"]],
    )
    records, report = run_point_agent(doc, client, max_calls=3)
    assert len(records) == 1
    assert records[0].scientific_name == "Procladius sp."
    assert records[0].source_block_ids == ["b1", "b3"]
    assert report["points"][0]["actions"] == ["search:S14"]
    assert report["points"][0]["read_blocks"] == ["b3"]


def test_points_cli_supports_config_yaml_and_provider_override(tmp_path: Path) -> None:
    src = tmp_path / "sample.txt"
    src.write_text("Apis cerana at River, 25°N, 120°E.", encoding="utf-8")
    cfg_path = tmp_path / "occ.yaml"
    cfg = OccSiftConfig()
    cfg.llm.provider = "ollama"
    cfg.to_yaml(cfg_path)

    runner = CliRunner()
    # --scan-only works cleanly even with an arbitrary provider preset
    res = runner.invoke(app, ["points", str(src), "--config", str(cfg_path), "--scan-only", "-o", str(tmp_path / "out")])
    assert res.exit_code == 0
    assert (tmp_path / "out" / "sample" / "scan.json").is_file()


def test_benchmark_supports_point_agent_engine(tmp_path: Path) -> None:
    src = tmp_path / "p.txt"
    src.write_text("Ginkgo biloba at Mount Tianmu (30.325°N, 119.445°E).", encoding="utf-8")
    gt = tmp_path / "gt.csv"
    gt.write_text("scientificName,verbatimLocality,decimalLatitude,decimalLongitude\nGinkgo biloba,Mount Tianmu,30.325,119.445\n", encoding="utf-8")

    # Monkeypatch-free: test benchmark spec validation & pipeline vs point_agent schema support
    spec = BenchmarkRunSpec(name="pa_test", provider="mock", engine="point_agent", max_calls=2)
    assert spec.engine == "point_agent"

    # Use mock client via monkeypatch-safe wrapper? Actually mock client returns {"records":...}, not {"d":...},
    # so run_benchmark records a clean non-crashing error row without aborting.
    rows = run_benchmark([src], gt, [spec], out_dir=tmp_path / "b_out")
    assert len(rows) == 1
    assert rows[0].strategy == "point_agent"
    assert (tmp_path / "b_out" / "benchmark_summary.md").is_file()


def test_parse_decisions_envelopes_and_rejects_echo() -> None:
    from occsift.agents.point_agent import _parse_decisions

    assert _parse_decisions('{"d": [[1, "review"]]}') == [[1, "review"]]
    assert _parse_decisions('{"decisions": [[2, "skip", "host"]]}') == [[2, "skip", "host"]]
    assert _parse_decisions('[[3, "link", ["Apis cerana"], "Hill"]]') == [[3, "link", ["Apis cerana"], "Hill"]]
    assert _parse_decisions('{"1": ["review"], "2": ["skip", "range"]}') == [[1, "review"], [2, "skip", "range"]]

    # Echoed excerpt dictionary must be rejected
    with pytest.raises(KeyError):
        _parse_decisions('{"1": ["Material examined. Apis cerana at @"]}')


def test_ingest_ignores_uuids_synonymy_and_prose_sentences_as_headings() -> None:
    from occsift.parsers.document import heading_level

    assert heading_level("F03D4367-A7ED-55CC-8607-6F47205CA237") is None
    assert heading_level("MZB.OPHI.6466") is None
    assert heading_level("KIZ230061") is None
    assert heading_level("Tityus infamatus Koch, 1850:91.") is None
    assert heading_level("Total genomic DNA was extracted from fresh fungal mycelium.") is None
    assert heading_level("Exploratory field expeditions in Hispaniola resulted in the discovery of three new species.") is None
    assert heading_level("Hoplitis (Alcidamea) brachypogon (Pérez, 1879)") == 3
    assert heading_level("Centruroides infamatus (C.L. Koch, 1844)") == 3
    assert heading_level("Centruroides rommeli sp. nov.") == 3
    assert heading_level("TAXONOMY") == 2


def test_coords_scans_positive_lat_negative_lon_decimal_pair() -> None:
    from occsift.geo.coords import iter_coordinate_pairs

    text = "aire de Berac, 18.328003, -72.293227, 1,639 m alt."
    matches = list(iter_coordinate_pairs(text))
    assert len(matches) == 1
    start, end, pair = matches[0]
    assert text[start:end] == "18.328003, -72.293227"
    assert pair.latitude == pytest.approx(18.328003, abs=1e-6)
    assert pair.longitude == pytest.approx(-72.293227, abs=1e-6)


def test_coords_scans_signed_lon_two_decimal_pair() -> None:
    from occsift.geo.coords import iter_coordinate_pairs

    matches = list(iter_coordinate_pairs("Station at 21.12, -101.66 in field."))
    assert len(matches) == 1
    assert matches[0][2].latitude == pytest.approx(21.12, abs=1e-4)
    assert matches[0][2].longitude == pytest.approx(-101.66, abs=1e-4)


def test_point_agent_attaches_full_heading_breadcrumb_and_binds_species_span() -> None:
    from occsift.parsers.document import ensure_document_blocks

    doc = ParsedDocument(
        doc_id="bc",
        source_path="bc.xml",
        title="Breadcrumb Demo",
        pages=[],
        blocks=[
            DocumentBlock(block_id="b1", page_start=1, page_end=1, block_type="heading", heading_level=2, text="## Taxonomy"),
            DocumentBlock(block_id="b2", page_start=1, page_end=1, block_type="heading", heading_level=3, text="### Marasmius albipileatus"),
            DocumentBlock(block_id="b3", page_start=1, page_end=1, block_type="heading", heading_level=4, text="#### Holotype."),
            DocumentBlock(block_id="b4", page_start=1, page_end=1, block_type="text", text='China, Hubei, 31°21\'16"N, 110°30\'18"E, HFJAU5209.'),
        ],
    )
    ensure_document_blocks(doc)
    client = _ScriptedClient([[1, "link", ["Marasmius albipileatus"], "China, Hubei"]])
    records, report = run_point_agent(doc, client)
    sent = " | ".join(client.prompts[0]["1"])
    assert "Marasmius albipileatus" in sent
    assert "Holotype." in sent
    assert report["calls"] == 1
    assert len(records) == 1
    taxon_span = next(s for s in records[0].evidence_spans if s.role == "taxon")
    assert taxon_span.block_id == "b2"


def test_point_agent_previous_crosses_attached_subheading() -> None:
    from occsift.parsers.document import ensure_document_blocks

    doc = ParsedDocument(
        doc_id="prev",
        source_path="prev.xml",
        title="Prev Demo",
        pages=[],
        blocks=[
            DocumentBlock(block_id="b1", page_start=1, page_end=1, block_type="text", text="Voucher note for Apis dorsata collected in spring."),
            DocumentBlock(block_id="b2", page_start=1, page_end=1, block_type="heading", heading_level=4, text="#### Holotype."),
            DocumentBlock(block_id="b3", page_start=1, page_end=1, block_type="text", text="Forest site, 25°10'N, 102°40'E."),
        ],
    )
    ensure_document_blocks(doc)
    client = _ScriptedClient(
        [[1, "previous"]],
        [[1, "link", ["Apis dorsata"], "Forest site"]],
    )
    records, report = run_point_agent(doc, client, max_calls=3)
    assert len(records) == 1
    assert records[0].scientific_name == "Apis dorsata"
    assert report["points"][0]["actions"] == ["previous"]


def test_point_agent_normalizes_string_species_dict_items_and_skip_aliases() -> None:
    blocks = [
        DocumentBlock(block_id="b1", page_start=1, page_end=1, text="Apis mellifera at Site A, 25.00°N, 120.00°E."),
        DocumentBlock(block_id="b2", page_start=1, page_end=1, text="Comparative museum specimen, 10.00°S, 105.00°E."),
    ]
    doc = ParsedDocument(doc_id="norm", source_path="n.txt", title="Norm", pages=[], blocks=blocks)
    raw = json.dumps(
        {
            "d": [
                [1, "link", "Apis mellifera", "Site A"],
                {"id": 2, "action": "skip", "reason": "comparative_material"},
            ]
        }
    )
    records, report = run_point_agent(doc, _ScriptedClient(raw))
    assert len(records) == 1
    assert records[0].scientific_name == "Apis mellifera"
    assert report["points"][1]["status"] == "excluded"
    assert report["points"][1]["reason"] == "historical"


def test_point_agent_single_retry_repairs_bad_json_envelope() -> None:
    blocks = [
        DocumentBlock(block_id="b1", page_start=1, page_end=1, text="Apis cerana at River, 26.00°N, 118.00°E."),
    ]
    doc = ParsedDocument(doc_id="rep", source_path="r.txt", title="Repair", pages=[], blocks=blocks)
    client = _ScriptedClient(
        '{"wrong_key": "oops"}',
        [[1, "link", ["Apis cerana"], "River"]],
    )
    records, report = run_point_agent(doc, client, max_calls=3)
    assert len(records) == 1
    assert report["calls"] == 2
    assert "error" not in report


def test_point_agent_parse_decisions_accepts_dict_items() -> None:
    from occsift.agents.point_agent import _parse_decisions

    out = _parse_decisions(
        '{"d": [{"id": 1, "action": "link", "species": ["Ginkgo biloba"], "locality": "Mt. Tianmu"}]}'
    )
    assert out == [[1, "link", ["Ginkgo biloba"], "Mt. Tianmu"]]


def test_point_agent_host_associated_fungus_and_cooccurring_names() -> None:
    blocks = [
        DocumentBlock(
            block_id="b1",
            page_start=1,
            page_end=1,
            text="Qujingunimyces erythrinae on Erythrina crista-galli leaves, 25°31'11\"N, 103°44'49\"E.",
        ),
    ]
    doc = ParsedDocument(doc_id="fng", source_path="f.xml", title="Fungi", pages=[], blocks=blocks)
    client = _ScriptedClient([[1, "link", ["Qujingunimyces erythrinae"], None]])
    records, _ = run_point_agent(doc, client)
    assert [r.scientific_name for r in records] == ["Qujingunimyces erythrinae"]
    assert records[0].verbatim_locality is None


def test_point_agent_skips_range_alias() -> None:
    blocks = [
        DocumentBlock(block_id="b1", page_start=1, page_end=1, text="Lake Sentarum N.P. 00°51'N, 112°06'E might harbor it."),
    ]
    doc = ParsedDocument(doc_id="rng", source_path="r.xml", title="Range", pages=[], blocks=blocks)
    client = _ScriptedClient([[1, "skip", "distribution_only"]])
    records, report = run_point_agent(doc, client)
    assert not records
    assert report["points"][0]["status"] == "excluded"
    assert report["points"][0]["reason"] == "range"


def test_ingest_recognizes_trinomial_nobiliary_author_and_sp_resurr() -> None:
    from occsift.parsers.document import heading_level

    assert heading_level("Osmia (Helicosmia) clypearis acuta Warncke, 1988") == 3
    assert heading_level("Osmia (Tergosmia) rhodoensis (van der Zanden, 1983)") == 3
    assert heading_level("Anthidium (Anthidium) akanthurum Nadimi & Talebi, 2014, sp. resurr.") == 3
    assert heading_level("Ginkgo biloba was collected in summer") is None


def test_point_agent_compact_normalizes_ligatures_and_inline_hyphens() -> None:
    blocks = [
        DocumentBlock(
            block_id="b1",
            page_start=1,
            page_end=1,
            text="Wake\ufb01eld Farm, uM\u2010 khuze Game Reserve, Araneus holzapfelae (-27.62174, 32.24543).",
        ),
    ]
    doc = ParsedDocument(doc_id="ocr", source_path="ocr.txt", title="OCR", pages=[], blocks=blocks)
    client = _ScriptedClient([[1, "link", ["Araneus holzapfelae"], "Wakefield Farm, uMkhuze Game Reserve"]])
    records, _ = run_point_agent(doc, client)
    assert len(records) == 1
    assert records[0].scientific_name == "Araneus holzapfelae"


def test_point_agent_locality_punctuation_equivalence_same_excerpt() -> None:
    blocks = [
        DocumentBlock(
            block_id="b1",
            page_start=1,
            page_end=1,
            text='Rhytidophyllum rubrum. Haiti. • Département du Sud, Massif de la Hotte, 18°20\'59"N, 74°1\'22"W.',
        ),
    ]
    doc = ParsedDocument(doc_id="loc", source_path="loc.xml", title="Loc", pages=[], blocks=blocks)
    client = _ScriptedClient([[1, "link", ["Rhytidophyllum rubrum"], "Haiti, Département du Sud, Massif de la Hotte"]])
    records, _ = run_point_agent(doc, client)
    assert len(records) == 1
    assert records[0].verbatim_locality == "Haiti, Département du Sud, Massif de la Hotte"


def test_detect_species_heading_sp_nov_without_period_and_rejects_labels() -> None:
    from occsift.parsers.document import detect_species_heading, heading_level

    assert detect_species_heading("Pristimantis cantrix sp. nov") == "Pristimantis cantrix"
    assert heading_level("Pristimantis cantrix sp. nov") == 3
    assert detect_species_heading("Proposed standard English name: Cantor Rain Frog") is None
    assert heading_level("Proposed standard Spanish name: Cutín cantor de Carchi") is None
    assert detect_species_heading("Occurrence table") is None
    assert detect_species_heading("Data sourcing") is None
    assert detect_species_heading("Morphology and Natural History") is None
    assert detect_species_heading("Very similarly colored as P. aquilina Zhu & Tan, sp. nov.") is None


def test_point_agent_injects_title_only_when_no_species_ancestor() -> None:
    from occsift.parsers.document import ensure_document_blocks

    doc_generic = ParsedDocument(
        doc_id="t_gen",
        source_path="t_gen.xml",
        title="First record of Scina nana (Crustacea, Amphipoda) in northern coastal waters",
        pages=[],
        blocks=[
            DocumentBlock(block_id="b1", page_start=1, page_end=1, block_type="heading", heading_level=2, text="## Materials and methods"),
            DocumentBlock(block_id="b2", page_start=1, page_end=1, block_type="text", text="Sampling at Ras Al Basit (35.5103° N, 35.4711° E)."),
        ],
    )
    ensure_document_blocks(doc_generic)
    c1 = _ScriptedClient([[1, "link", ["Scina nana"], "Ras Al Basit"]])
    recs1, _ = run_point_agent(doc_generic, c1)
    assert len(recs1) == 1
    assert any(s.startswith("Title: First record of Scina nana") for s in c1.prompts[0]["1"])

    doc_sp = ParsedDocument(
        doc_id="t_sp",
        source_path="t_sp.xml",
        title="Salvia zayuensis and Salvia toxantha (Lamiaceae), two new species from China",
        pages=[],
        blocks=[
            DocumentBlock(block_id="b1", page_start=1, page_end=1, block_type="heading", heading_level=3, text="### Taxonomic treatment"),
            DocumentBlock(block_id="b2", page_start=1, page_end=1, block_type="heading", heading_level=4, text="#### Salvia zayuensis"),
            DocumentBlock(block_id="b3", page_start=1, page_end=1, block_type="text", text='Zayu County, 28°52\'41"N, 96°04\'06"E.'),
        ],
    )
    ensure_document_blocks(doc_sp)
    c2 = _ScriptedClient([[1, "link", ["Salvia zayuensis"], "Zayu County"]])
    recs2, _ = run_point_agent(doc_sp, c2)
    assert len(recs2) == 1
    assert not any(s.startswith("Title: ") for s in c2.prompts[0]["1"])


def test_point_agent_abbreviated_genus_grounding_and_ambiguity_guard() -> None:
    # Unambiguous full-name and abbreviated-name resolution from table
    doc = ParsedDocument(
        doc_id="abbr",
        source_path="abbr.xml",
        title="Lysimachia luzhouensis (Primulaceae), a new species from Sichuan Province, China",
        pages=[],
        blocks=[
            DocumentBlock(block_id="b0", page_start=1, page_end=1, text="## Abstract\nStudy of Lysimachia luzhouensis."),
            DocumentBlock(
                block_id="b1",
                page_start=1,
                page_end=1,
                block_type="table",
                text="P1 | L. luzhouensis | Changtan | 28.251°N, 105.764°E | 1027",
            ),
            DocumentBlock(
                block_id="b2",
                page_start=1,
                page_end=1,
                block_type="table",
                text="P2 | L. wilsonii | Bajiedong | 28.260°N, 105.734°E | 985",
            ),
        ],
    )
    client = _ScriptedClient(
        [
            [1, "link", ["Lysimachia luzhouensis sp. nov."], "Changtan"],
            [2, "link", ["L. wilsonii"], "Bajiedong"],
        ]
    )
    recs, rep = run_point_agent(doc, client)
    assert [r.scientific_name for r in recs] == ["Lysimachia luzhouensis", "Lysimachia wilsonii"]
    assert any(s.role == "taxon" and s.block_id == "b0" for s in recs[0].evidence_spans)
    assert any(s.role == "taxon" and s.block_id == "b2" for s in recs[1].evidence_spans)
    assert any(s.role == "context" and s.block_id == "b0" for s in recs[1].evidence_spans)
    assert rep["points"][0]["status"] == "linked"

    # Full-name output against abbreviated table row when title does not carry the genus
    doc_tbl_abbr = ParsedDocument(
        doc_id="tbl_abbr",
        source_path="tbl_abbr.xml",
        title="New snake records from Veracruz, Mexico",
        pages=[],
        blocks=[
            DocumentBlock(block_id="b0", page_start=1, page_end=1, text="We describe Thamnophis citlaltepetl from Veracruz."),
            DocumentBlock(
                block_id="b1",
                page_start=1,
                page_end=1,
                block_type="table",
                text="MZFZ 5157 | T. citlaltepetl | Oxpantla | 20.69798°N, 98.64629°W",
            ),
        ],
    )
    recs_ta, rep_ta = run_point_agent(
        doc_tbl_abbr, _ScriptedClient([[1, "link", ["Thamnophis citlaltepetl"], "Oxpantla"]])
    )
    assert [r.scientific_name for r in recs_ta] == ["Thamnophis citlaltepetl"]
    assert any(s.role == "taxon" and s.block_id == "b1" and s.text == "T. citlaltepetl" for s in recs_ta[0].evidence_spans)
    assert any(s.role == "context" and s.block_id == "b0" for s in recs_ta[0].evidence_spans)
    assert rep_ta["points"][0]["status"] == "linked"

    # Ambiguous initial must still be rejected
    doc_amb = ParsedDocument(
        doc_id="amb",
        source_path="amb.xml",
        title="Notes on Lysimachia and Lactarius diversity in China",
        pages=[],
        blocks=[
            DocumentBlock(block_id="b0", page_start=1, page_end=1, text="Lysimachia luzhouensis and Lactarius ruber."),
            DocumentBlock(block_id="b1", page_start=1, page_end=1, text="Specimen L. minor at 28.260°N, 105.734°E."),
        ],
    )
    recs_amb, rep_amb = run_point_agent(doc_amb, _ScriptedClient([[1, "link", ["L. minor"], ""]]))
    assert not recs_amb
    assert rep_amb["points"][0]["reason"] == "unsupported_evidence"
    assert rep_amb["points"][0]["rejected_candidate"]["detail"].startswith("abbrev_ambiguous:")

    # Cross-point taxon leakage must still be rejected
    doc_leak = ParsedDocument(
        doc_id="leak",
        source_path="leak.xml",
        title="Two species survey",
        pages=[],
        blocks=[
            DocumentBlock(block_id="b0", page_start=1, page_end=1, text="Apis cerana, River, 25°N, 120°E."),
            DocumentBlock(block_id="b1", page_start=1, page_end=1, text="Bombus terrestris, Hill, 35°N, 110°E."),
        ],
    )
    recs_leak, rep_leak = run_point_agent(doc_leak, _ScriptedClient([[1, "link", ["Bombus terrestris"], ""], [2, "skip", "background"]]))
    assert not recs_leak
    assert rep_leak["points"][0]["rejected_candidate"]["detail"].startswith("taxon_ungrounded:")


def test_point_agent_accent_folded_locality_and_rejected_candidate_log() -> None:
    blocks = [
        DocumentBlock(
            block_id="b1",
            page_start=1,
            page_end=1,
            text='Salvia toxantha. China • Xizang Autonomous Region: Garzê, Bian’er Town, 30°47\'25"N, 101°32\'07"E.',
        ),
        DocumentBlock(
            block_id="b2",
            page_start=1,
            page_end=1,
            text='Salvia toxantha. Sichuan, 31°02\'52"N, 101°36\'58"E.',
        ),
    ]
    doc = ParsedDocument(doc_id="acc", source_path="acc.xml", title="Salvia", pages=[], blocks=blocks)
    client = _ScriptedClient(
        [
            [1, "link", ["Salvia toxantha"], "China, Xizang Autonomous Region, Garze, Bian'er Town"],
            [2, "link", ["Salvia toxantha"], "Nonexistent Valley"],
        ]
    )
    recs, rep = run_point_agent(doc, client)
    assert len(recs) == 1
    assert recs[0].verbatim_locality == "China, Xizang Autonomous Region, Garze, Bian'er Town"
    assert rep["points"][1]["reason"] == "unsupported_evidence"
    assert rep["points"][1]["rejected_candidate"] == {
        "species": ["Salvia toxantha"],
        "locality": "Nonexistent Valley",
        "detail": "locality_ungrounded:Nonexistent Valley",
    }


def test_parse_decisions_extra_envelopes_and_non_aborting_batch_error() -> None:
    from occsift.agents.point_agent import _parse_decisions

    assert _parse_decisions('{"results": [[1, "review"]]}') == [[1, "review"]]
    assert _parse_decisions('{"points": [[2, "skip", "host"]]}') == [[2, "skip", "host"]]
    assert _parse_decisions('{"items": [[3, "skip", "range"]]}') == [[3, "skip", "range"]]
    assert _parse_decisions(
        '{"1": {"action": "link", "species": ["Apis cerana"], "locality": "Hill"}}'
    ) == [[1, "link", ["Apis cerana"], "Hill"]]
    with pytest.raises(KeyError):
        _parse_decisions('{"1": ["Material examined. Apis cerana at @"]}')

    # Batch 1 fails parsing twice, Batch 2 must still link cleanly!
    blocks = [
        DocumentBlock(block_id="b1", page_start=1, page_end=1, text="Apis mellifera at Site A, 25.00°N, 120.00°E."),
        DocumentBlock(block_id="b2", page_start=2, page_end=2, text="Apis cerana at Site B, 26.00°N, 121.00°E."),
    ]
    doc = ParsedDocument(doc_id="bat", source_path="bat.txt", title="Batch", pages=[], blocks=blocks)
    client = _ScriptedClient(
        '{"bad_envelope": 1}',
        '{"still_bad": 2}',
        [[2, "link", ["Apis cerana"], "Site B"]],
    )
    recs, rep = run_point_agent(doc, client, batch_size=1, max_calls=4)
    assert [r.scientific_name for r in recs] == ["Apis cerana"]
    assert rep["points"][0]["reason"] == "parse_error"
    assert rep["points"][1]["status"] == "linked"
    assert "error" not in rep
    assert len(rep["batch_errors"]) == 1
    assert rep["batch_errors"][0]["points"] == [1]


def test_point_agent_ocr_tolerant_locality_and_cross_point_guard() -> None:
    blocks = [
        DocumentBlock(
            block_id="b1",
            page_start=1,
            page_end=1,
            text="Araneus holzapfelae at Li le Leigh Farm, Louis Trichardt (-22.949, 29.870).",
        ),
        DocumentBlock(
            block_id="b2",
            page_start=1,
            page_end=1,
            text="Araneus holzapfelae at Isandlwane Nature Reserve (-28.359, 30.640).",
        ),
        DocumentBlock(
            block_id="b3",
            page_start=1,
            page_end=1,
            text="Araneus holzapfelae at Isandlwane Nature Reserve (-28.400, 30.700).",
        ),
    ]
    doc = ParsedDocument(doc_id="ocr_loc", source_path="ocr_loc.txt", title="OCR Loc", pages=[], blocks=blocks)
    client = _ScriptedClient(
        [
            [1, "link", ["Araneus holzapfelae"], "Little Leigh Farm, Louis Trichardt"],
            [2, "link", ["Araneus holzapfelae"], "Isandlwana Nature Reserve"],
            [3, "link", ["Araneus holzapfelae"], "Nonexistent Nature Reserve"],
        ]
    )
    recs, rep = run_point_agent(doc, client)
    assert len(recs) == 2
    assert [r.verbatim_locality for r in recs] == [
        "Little Leigh Farm, Louis Trichardt",
        "Isandlwana Nature Reserve",
    ]
    assert rep["points"][2]["reason"] == "unsupported_evidence"
    assert rep["points"][2]["rejected_candidate"]["detail"] == "locality_ungrounded:Nonexistent Nature Reserve"


def test_point_agent_splits_truncated_batch_and_accepts_single_decision_dict() -> None:
    from occsift.agents.point_agent import _parse_decisions

    assert _parse_decisions('{"id": 11, "action": "review"}') == [[11, "review"]]
    assert _parse_decisions('{"point_id": 12, "action": "skip", "reason": "host"}') == [[12, "skip", "host"]]

    blocks = [
        DocumentBlock(block_id="b1", page_start=1, page_end=1, text="Apis mellifera at Site A, 25.00°N, 120.00°E."),
        DocumentBlock(block_id="b2", page_start=2, page_end=2, text="Apis cerana at Site B, 26.00°N, 121.00°E."),
    ]
    doc = ParsedDocument(doc_id="spl", source_path="spl.txt", title="Split", pages=[], blocks=blocks)
    client = _ScriptedClient(
        '{"d": [[1, "link", ["Apis mellifera"]',  # truncated JSON -> triggers split
        [[1, "link", ["Apis mellifera"], "Site A"]],
        [[2, "link", ["Apis cerana"], "Site B"]],
    )
    recs, rep = run_point_agent(doc, client, batch_size=2, max_calls=4)
    assert [r.scientific_name for r in recs] == ["Apis mellifera", "Apis cerana"]
    assert rep["calls"] == 3
    assert len(rep["batch_splits"]) == 1
    assert rep["batch_splits"][0]["points"] == [1, 2]
    assert "error" not in rep


def test_ingest_multi_author_figure_species_heading_and_subsection_nesting() -> None:
    from occsift.parsers.document import detect_species_heading, ensure_document_blocks

    assert detect_species_heading(
        "Montagnula minispora M.M. Wang, W.Y. Mo and W. Li sp. nov., Figure 4."
    ) == "Montagnula minispora"
    assert detect_species_heading(
        "Pheidole epaoensis, Gray, von Adelmannsfelden, Ahmed, Brandstetter, Alvarez, Härtel, Mahmood, Mera-Rodríguez & Rabeling sp. nov. (Figs. 11A–11C & 12A–12C)"
    ) == "Pheidole epaoensis"
    assert detect_species_heading(
        "Pheidole epaoensis Gray: urn:lsid:zoobank.org:act:3FF8A4DE-A18B-4671-9E4C-1ABDBC0E1659"
    ) is None

    doc = ParsedDocument(
        doc_id="nest",
        source_path="nest.xml",
        title="Three new species in the Pheidole sexspinosa complex",
        pages=[],
        blocks=[
            DocumentBlock(block_id="b1", page_start=1, page_end=1, block_type="heading", heading_level=2, text="## Taxonomic results"),
            DocumentBlock(block_id="b2", page_start=1, page_end=1, text="Pheidole epaoensis, Gray, Alvarez & Rabeling sp. nov. (Figs. 1A–1C)"),
            DocumentBlock(block_id="b3", page_start=1, page_end=1, block_type="heading", heading_level=3, text="### Type locality"),
            DocumentBlock(block_id="b4", page_start=1, page_end=1, text="Vanuatu: Efate, -17.6155, 168.4743."),
        ],
    )
    ensure_document_blocks(doc)
    assert doc.blocks[1].block_type == "heading"
    assert doc.blocks[2].heading_level == 4
    assert "b2" in doc.blocks[3].context_block_ids


def test_parse_jats_promotes_boxed_single_column_species_heading(tmp_path: Path) -> None:
    from occsift.parsers.document import parse_jats

    xml_path = tmp_path / "boxed.xml"
    xml_path.write_text(
        """<article>
          <front><article-meta><title-group><article-title>Taxonomic review of Allochthonius</article-title></title-group></article-meta></front>
          <body>
            <sec><title>Taxonomy</title>
              <table-wrap id="t1">
                <table><tbody><tr><td>Allochthonius jungsuni Jeong and Harms sp. nov.</td></tr></tbody></table>
              </table-wrap>
              <p>Type material. Holotype: KOREA: 34°46′59.54″N, 128°37′33.06″E.</p>
            </sec>
          </body>
        </article>""",
        encoding="utf-8",
    )
    doc = parse_jats(xml_path)
    assert not any(b.block_type == "table" for b in doc.blocks)
    sp_blocks = [b for b in doc.blocks if b.block_type == "heading" and "Allochthonius jungsuni" in b.text]
    assert len(sp_blocks) == 1
    pt_block = next(b for b in doc.blocks if "34°46′59.54″N" in b.text)
    assert sp_blocks[0].block_id in pt_block.context_block_ids


def test_point_agent_same_sentence_lead_sharing_and_cross_species_guard() -> None:
    # Shared lead clause with no intervening species name -> attached to point 2
    blocks = [
        DocumentBlock(
            block_id="b1",
            page_start=1,
            page_end=1,
            text=(
                "Specimens of C. nucula and H. trunculus were collected from "
                "Crete (35.3357°N, 25.2815°E, 5 m) and Chalkidiki (39.9315°N, 23.7348°E, 5 m)."
            ),
        ),
        DocumentBlock(
            block_id="b2",
            page_start=1,
            page_end=1,
            text=(
                "Apis cerana was collected at Hill (25.00°N, 120.00°E), "
                "and Bombus terrestris at Valley (26.00°N, 121.00°E)."
            ),
        ),
    ]
    doc = ParsedDocument(doc_id="lead", source_path="lead.xml", title="Marine survey", pages=[], blocks=blocks)
    client = _ScriptedClient(
        [
            [1, "link", ["C. nucula", "H. trunculus"], "Crete"],
            [2, "link", ["C. nucula", "H. trunculus"], "Chalkidiki"],
            [3, "link", ["Apis cerana"], "Hill"],
            [4, "link", ["Bombus terrestris"], "Valley"],
        ]
    )
    # Use full-name index entries so C. nucula / H. trunculus don't fail abbrev lookup
    doc.blocks.insert(
        0,
        DocumentBlock(block_id="b0", page_start=1, page_end=1, text="Chondrilla nucula and Hexaplex trunculus."),
    )
    recs, rep = run_point_agent(doc, client)
    sent_p2 = " | ".join(client.prompts[0]["2"])
    assert sent_p2.find("Sentence lead:") != -1
    assert "C. nucula" in sent_p2
    assert "35.3357" not in sent_p2  # never leak other coordinates
    sent_p4 = " | ".join(client.prompts[0]["4"])
    assert "Sentence lead:" not in sent_p4  # intervening species name blocks sharing
    assert "Apis cerana" not in sent_p4
    assert len(recs) == 6
    assert all(p["status"] == "linked" for p in rep["points"])


def test_point_agent_read_wrapper_empty_link_and_invalid_row_log() -> None:
    from occsift.agents.point_agent import _parse_decisions

    assert _parse_decisions('{"d": [[1, "read", "previous"]]}') == [[1, "previous"]]
    assert _parse_decisions('{"d": [{"id": 2, "action": "read", "tool": "search", "query": "S1"}]}') == [[2, "search", "S1"]]

    blocks = [
        DocumentBlock(block_id="b1", page_start=1, page_end=1, text="Site A: 25.00°N, 120.00°E."),
        DocumentBlock(block_id="b2", page_start=2, page_end=2, text="Site B: 26.00°N, 121.00°E."),
    ]
    doc = ParsedDocument(doc_id="inv", source_path="inv.txt", title="Inv", pages=[], blocks=blocks)
    client = _ScriptedClient(
        [[1, "link", []], [2, "bogus", "x"]],
    )
    _, rep = run_point_agent(doc, client)
    assert rep["points"][0]["reason"] == "ambiguous"
    assert rep["points"][1]["reason"] == "invalid_decision"
    assert rep["points"][1]["invalid_row"] == [2, "bogus", "x"]


def test_detect_species_heading_protologues_and_stopwords() -> None:
    from occsift.parsers.document import detect_species_heading

    # Protologue & trailing figure-paren headings must be recognized
    assert detect_species_heading(
        "Clitocybe truncicola (Peck) Sacc. Sylloge Fungorum (Abellini) V: 184 (1887) (Figure 4E–G and Figure 8)."
    ) == "Clitocybe truncicola"
    assert detect_species_heading(
        "Clitocybe violaceifolia Murrill, Mycologia 5: 213 (1913) (Figure 4H, Figure 5C,D and Figure 9)."
    ) == "Clitocybe violaceifolia"
    assert detect_species_heading(
        "Collybia bisterigmata Z.M. He & Zhu L. Yang, in He, Chen, Bau, Wang & Yang, Fungal Diversity 123: 21 (2023) (Figure 4I and Figure 10)."
    ) == "Collybia bisterigmata"
    assert detect_species_heading(
        "Talaromyces angelicae S.H. Yu, T.J. An & H.K. Sang, J. Microbiol. 51(5): 707, 2013."
    ) == "Talaromyces angelicae"
    assert detect_species_heading(
        "Allolepista benekei (H.E. Bigelow & A.H. Sm.) Z.M. He & Y.D. Xu, comb. nov. (Figure 4A,B, Figure 5A,B and Figure 6)."
    ) == "Allolepista benekei"

    # Non-headings, synonymies, labels, and LSIDs must stay rejected
    for bad in (
        "Tityus infamatus Koch, 1850:91.",
        "Pheidole epaoensis Gray: urn:lsid:zoobank.org:act:3FF8A4DE-A18B-4671-9E4C-1ABDBC0E1659",
        "Type species: Talaromyces bacillisporus (Swift) C.R. Benj., Mycologia 47(5): 684, 1955.",
        "= Clitocybe lamoureae Armada, Bellanger, Bidaud & P.-A. Moreau, 2020.",
        "Synonymy. Collybia sinoborealis L. Fan & Y.X. Zhang, Mycologia 118: 433 (2026).",
        "Basionym. Clitocybe benekei H.E. Bigelow & A.H. Sm., Michigan Bot. 9: 30 (1970).",
        "Morphological comparison",
        "Ethical statement",
        "Author contributions",
    ):
        assert detect_species_heading(bad) is None, f"Should reject: {bad}"
