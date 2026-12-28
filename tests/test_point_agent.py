import json
from pathlib import Path

import httpx
import pytest
from typer.testing import CliRunner

from occsift.cli import app
from occsift.config import LLMConfig
from occsift.geo.coords import iter_coordinate_pairs
from occsift.llm import clients
from occsift.agents.point_agent import run_point_agent
from occsift.schemas import DocumentBlock, ParsedDocument


class Scripted:
    last_usage = {"prompt_tokens": 90, "completion_tokens": 10, "total_tokens": 100}

    def __init__(self, *replies):
        self.prompts = []
        self.replies = iter(replies)

    def complete_json(self, system, user):
        self.prompts.append(json.loads(user))
        return json.dumps({"d": next(self.replies)})


def document(*paragraphs):
    blocks = [
        DocumentBlock(block_id=f"b{i}", page_start=i, page_end=i, text=text)
        for i, text in enumerate(paragraphs, 1)
    ]
    return ParsedDocument(doc_id="demo", title="Demo", source_path="demo.pdf", pages=[], blocks=blocks)


@pytest.mark.parametrize("text, expected", [
    ("6°01′27.20″ S, 50°17′54.73″ W", (-6.024222, -50.298536)),
    ("26°24.07'N, \n108°13.58'E", (26.401167, 108.226333)),
    ("21.1264N, -101.6688W", (21.1264, -101.6688)),
    ("东经119.1936°，北纬27.7561°", (27.7561, 119.1936)),
    ("-22.950, 29.870", (-22.95, 29.87)),
    ("N 12.3°, W 40.8°", (12.3, -40.8)),
])
def test_source_coordinates_and_offsets(text, expected):
    source = f"One {text} at site."
    (start, end, pair), = iter_coordinate_pairs(source)
    assert source[start:end] == pair.raw_text == text
    assert (pair.latitude, pair.longitude) == pytest.approx(expected)


def test_no_charge_for_non_points():
    doc = document("25°C, n=87. 2024, 2025. 91°N, 0°E. 12°N, 40°N. -25°N, 30°E.")
    records, log = run_point_agent(doc, Scripted())
    assert records == log["points"] == []
    assert log["calls"] == 0


def test_revisit_only_the_unresolved_mention_and_preserve_cross_page_sources():
    doc = document("Material examined. Apis mellifera.", "Island, 25°N, 120°E.",
                   "Background. 27°N, 122°E.")
    client = Scripted([[1, "material"], [2, "skip", "background"]],
                      [[1, "link", ["Apis mellifera"], "Island"]])
    records, log = run_point_agent(doc, client)
    assert [list(p) for p in client.prompts] == [["1", "2"], ["1"]]
    assert "Apis" not in str(client.prompts[0]) and "Apis" in str(client.prompts[1])
    assert log["points"][0]["actions"] == ["material"]
    assert log["points"][1]["status"] == "excluded"
    assert log["total_tokens"] == 200
    record, = records
    assert record.source_block_ids == ["b2", "b1"]
    assert record.page_start == 2 and record.evidence_spans[1].page_start == 1
    assert record.verbatim_coordinates == "25°N, 120°E"
    assert record.decimal_longitude == 120


def test_two_species_can_share_a_site_and_duplicate_mentions_keep_their_ids():
    doc = document("Apis mellifera and Apis cerana at 25°N, 120°E.",
                   "Apis mellifera again at 25°N, 120°E.")
    client = Scripted([[1, "link", ["Apis mellifera", "Apis cerana"], ""],
                       [2, "link", ["Apis mellifera"], ""]])
    records, log = run_point_agent(doc, client)
    assert [r.scientific_name for r in records] == ["Apis mellifera", "Apis cerana"]
    assert log["points"][1]["records"] == [records[0].record_id]


def test_other_points_cannot_supply_names_or_localities():
    doc = document("Apis cerana, River, 25°N, 120°E.", "Bombus terrestris, Hill, 35°N, 110°E.")
    client = Scripted([[1, "link", ["Bombus terrestris"], "River"], [2, "link", ["Bombus terrestris"], "River"]])
    records, log = run_point_agent(doc, client)
    assert not records
    assert all(p["reason"] == "unsupported_evidence" for p in log["points"])


def test_unresolved_points_never_disappear_or_loop():
    doc = document("Apis mellifera", "Site: 25°N, 120°E and 25°N, 121°E, 25°N, 122°E.")
    decision = [[1, "previous"], [2, "review"], [2, "skip", "host"], [400, "review"]]
    _, log = run_point_agent(doc, Scripted(decision), max_calls=1)
    assert [p["reason"] for p in log["points"]] == ["budget", "missing_or_duplicate_decision",
                                                     "missing_or_duplicate_decision"]
    _, log = run_point_agent(doc, Scripted(decision, [[1, "previous"]]))
    assert log["calls"] == 2 and log["points"][0]["reason"] == "read_limit"
    _, log = run_point_agent(doc, Scripted(decision), allow_read=False)
    assert log["calls"] == 1 and log["points"][0]["reason"] == "read_limit"


def test_no_fallback_to_other_keys(monkeypatch, tmp_path):
    monkeypatch.delenv("AIR_OUTER_API_KEY", raising=False)
    monkeypatch.setenv("OCCSIFT_API_KEY", "old")
    config = LLMConfig(provider="air-outer")
    assert config.resolve_api_key(tmp_path / "missing.env") is None
    with pytest.raises(ValueError):
        LLMConfig(provider="air-outer", base_url="https://example.org").resolve_base_url()


def test_cli_budget_cache_and_key_isolation(monkeypatch, tmp_path: Path):
    monkeypatch.setenv("AIR_OUTER_API_KEY", "new-token")
    monkeypatch.setenv("AIR_OUTER_MODEL", "example-model")
    source = tmp_path / "example.txt"
    source.write_text("Material examined. Apis cerana, River, 25°N, 120°E.", encoding="utf-8")
    calls = []

    def post(client, url, headers, payload, max_retries):
        calls.append(url)
        assert headers["Authorization"] == "Bearer new-token"
        assert max_retries == 0 and payload["max_tokens"] == 512 and payload["model"] == "example-model"
        content = json.dumps({"d": [[1, "link", ["Apis cerana"], "River"]]})
        return httpx.Response(200, request=httpx.Request("POST", url),
                              json={"choices": [{"message": {"content": content}}], "usage": Scripted.last_usage})

    monkeypatch.setattr(clients, "_post_with_retry", post)
    runner = CliRunner()
    args = ["points", str(source), "-o", str(tmp_path)]
    assert runner.invoke(app, [*args, "--scan-only"]).exit_code == 0
    assert not calls
    assert runner.invoke(app, args).exit_code == 0
    assert "Cached" in runner.invoke(app, args).stdout
    assert calls == ["https://co.air-outer.com/v1/chat/completions"]
    results = tmp_path / "example"
    assert all("new-token" not in f.read_text(encoding="utf-8") for f in results.iterdir())
    point, = json.loads((results / "occurrences.geojson").read_text(encoding="utf-8"))["features"]
    assert point["geometry"]["coordinates"] == [120, 25]
    assert runner.invoke(app, [*args, "--refresh"]).exit_code == 0
    assert len(calls) == 2


def test_point_agent_emits_stage_events() -> None:
    doc = document("Material examined. Apis cerana, River, 25°N, 120°E.")
    events: list[dict[str, object]] = []
    decision = [[1, "link", ["Apis cerana"], "River"]]
    recs, rep = run_point_agent(doc, Scripted(decision), on_event=events.append)
    assert len(recs) == 1
    assert rep["calls"] == 1
    stages = [e["stage"] for e in events]
    assert stages == ["scan", "llm_start", "llm_done", "complete"]


def test_chinese_locality_with_pdf_spaces_grounding() -> None:
    doc = document("在 重庆 金佛山 自然保护区（29°05′N、107°10′E）采集到 Tragopan caboti 标本。")
    decision = [[1, "link", ["Tragopan caboti"], "重庆金佛山自然保护区"]]
    recs, rep = run_point_agent(doc, Scripted(decision))
    assert len(recs) == 1
    assert recs[0].verbatim_locality == "重庆金佛山自然保护区"
    assert rep["points"][0]["status"] == "linked"


def test_pure_chinese_species_grounding_and_rejection() -> None:
    doc = document("在重庆金佛山自然保护区（29°05′N、107°10′E）记录到黄 腹 角 雉与蓝丽蟌。")
    decision = [[1, "link", ["黄腹角雉", "蓝丽蟌"], "重庆金佛山自然保护区"]]
    recs, rep = run_point_agent(doc, Scripted(decision))
    assert len(recs) == 2
    assert [r.scientific_name for r in recs] == ["黄腹角雉", "蓝丽蟌"]
    assert [r.vernacular_name for r in recs] == ["黄腹角雉", "蓝丽蟌"]
    assert all("chinese_vernacular_only" in r.qc_flags for r in recs)
    assert rep["points"][0]["status"] == "linked"

    # Reject ungrounded Chinese species and generic non-taxon nouns
    bad_recs, bad_rep = run_point_agent(doc, Scripted([[1, "link", ["大熊猫"], ""]]))
    assert not bad_recs
    assert bad_rep["points"][0]["reason"] == "unsupported_evidence"
    assert "taxon_ungrounded:大熊猫" in bad_rep["points"][0]["rejected_candidate"]["detail"]

    noun_recs, noun_rep = run_point_agent(doc, Scripted([[1, "link", ["自然保护区"], ""]]))
    assert not noun_recs
    assert noun_rep["points"][0]["reason"] == "unsupported_evidence"
    assert "invalid_taxon_format:自然保护区" in noun_rep["points"][0]["rejected_candidate"]["detail"]


def test_combined_chinese_and_latin_taxon_splits_vernacular() -> None:
    doc = document("在重庆金佛山自然保护区（29°05′N、107°10′E）采集到黄腹角雉 Tragopan caboti 标本。")
    recs, rep = run_point_agent(doc, Scripted([[1, "link", ["黄腹角雉 Tragopan caboti"], "重庆金佛山自然保护区"]]))
    assert len(recs) == 1
    assert recs[0].scientific_name == "Tragopan caboti"
    assert recs[0].vernacular_name == "黄腹角雉"
    assert "chinese_vernacular_only" not in recs[0].qc_flags
    assert rep["points"][0]["status"] == "linked"
