from __future__ import annotations

import importlib.util
import hashlib
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("compare_arete", ROOT / "tools" / "baselines" / "compare_arete.py")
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


def test_parse_arete_markdown_table_with_outer_pipes() -> None:
    spec = importlib.util.spec_from_file_location("run_prompt_matched_occsift", ROOT / "tools" / "baselines" / "run_prompt_matched_occsift.py")
    assert spec is not None and spec.loader is not None
    runner = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(runner)
    records = runner.parse_arete_table(
        "| Species | Location | Coordinates |\n|---|---|---|\n| Fucus spiralis | Faial Island | 38°39′12″N, 28°50′41″W |\n",
    )
    assert len(records) == 1
    assert records[0].scientific_name == "Fucus spiralis"
    assert records[0].verbatim_locality == "Faial Island"
    assert records[0].verbatim_coordinates == "38°39′12″N, 28°50′41″W"


@pytest.mark.parametrize("response", ["not a table", "| Species | Location | Coordinates |\n|---|---|---|\n| Fucus spiralis | Faial | extra | cell |"])
def test_parse_arete_rejects_malformed_nonempty_responses(response: str) -> None:
    spec = importlib.util.spec_from_file_location("run_prompt_matched_occsift", ROOT / "tools" / "baselines" / "run_prompt_matched_occsift.py")
    assert spec is not None and spec.loader is not None
    runner = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(runner)
    with pytest.raises(runner.AreteTableParseError):
        runner.parse_arete_table(response)


def test_parse_arete_accepts_valid_zero_record_table() -> None:
    spec = importlib.util.spec_from_file_location("run_prompt_matched_occsift", ROOT / "tools" / "baselines" / "run_prompt_matched_occsift.py")
    assert spec is not None and spec.loader is not None
    runner = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(runner)
    assert runner.parse_arete_table("| Species | Location | Coordinates |\n|---|---|---|\n") == []


def test_prompt_matched_journal_validation_and_token_accounting() -> None:
    spec = importlib.util.spec_from_file_location("compare_prompt_matched", ROOT / "tools" / "baselines" / "compare_prompt_matched.py")
    assert spec is not None and spec.loader is not None
    comparator = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(comparator)
    raw = "| Species | Location | Coordinates |\n"
    prompt_hash = hashlib.sha256(b"prompt").hexdigest()
    entry = {
        "status": "ok",
        "model": "step-5",
        "endpoint": "https://example.test/v1",
        "temperature": 0.2,
        "reasoning_effort": "low",
        "max_tokens": 16000,
        "response_model": "step-5",
        "finish_reason": "stop",
        "prompt_sha256": prompt_hash,
        "raw_response": raw,
        "response_sha256": hashlib.sha256(raw.encode("utf-8")).hexdigest(),
        "usage": {"prompt_tokens": 10, "completion_tokens": 5, "total_tokens": 15, "prompt_tokens_details": {"cached_tokens": 2}},
    }
    config = {"model": "step-5", "endpoint": "https://example.test/v1", "temperature": 0.2, "reasoning_effort": "low", "max_tokens": 16000}
    comparator.validate_journal([entry], {1: prompt_hash}, "test", config)
    assert comparator.usage_totals([entry]) == {"prompt_tokens": 10, "completion_tokens": 5, "total_tokens": 15, "cached_tokens": 2}
    with pytest.raises(RuntimeError, match="Transmitted prompt mismatch"):
        comparator.validate_journal([entry], {1: "different"}, "test", config)
    with pytest.raises(RuntimeError, match="Request configuration mismatch for temperature"):
        comparator.validate_journal([{**entry, "temperature": 0.0}], {1: prompt_hash}, "test", config)
    with pytest.raises(RuntimeError, match="Truncated response"):
        comparator.validate_journal([{**entry, "finish_reason": "length"}], {1: prompt_hash}, "test", config)
    with pytest.raises(RuntimeError, match="Response hash mismatch"):
        comparator.validate_journal([{**entry, "response_sha256": "different"}], {1: prompt_hash}, "test", config)
    comparator.validate_arete_csv_response(raw, "test")
    with pytest.raises(RuntimeError, match="Malformed arete CSV row width"):
        comparator.validate_arete_csv_response("| Species | Location | Coordinates |\n| A a | L | C | extra |\n", "test")


def test_arete_georeferenced_count_requires_parseable_coordinate(tmp_path: Path) -> None:
    spec = importlib.util.spec_from_file_location("run_arete_batch", ROOT / "tools" / "baselines" / "run_arete_batch.py")
    assert spec is not None and spec.loader is not None
    batch = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(batch)
    output = tmp_path / "arete_output.csv"
    output.write_text(
        '"Species","Location","Coordinates"\n'
        '"A a","L1","23<U+00B0>09\'39N, 112<U+00B0>32\'20E"\n'
        '"A b","L2","not provided"\n'
        '"A c","L3","<U+2014>"\n',
        encoding="utf-8",
    )
    assert batch._georeferenced_count(output) == 1
