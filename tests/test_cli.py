"""CLI integration tests using Typer CliRunner."""

from __future__ import annotations

from pathlib import Path

from typer.testing import CliRunner

from occsift.cli import app

runner = CliRunner()
EXAMPLES_DIR = Path(__file__).resolve().parent.parent / "examples"


def test_same_stem_cannot_overwrite_another_export(tmp_path: Path) -> None:
    (tmp_path / "paper.txt").write_text("First input")
    (tmp_path / "paper.md").write_text("Second input")
    out = tmp_path / "dest"
    res = runner.invoke(app, ["points", str(tmp_path), "--scan-only", "-o", str(out)])
    assert res.exit_code == 2
    assert not out.exists()


def test_cli_providers_init_and_no_legacy_commands(tmp_path: Path) -> None:
    res_help = runner.invoke(app, ["--help"])
    assert res_help.exit_code == 0
    assert "points" in res_help.stdout
    assert "extract-bundle" not in res_help.stdout
    assert "  extract " not in res_help.stdout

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


def test_cli_doctor_points_tabular_and_evaluate(tmp_path: Path) -> None:
    res_doc = runner.invoke(app, ["doctor", "--provider", "mock"])
    assert res_doc.exit_code == 0
    assert "[OK]" in res_doc.stdout

    scan_dir = tmp_path / "scan"
    res_scan = runner.invoke(
        app,
        ["points", str(EXAMPLES_DIR / "sample_paper_en.txt"), "--scan-only", "-o", str(scan_dir)],
    )
    assert res_scan.exit_code == 0
    assert (scan_dir / "sample_paper_en" / "scan.json").is_file()

    csv_in = tmp_path / "survey.csv"
    csv_in.write_text(
        "scientificName,decimalLatitude,decimalLongitude,locality\n"
        "Ginkgo biloba,30.336667,119.427778,Xitianmu Mountain\n",
        encoding="utf-8",
    )
    tab_out = tmp_path / "tabular_out"
    res_tab = runner.invoke(app, ["points", str(csv_in), "-o", str(tab_out)])
    assert res_tab.exit_code == 0
    assert "Tabular records=1" in res_tab.stdout
    assert (tab_out / "survey" / "occurrences_dwc.csv").is_file()
    assert (tab_out / "survey" / "occurrences.geojson").is_file()
    assert (tab_out / "survey" / "occurrences.json").is_file()

    gt_csv = tmp_path / "gt.csv"
    gt_csv.write_text(
        "scientificName,decimalLatitude,decimalLongitude\n"
        "Ginkgo biloba,30.336667,119.427778\n",
        encoding="utf-8",
    )
    report_md = tmp_path / "report.md"
    res_eval = runner.invoke(
        app,
        [
            "evaluate",
            str(tab_out / "survey" / "occurrences.json"),
            str(gt_csv),
            "--out",
            str(report_md),
        ],
    )
    assert res_eval.exit_code == 0
    assert report_md.is_file()
    assert "1.0000" in res_eval.stdout
