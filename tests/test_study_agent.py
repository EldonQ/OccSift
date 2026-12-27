"""Offline tests of the study agent, including evidence-removal and replay checks."""
import json
from pathlib import Path
from types import SimpleNamespace

import openpyxl
import pymupdf
import pytest

from occsift.study_agent import run_study


class Model:
    model = "fixture"
    last_usage = {"total_tokens": 20}

    def __init__(self, tools=()):
        self.inputs = []
        self.tools = tools

    def complete_json(self, system, prompt):
        self.inputs.append(json.loads(prompt))
        if "tables" in self.inputs[-1]:
            return '{"sites":"T1","roster":"X1:List","additional":["ZMB99","AB12"]}'
        return json.dumps({"use": list(self.tools)})


class PageReader:
    def __init__(self):
        self.calls = []

    def parse_pdf(self, path):
        with pymupdf.open(path) as doc:
            self.calls.append(len(doc))
            return SimpleNamespace(blocks=[SimpleNamespace(text=doc[0].get_text())])


def article(folder):
    path = folder / "sample.xml"
    path.write_text("""<article><body>
    <p>2 individuals were collected from 1 locality. In addition we examined a type (ZMB 99).</p>
    <table-wrap><label>Table 1.</label><table>
    <tr><th>Serial</th><th>Locality</th><th>Latitude / Longitude</th></tr>
    <tr><td>5</td><td>Oak</td><td>12.34567, 88.76543</td></tr></table></table-wrap>
    <p>AB12 collected from Oak (12.34567°N, 88.76543°E) on 22 June 2021;
    AB13 collected with the holotype from the same locality.</p></body></article>""", encoding="utf-8")
    book = openpyxl.Workbook()
    sheet = book.active
    sheet.title = "List"
    sheet.append(["Voucher No.", "Species", "Status", "Locality"])
    sheet.append(["AB12", "Testus minor", "Holotype", "Oak"])
    sheet.append(["AB13", None, "Paratype", "Oak"])
    sheet.merge_cells("B2:B3")
    sheet.append(["ZMB99", "Testus major", "Holotype", "NA"])
    book.save(folder / "sample_s1.xlsx")
    return path


def test_agent_can_follow_a_link_once_and_replay_without_model(tmp_path):
    source = article(tmp_path)
    model = Model(["reread", "reread", "mineru", "invalid"])
    report = run_study(source, tmp_path, model)
    assert report["plan"]["additional"] == {"ZMB99": "p1"}  # unsupported exclusion refused
    assert report["trace"][1]["executed"] == ["reread"]
    assert report["summary"]["before_audit"] == 1
    assert report["summary"]["accepted"] == 2
    assert report["events"][0]["linked"] == ["AB13"]
    assert report["events"][0]["date"] == "2021-06-22"
    assert report["usage"]["total_tokens"] == 40
    assert "12.34567" not in str(model.inputs)
    replay = run_study(source, tmp_path, model)
    assert replay["usage"]["calls"] == 0 and len(model.inputs) == 2
    assert replay["events"] == report["events"]
    assert json.loads((tmp_path / "events.geojson").read_text("utf-8"))["features"][0][
        "geometry"]["coordinates"] == [88.76543, 12.34567]


def test_agent_can_decline_followup(tmp_path):
    source = article(tmp_path)
    report = run_study(source, tmp_path, Model())
    assert report["summary"]["accepted"] == 1
    assert report["vouchers"][1]["issue"] == "check_holotype"


@pytest.mark.parametrize("remove", ["body", "site", "supplement", "merged_taxon"])
def test_missing_evidence_does_not_create_points(tmp_path, remove):
    source = article(tmp_path)
    text = source.read_text("utf-8")
    if remove == "supplement":
        (tmp_path / "sample_s1.xlsx").rename(tmp_path / "other.xlsx")
        with pytest.raises(ValueError):
            run_study(source, tmp_path)
        return
    if remove == "merged_taxon":
        book = openpyxl.load_workbook(tmp_path / "sample_s1.xlsx")
        book.active.unmerge_cells("B2:B3")
        book.save(tmp_path / "sample_s1.xlsx")
        report = run_study(source, tmp_path)
        assert report["vouchers"][1]["issue"] == "missing_taxon"
        assert report["events"][0]["vouchers"] == ["AB12"]
        return
    source.write_text(text.replace("12.34567°N" if remove == "body" else "12.34567,", "NA"), "utf-8")
    assert not run_study(source, tmp_path)["events"]


def test_page_tool_restricted_to_one_page_and_only_on_a_gap(tmp_path):
    source = article(tmp_path)
    with pymupdf.open() as doc:
        doc.new_page().insert_text((50, 50), "Cover")
        doc.new_page().insert_text((50, 50), "Table 1. Sampling sites\n12.34567, 88.76543")
        doc.save(source.with_suffix(".pdf"))
    reader = PageReader()
    model = Model(["mineru", "mineru"])
    report = run_study(source, tmp_path, model, reader)
    assert not reader.calls  # no site discrepancy
    source.write_text(source.read_text("utf-8").replace("1 locality", "2 localities"), "utf-8")
    report = run_study(source, tmp_path, model, reader)
    assert reader.calls == [1]
    assert report["pdf"]["page"] == 2 and report["pdf"]["mineru_pairs"] == 1


def test_published_study_integration_offline(tmp_path):
    source = Path("benchmarks/literature_candidates/supplements/ptychtolaemus_2025.xml")
    if not (source.is_file() and source.with_name(source.stem + "_s2.xlsx").is_file()):
        pytest.skip("local publisher files not installed")
    report = run_study(source, tmp_path)
    rows = {r["voucher"]: r for r in report["vouchers"]}
    assert report["plan"]["reported"] == {"individuals": 44, "localities": 29}
    assert report["summary"]["accepted"] == 35 and report["summary"]["pending"] == 9
    assert len(report["events"]) == 27 and report["summary"]["sites"] == 25
    assert report["name_only"]["unique_name_matches"] == 21
    assert report["name_only"]["name_match_in_review"] == ["ADR1440"]
    assert len(report["name_only"]["accepted_without_unique_name"]) == 15
    assert report["matrix_labels_without_treatment"]["X1:S5"] == {"Ptyctolaemus namdhaphaensis": 15}
    assert rows["ADR3179"]["link"] == "with:ADR3178"
    assert rows["ADR1411"]["body"] == rows["ADR1410"]["body"] == rows["ADR1412"]["body"]
    assert rows["ZSI-R-29479"]["issue"] == "locality_conflict"
    assert rows["ADR1440"]["issue"] == "locality_conflict"
    assert rows["ADR3484"]["issue"] == "district_conflict"
    assert rows["ZSI-R-29480"]["candidates"] == ["17", "18"]
    assert rows["ADR1408"]["issue"] == "missing_body"
    assert rows["ADR1152"]["issue"] == "no_printed_pair"
    assert {r["accession"] for r in report["outside_roster"]} == {"LC897097", "LC897089"}
    assert report["site_audit"]["uncollected_mentions"] == ["2"]
    dates = {e["date"]: len(e["vouchers"]) for e in report["events"] if e["site"] == "25"}
    assert dates == {"2016-06-30": 3, "2022-05-23": 1}
