"""occsift: Taxon-agnostic species occurrence extraction from literature."""

from occsift.benchmark import (
    BenchmarkRow,
    BenchmarkRunSpec,
    format_benchmark_markdown,
    load_benchmark_matrix,
    run_benchmark,
)
from occsift.config import MinerUConfig, OccSiftConfig, PROVIDER_PRESETS, TaxonomyConfig
from occsift.evaluate import evaluate_extractions, format_evaluation_markdown
from occsift.export import export_darwin_core_csv, export_geojson, export_json
from occsift.geo.geocoder import LocalGazetteerGeocoder
from occsift.mineru import MinerUClient
from occsift.pipeline import ExtractionPipeline, discover_input_files
from occsift.schemas import (
    BatchRunSummary,
    BundleFile,
    BundleExtractionResult,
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
from occsift.taxonomy import GBIFTaxonomyResolver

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
