from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import patch

import pymupdf
from streamlit.testing.v1 import AppTest

ROOT = Path(__file__).resolve().parents[1]


class _FakeLLMClient:
    def __init__(self, reply: str, usage: dict[str, int] | None = None, on_token=None) -> None:
        self._reply = reply
        self.last_usage = usage or {"prompt_tokens": 120, "completion_tokens": 30, "total_tokens": 150}
        self._on_token = on_token

    def complete_json(self, system_prompt: str, user_prompt: str) -> str:
        if self._on_token is not None:
            self._on_token(self._reply)
        return self._reply

    def test_connection(self) -> tuple[bool, str]:
        return True, "ok"


def test_workbench_defaults_to_online_step_point_agent() -> None:
    app = AppTest.from_file(ROOT / "src" / "occsift" / "ui" / "app.py").run(timeout=15)
    assert not app.exception
    selectboxes = {sb.label: sb for sb in app.selectbox}
    assert "Extraction Engine" not in selectboxes
    assert "Chunking Strategy" not in selectboxes
    assert "Geocoder" not in selectboxes
    assert selectboxes["Provider Preset"].value == "air-outer"
    assert selectboxes["Reasoning Effort"].value == "low"
    assert "mock" not in selectboxes["Provider Preset"].options
    checkboxes = {cb.label: cb for cb in app.checkbox}
    assert "Fallback to Standard Pipeline if 0 coords found" not in checkboxes
    assert "Enable Geocoding Fallback" not in checkboxes
    assert checkboxes["MinerU cloud OCR"].value is False
    checkboxes["MinerU cloud OCR"].check().run(timeout=15)
    assert next(c for c in app.checkbox if c.label == "Bypass proxy for MinerU").value is False
    model_input = next(ti for ti in app.text_input if ti.label == "Model")
    assert model_input.value != ""
    assert all(not btn.label.startswith("Load Sample") for btn in app.button)


def test_provider_preset_switch_updates_model_and_base_url() -> None:
    app = AppTest.from_file(ROOT / "src" / "occsift" / "ui" / "app.py").run(timeout=15)
    assert not app.exception
    sb = next(s for s in app.selectbox if s.label == "Provider Preset")
    sb.select("deepseek").run(timeout=15)
    assert not app.exception
    inputs = {ti.label: ti.value for ti in app.text_input}
    assert inputs["Model"] == "deepseek-chat"
    assert inputs["Base URL"] == "https://api.deepseek.com/v1"
    effort = next(s for s in app.selectbox if s.label == "Reasoning Effort").value
    assert effort == ""

    sb = next(s for s in app.selectbox if s.label == "Provider Preset")
    sb.select("air-outer").run(timeout=15)
    assert not app.exception
    inputs = {ti.label: ti.value for ti in app.text_input}
    assert "air-outer.com" in inputs["Base URL"]
    effort = next(s for s in app.selectbox if s.label == "Reasoning Effort").value
    assert effort == "low"


def _fake_complete_json(reply: str, usage: dict[str, int]):
    def _impl(self, system_prompt: str, user_prompt: str) -> str:
        self.last_usage = dict(usage)
        if getattr(self, "on_token", None) is not None:
            self.on_token(reply)
        return reply

    return _impl


def test_local_scan_works_without_a_model_and_keeps_the_ledger() -> None:
    with patch("occsift.llm.clients.create_llm_client") as model:
        app = AppTest.from_file(ROOT / "src" / "occsift" / "ui" / "app.py").run(timeout=15)
        app.text_area[0].set_value("Tragopan caboti at Jinfo Mountain (29°05′N, 107°10′E).")
        next(b for b in app.button if b.label == "Scan locally").click().run(timeout=15)
    assert not app.exception
    model.assert_not_called()
    assert app.session_state["records"] == []
    assert [r["status"] for r in app.session_state["ledger_rows"]] == ["pending"]
    assert app.session_state["file_summaries"][0]["tokens"] == 0
    assert len(app.get("download_button")) == 1


def test_run_extraction_pasted_text_point_agent(monkeypatch) -> None:
    monkeypatch.setenv("AIR_OUTER_API_KEY", "test-key")
    reply = json.dumps({"d": [[1, "link", ["Tragopan caboti"], "重庆金佛山自然保护区"]]})
    usage = {"prompt_tokens": 120, "completion_tokens": 30, "total_tokens": 150}

    with patch("occsift.llm.clients.OpenAICompatibleClient.complete_json", _fake_complete_json(reply, usage)):
        app = AppTest.from_file(ROOT / "src" / "occsift" / "ui" / "app.py").run(timeout=15)
        app.text_area[0].set_value(
            "在重庆金佛山自然保护区（29°05′N、107°10′E）采集到黄腹角雉 Tragopan caboti 标本1号。"
        )
        run_btn = next(b for b in app.button if b.label == "Run Extraction")
        run_btn.click().run(timeout=15)

    assert not app.exception
    assert len(app.session_state["records"]) == 1
    assert app.session_state["records"][0].scientific_name == "Tragopan caboti"
    assert app.session_state["file_summaries"][0]["status"] == "ok"
    assert app.session_state["file_summaries"][0]["tokens"] == 150
    assert len(app.session_state["ledger_rows"]) == 1


def test_run_extraction_pure_chinese_species_point_agent(monkeypatch) -> None:
    monkeypatch.setenv("AIR_OUTER_API_KEY", "test-key")
    reply = json.dumps({"d": [[1, "link", ["黄腹角雉"], "重庆金佛山自然保护区"]]}, ensure_ascii=False)
    usage = {"prompt_tokens": 110, "completion_tokens": 25, "total_tokens": 135}

    with patch("occsift.llm.clients.OpenAICompatibleClient.complete_json", _fake_complete_json(reply, usage)):
        app = AppTest.from_file(ROOT / "src" / "occsift" / "ui" / "app.py").run(timeout=15)
        app.text_area[0].set_value("在重庆金佛山自然保护区（29°05′N、107°10′E）记录到黄腹角雉。")
        run_btn = next(b for b in app.button if b.label == "Run Extraction")
        run_btn.click().run(timeout=15)

    assert not app.exception
    assert len(app.session_state["records"]) == 1
    rec = app.session_state["records"][0]
    assert rec.scientific_name == "黄腹角雉"
    assert rec.vernacular_name == "黄腹角雉"
    assert "chinese_vernacular_only" in rec.qc_flags
    assert app.session_state["file_summaries"][0]["status"] == "ok"


def test_run_extraction_zero_coords_stops_without_llm(monkeypatch) -> None:
    monkeypatch.setenv("AIR_OUTER_API_KEY", "test-key")
    calls: list[str] = []

    def _fail_if_called(self, system_prompt: str, user_prompt: str) -> str:
        calls.append(user_prompt)
        raise AssertionError("PointAgent should not call the LLM when 0 coordinates exist")

    text = (
        "本研究在重庆金佛山国家级自然保护区开展蜻蜓目昆虫野外调查，"
        "于北坡三泉镇和南坡头渡镇分别设置了样线进行系统采集记录。"
        "共记录到蓝丽蟌分布于金佛山北坡三泉镇。"
    )
    with patch("occsift.llm.clients.OpenAICompatibleClient.complete_json", _fail_if_called):
        app = AppTest.from_file(ROOT / "src" / "occsift" / "ui" / "app.py").run(timeout=15)
        app.text_area[0].set_value(text)
        run_btn = next(b for b in app.button if b.label == "Run Extraction")
        run_btn.click().run(timeout=15)

    assert not app.exception
    assert calls == []
    assert app.session_state["records"] == []
    summary = app.session_state["file_summaries"][0]
    assert summary["status"] == "no_coords"
    assert summary["tokens"] == 0


def test_run_extraction_pdf_and_csv_no_tables_attr_error(tmp_path: Path) -> None:
    from occsift.config import OccSiftConfig
    from occsift.ui.app import _run_extraction_ui

    class _FakeUpload:
        def __init__(self, name: str, data: bytes) -> None:
            self.name = name
            self._data = data

        def getvalue(self) -> bytes:
            return self._data

    pdf_path = tmp_path / "sample.pdf"
    pdf = pymupdf.open()
    page = pdf.new_page()
    page.insert_text(
        (50, 80),
        "Tragopan caboti recorded at Baishanzu National Park (27.7561 N, 119.1936 E). "
        "Additional field survey notes provide enough text so this PDF is treated as digital text.",
    )
    pdf.save(pdf_path)
    pdf.close()

    csv_bytes = "scientificName,decimalLatitude,decimalLongitude,locality\nApis cerana,25.0,120.0,River\n".encode("utf-8")
    uploads = [
        _FakeUpload("sample.pdf", pdf_path.read_bytes()),
        _FakeUpload("survey.csv", csv_bytes),
    ]
    reply = json.dumps({"d": [[1, "link", ["Tragopan caboti"], "Baishanzu National Park"]]})

    def fake_factory(cfg, on_token=None):
        return _FakeLLMClient(reply, on_token=on_token)

    cfg = OccSiftConfig()
    app = AppTest.from_file(ROOT / "src" / "occsift" / "ui" / "app.py").run(timeout=15)
    with patch("occsift.ui.app.create_llm_client", side_effect=fake_factory):
        with patch("occsift.ui.app.st") as mock_st:
            mock_st.session_state = {}
            mock_st.status.return_value.__enter__ = lambda s: s
            mock_st.status.return_value.__exit__ = lambda s, *a: False
            _run_extraction_ui(
                cfg=cfg,
                max_calls=4,
                uploaded_files=uploads,
                pasted_text="",
            )
            summaries = mock_st.session_state["file_summaries"]
            assert len(summaries) == 2
            assert all(s["status"] == "ok" for s in summaries), summaries
            assert all("tables" not in str(s["error"]) for s in summaries)
            assert len(mock_st.session_state["records"]) == 2
            assert not app.exception


def test_build_approved_review_records_handles_none_page_and_multifile() -> None:
    from occsift.ui.app import build_approved_review_records

    rows = [
        {
            "approve": True,
            "point_id": 1,
            "curated_scientific_name": "Apis cerana",
            "curated_locality": "River",
            "raw": "25.0°N, 120.0°E",
            "lat": 25.0,
            "lon": 120.0,
            "quote": "Apis cerana at River",
            "block": "b1",
            "page": None,
            "doc_id": "doc_a",
            "source_file": "paper_a.pdf",
        },
        {
            "approve": True,
            "point_id": 2,
            "curated_scientific_name": "Bombus terrestris",
            "curated_locality": "Hill",
            "raw": "35.0°N, 110.0°E",
            "lat": 35.0,
            "lon": 110.0,
            "quote": "Bombus terrestris at Hill",
            "block": "b2",
            "page": 3,
            "doc_id": "doc_b",
            "source_file": "paper_b.pdf",
        },
    ]
    recs = build_approved_review_records("fallback_doc", "fallback.pdf", rows)
    assert len(recs) == 2
    assert recs[0].page_start == 1 and recs[0].page_end == 1
    assert recs[0].doc_id == "doc_a" and recs[0].source_file == "paper_a.pdf"
    assert recs[1].page_start == 3 and recs[1].doc_id == "doc_b" and recs[1].source_file == "paper_b.pdf"


def test_point_ledger_review_helpers() -> None:
    from occsift.ui.app import build_approved_review_records, load_point_ledger

    payload = {
        "doc_id": "demo_doc",
        "settings": {"source": "demo.xml"},
        "points": [
            {
                "id": 3,
                "status": "review",
                "reason": "unsupported_evidence",
                "raw": "28.251°N, 105.764°E",
                "lat": 28.251,
                "lon": 105.764,
                "quote": "L. luzhouensis at Changtan",
                "block": "b1",
                "page": 1,
                "rejected_candidate": {
                    "species": ["Lysimachia luzhouensis"],
                    "locality": "Changtan",
                    "detail": "taxon_ungrounded:Lysimachia luzhouensis",
                },
            },
            {
                "id": 4,
                "status": "linked",
                "reason": "source_matched",
                "raw": "28.260°N, 105.734°E",
                "lat": 28.260,
                "lon": 105.734,
                "quote": "L. wilsonii at Bajiedong",
                "block": "b2",
                "page": 1,
            },
        ],
    }
    rows = load_point_ledger(payload)
    assert len(rows) == 2
    assert rows[0]["curated_scientific_name"] == "Lysimachia luzhouensis"
    assert rows[0]["rejected_detail"].startswith("taxon_ungrounded:")

    rows[0]["approve"] = True
    recs = build_approved_review_records("demo_doc", "demo.xml", rows)
    assert len(recs) == 1
    assert recs[0].scientific_name == "Lysimachia luzhouensis"
    assert recs[0].approved is True
    assert recs[0].qc_status == "pass"
    assert "human_curated_from_review" in recs[0].qc_flags
