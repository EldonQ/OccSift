from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("run_chunking_ablation", ROOT / "tools" / "eval" / "run_chunking_ablation.py")
assert SPEC is not None and SPEC.loader is not None
ABLATION = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = ABLATION
SPEC.loader.exec_module(ABLATION)


class _FakeClient:
    last_usage = {"prompt_tokens": 10, "completion_tokens": 5, "total_tokens": 15}

    def complete_json(self, system_prompt: str, user_prompt: str) -> str:
        return '{"records": []}'


def test_usage_tracker_captures_failed_parse_call(tmp_path: Path) -> None:
    tracker = ABLATION.UsageTrackingClient(_FakeClient(), tmp_path / "responses")
    assert tracker.complete_json("system", "user") == '{"records": []}'
    assert tracker.usage == {"prompt_tokens": 10, "completion_tokens": 5, "total_tokens": 15}
    assert tracker.calls == 1
    assert tracker.response_log[0]["response_chars"] == len('{"records": []}')
    assert (tmp_path / "responses" / "call_001.txt").read_text(encoding="utf-8") == '{"records": []}'


def test_default_variants_cover_whole_auto_and_sectioned() -> None:
    assert [variant.name for variant in ABLATION._variants()] == [
        "whole_document",
        "auto_current",
        "section_12k",
    ]


def test_aggregate_uses_micro_counts_and_weighted_grounding() -> None:
    rows = [
        {
            "variant": "whole_document",
            "status": "ok",
            "true_positives": 8,
            "false_positives": 2,
            "false_negatives": 2,
            "evaluated_records": 10,
            "grounding_rate": 0.8,
            "f1": 0.8,
            "total_tokens": 100,
            "elapsed_s": 10.0,
        },
        {
            "variant": "whole_document",
            "status": "ok",
            "true_positives": 1,
            "false_positives": 0,
            "false_negatives": 1,
            "evaluated_records": 1,
            "grounding_rate": 1.0,
            "f1": 0.6667,
            "total_tokens": 50,
            "elapsed_s": 5.0,
        },
    ]
    result = ABLATION._aggregate_rows(rows)[0]
    assert result["precision"] == 0.8182
    assert result["recall"] == 0.75
    assert result["f1"] == 0.7826
    assert result["grounding_rate"] == 0.8182
    assert result["total_tokens"] == 150
