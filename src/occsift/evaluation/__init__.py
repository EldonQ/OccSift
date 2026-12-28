"""Evaluation metrics and multi-configuration benchmarking."""

from occsift.evaluation.benchmark import (
    BenchmarkRow,
    BenchmarkRunSpec,
    format_benchmark_markdown,
    load_benchmark_matrix,
    run_benchmark,
    run_corpus_benchmark,
)
from occsift.evaluation.metrics import (
    evaluate_extractions,
    format_evaluation_markdown,
    load_ground_truth_csv,
    load_predicted_records,
)

__all__ = [
    "BenchmarkRow",
    "BenchmarkRunSpec",
    "evaluate_extractions",
    "format_benchmark_markdown",
    "format_evaluation_markdown",
    "load_benchmark_matrix",
    "load_ground_truth_csv",
    "load_predicted_records",
    "run_benchmark",
    "run_corpus_benchmark",
]
