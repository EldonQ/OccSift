"""Tests for grounding verification and non-destructive QC rules."""

from __future__ import annotations

from occsift.config import QCConfig
from occsift.postprocess.qc import apply_relation_qc, compute_grounding_score, run_qc
from occsift.schemas import OccurrenceRecord


def _make_record(
    rec_id: str,
    lat: float | None,
    lon: float | None,
    quote: str | None,
    locality: str = "Site A",
) -> OccurrenceRecord:
    return OccurrenceRecord(
        record_id=rec_id,
        doc_id="doc1",
        source_file="test.txt",
        chunk_id="c1",
        scientific_name="Ginkgo biloba",
        verbatim_locality=locality,
        decimal_latitude=lat,
        decimal_longitude=lon,
        verbatim_quote=quote,
    )


def test_grounding_score_exact_and_hallucinated() -> None:
    src = "Wild populations of Ginkgo biloba were recorded at Xitianmu Mountain in Zhejiang."
    assert compute_grounding_score("Ginkgo biloba were recorded at Xitianmu Mountain", src) == 1.0
    assert compute_grounding_score("Completely fabricated Antarctic penguin colony", src) < 0.5


def test_qc_flags_and_statuses() -> None:
    src = (
        "Ginkgo biloba recorded at Site A (30.33, 119.42). "
        "Ginkgo biloba recorded at Site B (30.34, 119.43). "
        "Ginkgo biloba recorded at Site C (30.35, 119.44). "
        "Ginkgo biloba recorded at Site D (30.36, 119.45). "
        "Ginkgo biloba recorded at Site E (0.0, 0.0). "
        "Ginkgo biloba recorded at Site F (-55.0, -55.0)."
    )
    chunk_map = {"c1": src}
    records = [
        _make_record("r1", 30.33, 119.42, "Ginkgo biloba recorded at Site A (30.33, 119.42).", "Site A"),
        _make_record("r2", 30.34, 119.43, "Ginkgo biloba recorded at Site B (30.34, 119.43).", "Site B"),
        _make_record("r3", 30.35, 119.44, "Ginkgo biloba recorded at Site C (30.35, 119.44).", "Site C"),
        _make_record("r4", 30.36, 119.45, "Ginkgo biloba recorded at Site D (30.36, 119.45).", "Site D"),
        _make_record("r5", 0.0, 0.0, "Ginkgo biloba recorded at Site E (0.0, 0.0).", "Site E"),
        _make_record("r6", -55.0, -55.0, "Ginkgo biloba recorded at Site F (-55.0, -55.0).", "Site F"),
        _make_record("r7", 30.33, 119.42, "Hallucinated sentence not in text", "Site A"),
        _make_record("r8", None, None, "Ginkgo biloba recorded at Site A (30.33, 119.42).", "Site G"),
    ]

    checked = run_qc(records, chunk_map, QCConfig(), existing_mismatch_ids={"r2"})
    by_id = {r.record_id: r for r in checked}

    assert by_id["r1"].qc_status == "pass"
    assert by_id["r2"].qc_status == "warning"
    assert "coord_parser_mismatch" in by_id["r2"].qc_flags

    assert by_id["r5"].qc_status == "fail"
    assert "zero_coords" in by_id["r5"].qc_flags

    assert "equal_lat_lon" in by_id["r6"].qc_flags
    assert "low_precision_coords" in by_id["r6"].qc_flags
    assert "spatial_outlier" in by_id["r6"].qc_flags

    assert by_id["r7"].qc_status == "fail"
    assert "ungrounded_quote" in by_id["r7"].qc_flags
    assert "duplicate_record" in by_id["r7"].qc_flags
    assert by_id["r7"].duplicate_of == "r1"

    assert by_id["r8"].qc_status == "warning"
    assert "missing_coordinates" in by_id["r8"].qc_flags
    assert "locality_not_in_quote" in by_id["r8"].qc_flags
    assert "relation_evidence_incomplete" in by_id["r8"].qc_flags


def test_relation_qc_rejects_generic_one_character_locality_tokens() -> None:
    record = _make_record("generic", 30.33, 119.42, "Ginkgo biloba was recorded at a place labeled b.", "b a")
    checked = apply_relation_qc([record])[0]
    assert checked.relation_grounding_score == 0.0
    assert "locality_not_in_quote" in checked.qc_flags


def test_relation_qc_requires_shared_species_locality_coordinate_evidence() -> None:
    good = _make_record("good", 30.33, 119.42, "Ginkgo biloba at Site A (30.33, 119.42).", "Site A")
    wrong_species = _make_record("wrong_species", 30.33, 119.42, "Pinus massoniana at Site A (30.33, 119.42).", "Site A")
    wrong_locality = _make_record("wrong_locality", 30.33, 119.42, "Ginkgo biloba at Site B (30.33, 119.42).", "Site A")
    wrong_coords = _make_record("wrong_coords", 30.33, 119.42, "Ginkgo biloba at Site A (30.34, 119.43).", "Site A")
    geocoded = _make_record("geocoded", 30.33, 119.42, "Ginkgo biloba at Site A.", "Site A")
    geocoded.coordinate_source = "geocoded"

    checked = apply_relation_qc([good, wrong_species, wrong_locality, wrong_coords, geocoded])
    assert checked[0].relation_grounding_score == 1.0
    assert checked[0].qc_status == "pass"
    assert "species_not_in_quote" in checked[1].qc_flags
    assert "locality_not_in_quote" in checked[2].qc_flags
    assert "coordinates_not_in_quote" in checked[3].qc_flags
    assert checked[4].relation_grounding_score == 0.0
    assert "coordinates_not_in_quote" in checked[4].qc_flags
