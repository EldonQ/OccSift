from __future__ import annotations

import json
from io import BytesIO

import pytest

from occsift.schemas import OccurrenceRecord
from occsift.ui.workspace import edited_records, load_batch, review_frame, review_ledgers, spatial_outputs


def _upload(payload):
    file = BytesIO(json.dumps(payload).encode("utf-8-sig"))
    file.name = "results.json"
    return file


def _record(name="Apis cerana"):
    return OccurrenceRecord(
        record_id="d1_r1", doc_id="d1", source_file="a.xml", scientific_name=name,
        verbatim_quote="Original quote", accepted_scientific_name=name, gbif_usage_key=123,
        coordinate_uncertainty_m=1200, relation_grounding_score=1,
    )


def test_import_by_content_and_reject_duplicate_ids():
    a = _upload([_record().model_dump()])
    b = _upload({"records": [_record("Ginkgo biloba").model_dump()]})
    assert load_batch([a])[0][0].scientific_name == "Apis cerana"
    assert load_batch([b])[0][0].scientific_name == "Ginkgo biloba"
    with pytest.raises(ValueError, match="Repeated record"):
        load_batch([a, b])
    ledger = {"doc_id": "d1", "points": []}
    with pytest.raises(ValueError, match="Repeated ledger"):
        load_batch([_upload({"reports": [ledger, ledger]})])


@pytest.mark.parametrize("payload", [
    {"points": []},
    {"doc_id": "d1", "points": [], "calls": "invalid"},
    {"doc_id": "d1", "points": [{"id": 1, "status": "pending", "lat": "oops"}]},
    {"doc_id": "d1", "points": [{"id": 1, "status": "linked"}] * 2},
    {"reports": "not a ledger"},
    {"type": "FeatureCollection", "features": []},
])
def test_invalid_import_is_rejected_before_replacing_the_batch(payload):
    with pytest.raises(ValueError):
        load_batch([_upload(payload)])


def test_editing_preserves_evidence_and_never_auto_approves():
    r = _record()
    frame = review_frame([r])
    assert edited_records([r], frame) == [r]
    assert frame.decimal_latitude.dtype.kind == "f"
    frame.loc[0, ["decimal_latitude", "decimal_longitude"]] = [28.2, 109.3]
    frame.loc[0, "scientific_name"] = "Apis mellifera"
    frame.loc[0, "verbatim_quote"] = "Fake"
    edited, = edited_records([r], frame)
    assert edited.approved is None and edited.qc_status == "warning"
    assert edited.verbatim_quote == r.verbatim_quote
    assert edited.gbif_usage_key is None and edited.accepted_scientific_name is None
    assert edited.coordinate_source == "human_curated" and edited.coordinate_uncertainty_m is None
    assert edited.relation_grounding_score is None
    assert r.gbif_usage_key == 123 and r.decimal_latitude is None
    frame.loc[0, "approved"] = True
    assert edited_records([r], frame)[0].approved is True
    frame.loc[0, "decimal_latitude"] = 91
    with pytest.raises(ValueError, match="decimal_latitude"):
        edited_records([r], frame)


def test_spatial_replay_keeps_unrelated_ledgers_and_resolves_manual_links(monkeypatch):
    from occsift.postprocess.spatial import read_sites

    reports = [{"doc_id": d, "points": [{"id": 1, "status": "review", "lat": 25, "lon": 110}]}
               for d in ("d1", "d2")]
    _, originals = load_batch([_upload({"reports": reports})])
    r = _record()
    r.qc_flags = ["human_curated_from_review"]
    r.record_id = "d1_hitl_p1"
    assert review_ledgers([r], originals)[0]["points"][0]["records"] == [r.record_id]

    def run(sources, out, cache, download, relief):
        sites, summary = read_sites(sources)
        assert {(s.doc, s.kind) for s in sites} == {("d1", "occurrence"), ("d2", "review")}
        out.mkdir()
        (out / "map.html").write_bytes(b"map")
        return summary

    monkeypatch.setattr("occsift.postprocess.spatial_report.run_spatial", run)
    summary, files = spatial_outputs([r], originals, relief=False, download=False)
    assert summary == {"documents": 2, "ledger": {"linked": 1, "review": 1}}
    assert originals == reports
    assert files == {"map.html": b"map"}
