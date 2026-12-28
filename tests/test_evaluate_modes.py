from __future__ import annotations

import csv
import statistics
from pathlib import Path

import pytest

from occsift.evaluation.metrics import compute_convex_hull_eoo_km2, evaluate_extractions
from occsift.schemas import OccurrenceRecord
from occsift.postprocess.taxonomy import normalize_scientific_name


@pytest.mark.parametrize("payload", ['[{"scientific_name": "Apis mellifera"}]', "id,name\n1,Apis mellifera\n", ""])
def test_unrecognized_labels_cannot_score_as_negative_controls(tmp_path: Path, payload: str) -> None:
    truth = tmp_path / "labels.csv"
    truth.write_text(payload, encoding="utf-8")
    with pytest.raises(ValueError, match="ground-truth CSV"):
        evaluate_extractions([], truth)


def test_header_only_negative_control_is_valid(tmp_path: Path) -> None:
    truth = tmp_path / "negative.csv"
    truth.write_text("scientificName,decimalLatitude,decimalLongitude\n", encoding="utf-8")
    report = evaluate_extractions([_record("Mingcui Lake")], truth)
    assert report.n_ground_truth == 0
    assert report.false_positives == 1


def _record(locality: str, page: int = 1) -> OccurrenceRecord:
    return OccurrenceRecord(
        record_id=locality,
        doc_id="doc",
        source_file="doc.pdf",
        page_start=page,
        page_end=page,
        scientific_name="Merismopedia marssonii",
        verbatim_locality=locality,
        grounding_score=1.0,
    )


def _truth(path: Path) -> None:
    with path.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.writer(fh)
        writer.writerow(["scientificName", "verbatimLocality"])
        writer.writerow(["Merismopedia marssonii", "宁夏鸣翠湖湿地"])


def test_normalized_locality_matching(tmp_path: Path) -> None:
    truth = tmp_path / "truth.csv"
    _truth(truth)
    strict = evaluate_extractions([_record("鸣翠湖 (Mingcui Lake)")], truth, locality_mode="strict")
    normalized = evaluate_extractions([_record("鸣翠湖 (Mingcui Lake)")], truth, locality_mode="normalized")
    assert strict.true_positives == 0
    assert normalized.true_positives == 1
    assert normalized.f1 == 1.0


def test_country_only_locality_does_not_match_detailed_locality(tmp_path: Path) -> None:
    truth = tmp_path / "truth.csv"
    with truth.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.writer(fh)
        writer.writerow(["scientificName", "verbatimLocality"])
        writer.writerow(["Plusioglyphiulus parviserratus", "United States, Texas"])
    prediction = OccurrenceRecord(
        record_id="p1",
        doc_id="doc",
        source_file="doc.pdf",
        scientific_name="Plusioglyphiulus parviserratus",
        verbatim_locality="United States",
    )
    for mode in ("strict", "normalized"):
        report = evaluate_extractions([prediction], truth, locality_mode=mode)
        assert report.true_positives == 0
        assert report.f1 == 0.0


def test_deduplicate_predictions_changes_raw_score(tmp_path: Path) -> None:
    truth = tmp_path / "truth.csv"
    _truth(truth)
    predictions = [_record("宁夏鸣翠湖湿地"), _record("宁夏鸣翠湖湿地")]
    raw = evaluate_extractions(predictions, truth, deduplicate_predictions=False)
    deduplicated = evaluate_extractions(predictions, truth, deduplicate_predictions=True)
    assert raw.n_predicted == 2
    assert raw.true_positives == 1
    assert deduplicated.n_predicted == 1
    assert deduplicated.f1 == 1.0


def test_scope_page_filtering(tmp_path: Path) -> None:
    truth = tmp_path / "truth.csv"
    _truth(truth)
    report = evaluate_extractions(
        [_record("宁夏鸣翠湖湿地", page=10)],
        truth,
        allowed_pages={1, 2},
    )
    assert report.n_predicted == 0
    assert report.scope_filtered_predictions == 1


def test_relation_grounding_rate_uses_audited_records(tmp_path: Path) -> None:
    truth = tmp_path / "truth.csv"
    _truth(truth)
    supported = _record("宁夏鸣翠湖湿地")
    supported.relation_grounding_score = 1.0
    unsupported = _record("宁夏鸣翠湖湿地")
    unsupported.relation_grounding_score = 0.0
    unaudited = _record("宁夏鸣翠湖湿地")
    report = evaluate_extractions([supported, unsupported, unaudited], truth, deduplicate_predictions=False)
    assert report.relation_grounding_rate == 0.5


def test_coordinate_match_takes_priority_over_locality_similarity(tmp_path: Path) -> None:
    truth = tmp_path / "truth.csv"
    with truth.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.writer(fh)
        writer.writerow(["scientificName", "verbatimLocality", "decimalLatitude", "decimalLongitude"])
        writer.writerow(["Ginkgo biloba", "Different locality", "30.0", "120.0"])
        writer.writerow(["Ginkgo biloba", "Exact locality", "31.0", "121.0"])
    prediction = OccurrenceRecord(
        record_id="p1",
        doc_id="doc",
        source_file="doc.pdf",
        scientific_name="Ginkgo biloba",
        verbatim_locality="Exact locality",
        decimal_latitude=30.0,
        decimal_longitude=120.0,
    )
    report = evaluate_extractions([prediction], truth, distance_threshold_km=1.0)
    assert report.true_positives == 1
    assert report.median_geo_error_km == 0.0


def test_subgeneric_qualifier_does_not_prevent_species_match(tmp_path: Path) -> None:
    truth = tmp_path / "truth.csv"
    with truth.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.writer(fh)
        writer.writerow(["scientificName", "verbatimLocality"])
        writer.writerow(["Forcipomyia quadrata", "Hainan mangrove"])
    prediction = OccurrenceRecord(
        record_id="p1",
        doc_id="doc",
        source_file="doc.pdf",
        scientific_name="Forcipomyia (Euprojoannisia) quadrata",
        verbatim_locality="Hainan mangrove",
    )
    report = evaluate_extractions([prediction], truth, locality_mode="normalized")
    assert report.true_positives == 1
    assert report.f1 == 1.0
    assert normalize_scientific_name("Forcipomyia (Euprojoannisia) quadrata") == "Forcipomyia quadrata"
    assert normalize_scientific_name("Aus (cf. buschii)") == "Aus (cf. buschii)"
    assert normalize_scientific_name("Quercus robur (sensu lato)") == "Quercus robur (sensu lato)"


def test_relation_grounding_counts_audited_records(tmp_path: Path) -> None:
    truth = tmp_path / "truth.csv"
    _truth(truth)
    supported = _record("宁夏鸣翠湖湿地")
    supported.relation_grounding_score = 1.0
    unsupported = _record("宁夏鸣翠湖湿地")
    unsupported.relation_grounding_score = 0.0
    unaudited = _record("宁夏鸣翠湖湿地")
    report = evaluate_extractions([supported, unsupported, unaudited], truth, deduplicate_predictions=False)
    assert report.relation_audited_records == 2
    assert report.relation_supported_records == 1
    assert report.relation_grounding_rate == 0.5


def test_eoo_handles_antimeridian() -> None:
    area = compute_convex_hull_eoo_km2([(0.0, 179.0), (0.0, -179.0), (1.0, 180.0)])
    assert area is not None
    assert area < 100_000


def test_eoo_ratios_are_computed_per_species(tmp_path: Path) -> None:
    truth = tmp_path / "truth.csv"
    with truth.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.writer(fh)
        writer.writerow(["scientificName", "decimalLatitude", "decimalLongitude"])
        for name in ["Ginkgo biloba", "Pinus massoniana"]:
            for lat, lon in [(0.0, 0.0), (0.0, 1.0), (1.0, 0.0)]:
                writer.writerow([name, lat, lon])
    predictions = []
    for name in ["Ginkgo biloba", "Pinus massoniana"]:
        for index, (lat, lon) in enumerate([(0.0, 0.0), (0.0, 1.0), (1.0, 0.0)]):
            predictions.append(
                OccurrenceRecord(
                    record_id=f"{name}_{index}",
                    doc_id="doc",
                    source_file="doc.pdf",
                    scientific_name=name,
                    decimal_latitude=lat,
                    decimal_longitude=lon,
                )
            )
    report = evaluate_extractions(predictions, truth)
    assert set(report.eoo_ratios_by_species) == {"ginkgo biloba", "pinus massoniana"}
    assert report.eoo_ratio == 1.0


def test_eoo_missing_species_are_counted(tmp_path: Path) -> None:
    truth = tmp_path / "truth.csv"
    coords_by_species = {
        "Ginkgo biloba": [(0.0, 0.0), (0.0, 1.0), (1.0, 0.0)],
        "Pinus massoniana": [(0.0, 0.0), (0.0, 2.0), (2.0, 0.0)],
    }
    with truth.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.writer(fh)
        writer.writerow(["scientificName", "decimalLatitude", "decimalLongitude"])
        for name, coords in coords_by_species.items():
            for lat, lon in coords:
                writer.writerow([name, lat, lon])
    predictions = []
    for index, (lat, lon) in enumerate(coords_by_species["Ginkgo biloba"]):
        predictions.append(
            OccurrenceRecord(
                record_id=f"p{index}",
                doc_id="doc",
                source_file="doc.pdf",
                scientific_name="Ginkgo biloba",
                decimal_latitude=lat,
                decimal_longitude=lon,
            )
        )
    report = evaluate_extractions(predictions, truth)
    expected_truth = statistics.median(compute_convex_hull_eoo_km2(coords) for coords in coords_by_species.values())
    assert report.eoo_reference_species == 2
    assert report.eoo_predicted_species == 1
    assert report.eoo_eligible_species == 2
    assert report.eoo_ratio_species == 1
    assert report.eoo_missing_species == 1
    assert report.eoo_ratio == 1.0
    assert report.eoo_truth_km2 == round(expected_truth, 3)


def test_deduplicate_same_coordinate_ignores_locality_variants(tmp_path: Path) -> None:
    truth = tmp_path / "truth.csv"
    with truth.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.writer(fh)
        writer.writerow(["scientificName", "verbatimLocality", "decimalLatitude", "decimalLongitude"])
        writer.writerow(["Merismopedia marssonii", "Lake A", "30.0", "120.0"])
    predictions = [
        OccurrenceRecord(
            record_id="p1",
            doc_id="doc",
            source_file="doc.pdf",
            scientific_name="Merismopedia marssonii",
            verbatim_locality="Lake A, north shore",
            decimal_latitude=30.0,
            decimal_longitude=120.0,
        ),
        OccurrenceRecord(
            record_id="p2",
            doc_id="doc",
            source_file="doc.pdf",
            scientific_name="Merismopedia marssonii",
            verbatim_locality="Lake A",
            decimal_latitude=30.0,
            decimal_longitude=120.0,
        ),
    ]
    report = evaluate_extractions(predictions, truth, deduplicate_predictions=True)
    assert report.n_predicted == 1
    assert report.f1 == 1.0
