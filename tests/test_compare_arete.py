from __future__ import annotations

import importlib.util
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("compare_arete", ROOT / "scripts" / "baselines" / "compare_arete.py")
assert SPEC is not None and SPEC.loader is not None
COMPARE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(COMPARE)


def test_points_only_filters_both_methods_and_requires_georeferenced_labels(tmp_path: Path) -> None:
    arete = tmp_path / "arete.csv"
    agent = tmp_path / "agent.json"
    labels = tmp_path / "labels.csv"
    arete.write_text("Species,Location,Coordinates\nApis mellifera,Island,-\n", encoding="utf-8")
    pred = COMPARE._occ_record("Apis mellifera", "Island", None, None, 1)
    agent.write_text(json.dumps([pred.model_dump(mode="json")]), encoding="utf-8")
    labels.write_text("species,locality,lat,lon\nApis mellifera,Island,1,2\n", encoding="utf-8")
    full = COMPARE.compare_outputs(arete, agent, labels, tmp_path)
    points = COMPARE.compare_outputs(arete, agent, labels, tmp_path, points_only=True)
    for method in ("arete", "occsift"):
        assert full[method]["true_positives"] == 1
        assert points[method]["n_predicted"] == 0
        assert points[method]["false_negatives"] == 1
    labels.write_text("species,locality\nApis mellifera,Island\n", encoding="utf-8")
    with pytest.raises(ValueError, match="coordinate pair"):
        COMPARE.compare_outputs(arete, agent, labels, tmp_path, points_only=True)


def test_decode_arete_unicode_escapes() -> None:
    assert COMPARE._decode_unicode_escapes("48<U+00B0>50'N, 16<U+00B0>30'W") == "48°50'N, 16°30'W"


def test_arete_point_reader_preserves_raw_count_and_converts_dms(tmp_path: Path) -> None:
    csv_path = tmp_path / "arete.csv"
    csv_path.write_text(
        "Species,Location,Coordinates\n"
        "Apis cerana,Hill,-\n"
        "*Apis mellifera*,Meadow,\"37<U+00B0>2'3N, 100<U+00B0>59'52E\"\n",
        encoding="utf-8-sig",
    )
    records, count = COMPARE.read_arete_csv(csv_path, points_only=True)
    assert count == 2
    assert len(records) == 1
    assert records[0].scientific_name == "Apis mellifera"
    assert records[0].decimal_latitude == pytest.approx(37 + 2 / 60 + 3 / 3600)
    assert records[0].decimal_longitude == pytest.approx(100 + 59 / 60 + 52 / 3600)


def test_strip_sp_nov_from_arete_species() -> None:
    assert COMPARE._expand_species("Melinnopsis nathanieli sp. nov.") == "Melinnopsis nathanieli"


def test_strip_markdown_emphasis_from_arete_species() -> None:
    assert COMPARE._expand_species("*Xylochironomus meng*") == "Xylochironomus meng"
    assert COMPARE._expand_species("*Xylochironomus meng* sp. nov.") == "Xylochironomus meng"
    assert COMPARE._expand_species("X. meng") == "X. meng"


def test_normalize_arete_dms_with_missing_seconds_marker() -> None:
    assert COMPARE._normalize_arete_coordinates("37<U+00B0>2'3N, 100<U+00B0>59'52E") == "37°2'3\"N, 100°59'52\"E"


def test_normalize_arete_decimal_seconds_with_missing_marker() -> None:
    assert COMPARE._normalize_arete_coordinates("11<U+00B0>05'44.2S, 75<U+00B0>13'39.8W") == "11°05'44.2\"S, 75°13'39.8\"W"
