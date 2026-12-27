from __future__ import annotations

import json
import tomllib
from pathlib import Path

import occsift
from packaging.utils import canonicalize_name


ROOT = Path(__file__).resolve().parents[1]


def test_release_versions_are_consistent() -> None:
    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    citation = (ROOT / "CITATION.cff").read_text(encoding="utf-8")
    changelog = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    assert project["version"] == occsift.__version__ == "0.2.0"
    assert f"version: {occsift.__version__}" in citation
    assert f"[{occsift.__version__}]" in changelog


def test_environment_locks_match_receipt() -> None:
    receipt = json.loads((ROOT / "environment.json").read_text(encoding="utf-8"))

    def read_lock(name: str) -> dict[str, str]:
        packages = {}
        for line in (ROOT / name).read_text(encoding="utf-8").splitlines():
            if not line or line.startswith("#"):
                continue
            package, version = line.split("==", 1)
            packages[canonicalize_name(package)] = version
        return packages

    assert read_lock("requirements.lock") == {
        canonicalize_name(name): version for name, version in receipt["runtime_packages"].items()
    }
