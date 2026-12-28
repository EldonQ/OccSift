from __future__ import annotations

import json

import pytest

from occsift.pipeline.extractor import extract_chunk_records
from occsift.schemas import TextChunk


class _FakeClient:
    def __init__(self, payload: dict[str, object] | str) -> None:
        self.payload = payload

    def complete_json(self, system_prompt: str, user_prompt: str) -> str:
        if isinstance(self.payload, str):
            return self.payload
        return json.dumps(self.payload)


def _chunk() -> TextChunk:
    return TextChunk(
        chunk_id="c1",
        doc_id="d1",
        doc_title="Survey",
        page_start=1,
        page_end=1,
        text="Ginkgo biloba was recorded at Mount Tianmu.",
    )


def test_partial_invalid_records_do_not_discard_valid_records() -> None:
    client = _FakeClient(
        {
            "records": [
                {"scientific_name": "Ginkgo biloba", "verbatim_locality": "Mount Tianmu"},
                {"scientific_name": None, "verbatim_locality": "Unknown"},
            ]
        }
    )
    records = extract_chunk_records(_chunk(), client, max_retries=0)
    assert len(records) == 1
    assert records[0].scientific_name == "Ginkgo biloba"


def test_all_invalid_records_still_fail() -> None:
    client = _FakeClient({"records": [{"scientific_name": None}]})
    with pytest.raises(ValueError):
        extract_chunk_records(_chunk(), client, max_retries=0)


def test_all_invalid_records_retry_with_validation_feedback() -> None:
    class SequenceClient:
        def __init__(self) -> None:
            self.responses = [
                {"records": [{"scientific_name": None}]},
                {"records": [{"scientific_name": "Ginkgo biloba"}]},
            ]
            self.prompts: list[str] = []

        def complete_json(self, system_prompt: str, user_prompt: str) -> str:
            self.prompts.append(user_prompt)
            return json.dumps(self.responses.pop(0))

    client = SequenceClient()
    records = extract_chunk_records(_chunk(), client, max_retries=1)
    assert [record.scientific_name for record in records] == ["Ginkgo biloba"]
    assert "Previous response failed JSON/schema validation" in client.prompts[1]


def test_malformed_json_salvages_valid_record_objects() -> None:
    raw = '{"records":[{"scientific_name":"Ginkgo biloba"} {"scientific_name":"Panthera pardus"}]}'
    records = extract_chunk_records(_chunk(), _FakeClient(raw), max_retries=0)
    assert [record.scientific_name for record in records] == ["Ginkgo biloba", "Panthera pardus"]
