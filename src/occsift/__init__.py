"""OccSift: coordinate-anchored species occurrence extraction from scientific literature."""

from occsift.agents import run_point_agent
from occsift.config import MinerUConfig, OccSiftConfig, PROVIDER_PRESETS, TaxonomyConfig
from occsift.evaluation import (
    BenchmarkRow,
    BenchmarkRunSpec,
    evaluate_extractions,
    format_benchmark_markdown,
    format_evaluation_markdown,
    load_benchmark_matrix,
    run_benchmark,
)
from occsift.geo.geocoder import LocalGazetteerGeocoder
from occsift.parsers import MinerUClient, extract_tabular_file, parse_document, parse_raw_text
from occsift.pipeline import ExtractionPipeline, discover_input_files
from occsift.postprocess import (
    GBIFTaxonomyResolver,
    export_darwin_core_csv,
    export_geojson,
    export_json,
)
from occsift.schemas import (
    BatchRunSummary,
    BundleExtractionResult,
    BundleFile,
    BundleManifest,
    DocumentBlock,
    DocumentCoverageReport,
    EvaluationReport,
    EvidenceEdge,
    EvidenceGraph,
    EvidenceNode,
    EvidenceSpan,
    OccurrenceRecord,
    ParsedDocument,
    TableCell,
    TableRow,
    TextChunk,
)

__version__ = "0.2.0"

__all__ = [
    "__version__",
    "OccSiftConfig",
    "MinerUConfig",
    "TaxonomyConfig",
    "MinerUClient",
    "GBIFTaxonomyResolver",
    "LocalGazetteerGeocoder",
    "PROVIDER_PRESETS",
    "run_point_agent",
    "parse_document",
    "parse_raw_text",
    "extract_tabular_file",
    "ExtractionPipeline",
    "discover_input_files",
    "BatchRunSummary",
    "BundleFile",
    "BundleExtractionResult",
    "BundleManifest",
    "DocumentBlock",
    "DocumentCoverageReport",
    "EvidenceEdge",
    "EvidenceGraph",
    "EvidenceNode",
    "EvidenceSpan",
    "BenchmarkRunSpec",
    "BenchmarkRow",
    "load_benchmark_matrix",
    "run_benchmark",
    "format_benchmark_markdown",
    "OccurrenceRecord",
    "ParsedDocument",
    "TableCell",
    "TableRow",
    "TextChunk",
    "EvaluationReport",
    "export_darwin_core_csv",
    "export_geojson",
    "export_json",
    "evaluate_extractions",
    "format_evaluation_markdown",
]
