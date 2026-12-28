"""Tests for heterogeneous tabular ingestion (.xlsx, .xls, .csv)."""

from __future__ import annotations

from pathlib import Path

import pytest

from occsift.config import LLMConfig, OccSiftConfig
from occsift.pipeline.runner import ExtractionPipeline

SAMPLE_TABLES_DIR = Path(__file__).resolve().parent.parent / "examples" / "sample_raw" / "tables"


def test_extract_csv_tabular(tmp_path: Path) -> None:
    csv_path = tmp_path / "survey.csv"
    csv_path.write_text(
        "species_latin,species_chinese,lat,lon,sampling_date,station\n"
        "Zacco platypus,宽鳍鱲,24.95,115.7333,20130804,吉潭镇\n"
        "Branchiura sowerbyi,苏氏尾鳃蚓,22.941861,113.615444,20130721,东江\n",
        encoding="utf-8-sig",
    )
    pipeline = ExtractionPipeline(OccSiftConfig(llm=LLMConfig(provider="mock")))
    records = pipeline.extract_file(csv_path)

    assert len(records) == 2
    assert records[0].scientific_name == "Zacco platypus"
    assert records[0].event_date == "2013-08-04"
    assert records[0].verbatim_locality == "吉潭镇"
    assert records[0].grounding_score == 1.0
    assert records[0].qc_status == "pass"
    assert records[0].table_id is not None
    assert records[0].row_id is not None
    assert records[0].cell_ids
    assert any(span.role == "taxon" and span.cell_id for span in records[0].evidence_spans)
    assert any(span.role == "coordinate" and span.cell_id for span in records[0].evidence_spans)


@pytest.mark.skipif(
    not (SAMPLE_TABLES_DIR / "ZT_V_F_fish_density2013.xlsx").is_file(),
    reason="Copied sample Excel datasets not present",
)
def test_extract_real_ecological_xlsx_and_xls() -> None:
    pipeline = ExtractionPipeline(OccSiftConfig(llm=LLMConfig(provider="mock")))

    fish_records = pipeline.extract_file(SAMPLE_TABLES_DIR / "ZT_V_F_fish_density2013.xlsx")
    assert len(fish_records) > 20
    assert any(r.scientific_name == "Zacco platypus" for r in fish_records)
    assert all(r.grounding_score == 1.0 for r in fish_records)

    benthos_records = pipeline.extract_file(SAMPLE_TABLES_DIR / "ZT_V_F_benthos_biomass2013.xlsx")
    assert len(benthos_records) > 10
    assert any(r.scientific_name == "Branchiura sowerbyi" for r in benthos_records)

    # Also test legacy .xls from Haihe basin
    haihe_xls = SAMPLE_TABLES_DIR / "ZT_V_C_fish_density2013.xls"
    if haihe_xls.is_file():
        haihe_records = pipeline.extract_file(haihe_xls)
        assert len(haihe_records) > 0
