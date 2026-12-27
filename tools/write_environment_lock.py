from __future__ import annotations

import importlib.metadata as metadata
import json
import platform
import sys
import tomllib
from pathlib import Path

from packaging.requirements import Requirement
from packaging.utils import canonicalize_name


ROOT = Path(__file__).resolve().parents[1]


def installed_distributions() -> dict[str, metadata.Distribution]:
    return {
        canonicalize_name(distribution.metadata["Name"]): distribution
        for distribution in metadata.distributions()
        if distribution.metadata.get("Name")
    }


def dependency_closure(names: list[str], installed: dict[str, metadata.Distribution]) -> dict[str, str]:
    selected: dict[str, str] = {}
    queue = [Requirement(name) for name in names]
    while queue:
        requirement = queue.pop()
        if requirement.marker is not None and not requirement.marker.evaluate():
            continue
        key = canonicalize_name(requirement.name)
        if key in selected or key == "occsift":
            continue
        distribution = installed.get(key)
        if distribution is None:
            raise RuntimeError(f"Missing installed dependency: {requirement.name}")
        selected[key] = distribution.version
        queue.extend(Requirement(raw) for raw in distribution.requires or [])
    return dict(sorted(selected.items()))


def write_lock(path: Path, packages: dict[str, str], description: str) -> None:
    lines = [f"# {description}", "# Regenerate with tools/write_environment_lock.py."]
    lines.extend(f"{name}=={version}" for name, version in packages.items())
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> None:
    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    installed = installed_distributions()
    runtime = dependency_closure(
        [*project["dependencies"], *project["optional-dependencies"]["dev"], *project["optional-dependencies"]["ui"]],
        installed,
    )
    write_lock(
        ROOT / "requirements.lock",
        runtime,
        "Exact versions used for OccSift runtime, dev, and UI validation on Windows/Python 3.12.",
    )
    receipt = {
        "purpose": "Environment receipt for OccSift methods/software validation",
        "python": sys.version,
        "executable": sys.executable,
        "platform": platform.platform(),
        "machine": platform.machine(),
        "runtime_packages": runtime,
    }
    (ROOT / "environment.json").write_text(
        json.dumps(receipt, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(json.dumps({"runtime_packages": len(runtime)}))


if __name__ == "__main__":
    main()
