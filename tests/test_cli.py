"""CLI integration tests using Typer CliRunner."""

from __future__ import annotations

from pathlib import Path

from typer.testing import CliRunner

from occsift.cli import app

runner = CliRunner()
EXAMPLES_DIR = Path(__file__).resolve().parent.parent / "examples"


def test_cli_providers_and_init_config(tmp_path: Path) -> None:
    res = runner.invoke(app, ["providers"])
    assert res.exit_code == 0
    assert "air-outer" in res.stdout
    assert "deepseek" in res.stdout
    assert "ollama" in res.stdout
    assert "mock" not in res.stdout

    cfg_path = tmp_path / "occsift.yaml"
    res_init = runner.invoke(app, ["init-config", "--output", str(cfg_path)])
    assert res_init.exit_code == 0
    assert cfg_path.is_file()


def test_cli_doctor_extract_and_evaluate(tmp_path: Path) -> None:
    res_doc = runner.invoke(app, ["doctor", "--provider", "mock"])
    assert res_doc.exit_code == 0
    assert "[OK]" in res_doc.stdout

    out_dir = tmp_path / "out"
    res_ext = runner.invoke(
        app,
        [
            "extract",
            str(EXAMPLES_DIR / "sample_paper_en.txt"),
            "--provider",
            "mock",
            "--out-dir",
            str(out_dir),
        ],
    )
    assert res_ext.exit_code == 0
    assert (out_dir / "occurrences_dwc.csv").is_file()
    assert (out_dir / "occurrences.geojson").is_file()
    assert (out_dir / "occurrences.json").is_file()

    report_md = tmp_path / "report.md"
    res_eval = runner.invoke(
        app,
        [
            "evaluate",
            str(out_dir / "occurrences.json"),
            str(EXAMPLES_DIR / "sample_ground_truth.csv"),
            "--out",
            str(report_md),
        ],
    )
    assert res_eval.exit_code == 0
    assert report_md.is_file()
    assert "1.0000" in res_eval.stdout
