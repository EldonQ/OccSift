from __future__ import annotations

from pathlib import Path

from streamlit.testing.v1 import AppTest

ROOT = Path(__file__).resolve().parents[1]


def test_workbench_defaults_to_online_step_point_agent() -> None:
    app = AppTest.from_file(ROOT / "src" / "occsift" / "ui" / "app.py").run(timeout=15)
    assert not app.exception
    selectboxes = {sb.label: sb for sb in app.selectbox}
    assert selectboxes["Extraction Engine"].value == "Point Agent (Coordinate-Anchored)"
    assert selectboxes["Provider Preset"].value == "air-outer"
    assert selectboxes["Reasoning Effort"].value == "low"
    assert "mock" not in selectboxes["Provider Preset"].options
    checkboxes = {cb.label: cb for cb in app.checkbox}
    assert checkboxes["Fallback to Standard Pipeline if 0 coords found"].value is True
    model_input = next(ti for ti in app.text_input if ti.label == "Model")
    assert model_input.value != ""
    assert all(not btn.label.startswith("Load Sample") for btn in app.button)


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
