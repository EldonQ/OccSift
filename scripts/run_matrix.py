"""Execute configs/benchmark_matrix.yaml across configured providers.

Automatically skips providers whose API keys are unset or whose local server (Ollama)
is unreachable, printing exact instructions for enabling each backend.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from occsift.evaluation.benchmark import BenchmarkRunSpec, load_benchmark_matrix  # noqa: E402
from occsift.config import LLMConfig  # noqa: E402

DEFAULT_MATRIX = ROOT / "configs" / "benchmark_matrix.yaml"
DEFAULT_OUT = ROOT / "benchmarks" / "runs" / "multi_model_matrix_v1"
DEFAULT_SOURCES = [
    ROOT / "benchmarks" / "datasets" / "oa_expanded" / "documents",
    ROOT / "benchmarks" / "datasets" / "multilingual_pdf" / "documents",
    ROOT / "benchmarks" / "datasets" / "human_external" / "holzapfelae.txt",
    ROOT / "benchmarks" / "datasets" / "negative_controls" / "documents",
]


def _check_provider_ready(spec: BenchmarkRunSpec) -> tuple[bool, str]:
    cfg = LLMConfig(provider=spec.provider, model=spec.model, base_url=spec.base_url)
    preset = cfg.get_preset()
    if preset.requires_api_key:
        key = cfg.resolve_api_key(ROOT / ".env")
        if not key:
            return False, f"Missing env var {preset.env_key} in .env"
        try:
            cfg.resolve_model()
        except ValueError as exc:
            return False, str(exc)
        return True, "api_key_configured"
    if preset.name in {"ollama", "vllm", "lmstudio"}:
        base = (cfg.resolve_base_url() or "").rstrip("/")
        try:
            r = httpx.get(f"{base}/models", timeout=2.0)
            if r.status_code == 200:
                return True, f"local_server_up ({base})"
            return False, f"Local server responded HTTP {r.status_code} at {base}"
        except Exception:
            return False, f"Local server not reachable at {base}"
    return True, "ready"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--matrix", type=Path, default=DEFAULT_MATRIX)
    parser.add_argument("--out-dir", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--dry-run", action="store_true", help="Only report provider readiness.")
    args = parser.parse_args()

    specs = load_benchmark_matrix(args.matrix)
    args.out_dir.mkdir(parents=True, exist_ok=True)
    status_rows: list[dict[str, object]] = []

    for spec in specs:
        ready, detail = _check_provider_ready(spec)
        row: dict[str, object] = {
            "name": spec.name,
            "provider": spec.provider,
            "model": spec.model or "(from env)",
            "ready": ready,
            "detail": detail,
            "executed": False,
        }
        print(f"[{('READY' if ready else 'SKIP ')}] {spec.name} ({spec.provider}:{spec.model or 'env'}) — {detail}")
        if ready and not args.dry_run:
            run_out = args.out_dir / spec.name
            cmd = [
                sys.executable,
                "-m",
                "occsift.cli",
                "points",
                *[str(s) for s in DEFAULT_SOURCES],
                "--provider",
                spec.provider,
                "--max-calls",
                str(spec.max_calls),
                "--max-tokens",
                str(spec.max_tokens or 1024),
                "--max-retries",
                str(spec.max_retries if spec.max_retries is not None else 1),
                "--max-reads",
                "2",
                "-o",
                str(run_out),
            ]
            if spec.model:
                cmd.extend(["--model", spec.model])
            proc = subprocess.run(cmd, cwd=ROOT, check=False)
            row["executed"] = True
            row["exit_code"] = proc.returncode
        status_rows.append(row)

    (args.out_dir / "matrix_status.json").write_text(
        json.dumps(status_rows, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
