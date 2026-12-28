import json

from typer.testing import CliRunner

from occsift.cli import app
from occsift.parsers.document import parse_document
from occsift.parsers.mineru import MinerUClient
from occsift.agents.point_agent import run_point_agent
from occsift.schemas import DocumentBlock, ParsedDocument


def scan(*parts):
    doc = ParsedDocument(
        doc_id="demo", source_path="demo.pdf", title="Demo", pages=[],
        blocks=[DocumentBlock(block_id=str(i), page_start=i, page_end=i, text=s)
                for i, s in enumerate(parts, start=1)],
    )
    _, report = run_point_agent(doc, None)
    return report["document_audit"]


def test_same_locality_is_not_same_event_or_same_gps():
    audit = scan(
        "Material examined. Holotype • cave (also known as ABC 1700 and Cliff), 12°N, 45°E; AAA 0001.",
        "Paratypes • same collection data as for holotype; AAA 0002 • "
        "same locality as for holotype; 12 Feb. 2022; AAA \n0003 • same collection data as for preceding; AAA 0004.",
        "Fig. 1. holotype AAA 0001.",
    )
    assert audit["candidate_event_count"] == 2
    assert [v["point"] for v in audit["vouchers"]] == [1, 1, None, None]
    assert [v["event"] for v in audit["vouchers"]] == ["AAA 0001", "AAA 0001", "AAA 0003", "AAA 0003"]
    assert audit["gaps"][0]["event"] == "AAA 0003"


def test_cross_page_voucher_before_second_point_and_unrelated_section():
    audit = scan(
        "Material examined • Site A, 10°N, 20°E; leg.",
        "150", "Journal of Zoology", "A. Person; XYZ 1234 • Site B; 11°N, 21°E; XYZ 1235.",
        "Material examined • same collection data as for preceding; XYZ 1236.",
        "Paratypes • same collectors as for holotype; XYZ 1237.",
    )
    assert [v["point"] for v in audit["vouchers"]] == [1, 2, None, None]
    assert audit["vouchers"][0]["evidence_block"] == "1"
    assert audit["vouchers"][0]["block"] == "4"
    assert len(audit["gaps"]) == 2


def test_ambiguous_coordinate_pairs_do_not_create_voucher_links():
    audit = scan("Material examined • 10°N, 20°E to 12°N, 21°E; XYZ 1234.")
    assert audit["vouchers"][0]["relation"] == "review"
    assert audit["candidate_event_count"] == 0


def test_points_mineru_scan_preserves_headings_and_flags_unresolved_table(tmp_path, monkeypatch):
    pdf = tmp_path / "sample.pdf"
    pdf.write_bytes(b"%PDF-1.4 dummy")
    artifacts = tmp_path / "content_list.json"
    artifacts.write_text(json.dumps([
        {"type": "text", "text_level": 2, "text": "Apis cerana", "page_idx": 0},
        {"type": "text", "text": "Material examined. Site A, 10°N, 20°E; XYZ 1234.", "page_idx": 1},
        {"type": "table", "table_body": "<table><tr><td>Station</td><td>Latitude</td></tr></table>",
         "page_idx": 2},
    ]), encoding="utf-8")

    def fake_parse(self, pdf_path, doc_id):
        assert self.config.enabled
        return self._build_document_from_artifacts(pdf_path, doc_id, artifacts, None)

    monkeypatch.setattr(MinerUClient, "parse_pdf", fake_parse)
    res = CliRunner().invoke(app, ["points", str(pdf), "--mineru", "--scan-only", "-o", str(tmp_path)])
    assert res.exit_code == 0, res.stdout
    report = json.loads((tmp_path / "sample/mineru/scan.json").read_text(encoding="utf-8"))
    assert report["calls"] == 0 and report["settings"]["parser"] == "mineru"
    assert report["document_audit"]["gaps"][0]["reason"] == "inspect_station_table"
    assert report["document_audit"]["vouchers"][0]["point"] == 1
    from occsift.config import MinerUConfig
    doc = parse_document(pdf, mineru_config=MinerUConfig(enabled=True))
    assert doc.blocks[1].context_block_ids == [doc.blocks[0].block_id]
