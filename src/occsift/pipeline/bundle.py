"""Conservative discovery of local supplementary files for a main document."""

from __future__ import annotations

import hashlib
import re
from pathlib import Path

from occsift.schemas import BundleFile, BundleManifest

_SUPPORTED_SUFFIXES = {".pdf", ".txt", ".md", ".markdown", ".docx", ".xml", ".jats", ".xlsx", ".xls", ".csv"}
_SUPPLEMENT_TOKEN = r"(?:supp(?:lement)?|supplementary|additional|appendix|s\d+|材料|补充)"


def _matches_supplement(stem: str, candidate: Path) -> bool:
    name = candidate.stem.lower()
    main = stem.lower()
    if name == main:
        return False
    patterns = [
        rf"^{re.escape(main)}[_\-\s]*{_SUPPLEMENT_TOKEN}",
        rf"^{re.escape(main)}[_\-\s]*(?:data|tables?|files?)",
        rf"^{_SUPPLEMENT_TOKEN}[_\-\s]*{re.escape(main)}",
    ]
    return any(re.match(pattern, name, flags=re.IGNORECASE) for pattern in patterns)


def _bundle_file(path: Path, role: str) -> BundleFile:
    return BundleFile(
        path=str(path.resolve()),
        role=role,
        sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
        size_bytes=path.stat().st_size,
        suffix=path.suffix.lower(),
    )


def discover_bundle(main_path: str | Path) -> BundleManifest:
    main = Path(main_path).resolve()
    if not main.is_file():
        raise FileNotFoundError(f"Main document not found: {main}")
    files = [_bundle_file(main, "main")]
    for candidate in sorted(main.parent.iterdir()):
        if not candidate.is_file() or candidate.resolve() == main:
            continue
        if candidate.suffix.lower() not in _SUPPORTED_SUFFIXES:
            continue
        if _matches_supplement(main.stem, candidate):
            files.append(_bundle_file(candidate, "supplement"))
    return BundleManifest(main_file=str(main), files=files)
